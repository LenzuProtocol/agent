"""
Price Oracle Service - Manages token price data from CoinGecko
"""

import asyncio
import contextlib
import logging
import time
from typing import Any, ClassVar

from src.external.coingecko import get_coingecko_client
from src.persistence.database import get_database

logger = logging.getLogger(__name__)


class PriceOracle:
    """Price Oracle service for managing token prices"""

    TRACKED_TOKENS: ClassVar[list[str]] = ["ETH", "WETH", "USDC", "USDT", "BTC"]

    def __init__(self):
        self.db = get_database()
        self.coingecko = get_coingecko_client()
        self.price_cache = {}
        self.cache_ttl = 300
        self.last_update = 0.0
        self.update_interval = 3600.0
        self._running = False
        self._update_task = None

        logger.info("Price Oracle initialized")

    async def start(self):
        """Start the price oracle service"""
        if self._running:
            return

        self._running = True

        if await self.coingecko.ping():
            logger.info("CoinGecko API connectivity verified")
        else:
            logger.warning("CoinGecko API ping failed, but continuing...")

        await self.update_all_prices()

        self._update_task = asyncio.create_task(self._price_update_loop())
        logger.info("Price Oracle started")

    async def stop(self):
        """Stop the price oracle service"""
        if not self._running:
            return

        self._running = False

        if self._update_task:
            self._update_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._update_task

        await self.coingecko.close()
        logger.info("Price Oracle stopped")

    async def _price_update_loop(self):
        """Background task to periodically update prices"""
        while self._running:
            try:
                await asyncio.sleep(self.update_interval)
                if self._running:
                    await self.update_all_prices()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in price update loop: {e}")
                await asyncio.sleep(10.0)

    async def update_all_prices(self):
        """Fetch and update prices for all tracked tokens"""
        try:
            logger.info("Updating all token prices...")

            prices = await self.coingecko.get_simple_prices(self.TRACKED_TOKENS)

            if not prices:
                logger.warning("No prices received from CoinGecko")
                return

            updated_count = 0
            for symbol, price_data in prices.items():
                if await self._save_price_data(symbol, price_data):
                    self._update_cache(symbol, price_data)
                    updated_count += 1

            self.last_update = time.time()
            logger.info(f"Updated {updated_count} token prices")

        except Exception as e:
            logger.error(f"Failed to update prices: {e}")

    async def _save_price_data(self, symbol: str, price_data: dict[str, Any]) -> bool:
        """Save price data to database"""
        try:
            success = self.db.save_token_price(
                symbol=symbol, coingecko_id=price_data["coingecko_id"], price_data=price_data
            )

            if success:
                self.db.save_price_history(
                    symbol=symbol,
                    price_usd=price_data["price_usd"],
                    timestamp=price_data.get("last_updated", time.time()),
                    interval_type="hourly",
                )

            return success

        except Exception as e:
            logger.error(f"Failed to save price data for {symbol}: {e}")
            return False

    def _update_cache(self, symbol: str, price_data: dict[str, Any]):
        """Update in-memory price cache"""
        self.price_cache[symbol] = {"data": price_data, "cached_at": time.time()}

    def _is_cache_valid(self, symbol: str) -> bool:
        """Check if cached price is still valid"""
        if symbol not in self.price_cache:
            return False

        cached_at = self.price_cache[symbol]["cached_at"]
        return (time.time() - cached_at) < self.cache_ttl

    async def get_price(self, symbol: str) -> dict[str, Any] | None:
        """Get current price for a token

        Args:
            symbol: Token symbol (e.g., 'ETH', 'USDC')

        Returns:
            Price data dict or None if not available
        """
        symbol = symbol.upper()

        if self._is_cache_valid(symbol):
            return self.price_cache[symbol]["data"]

        db_price = self.db.get_latest_price(symbol)
        if db_price and (time.time() - db_price["timestamp"]) < 600:
            price_data = {
                "coingecko_id": db_price["coingecko_id"],
                "price_usd": db_price["price_usd"],
                "market_cap": db_price.get("market_cap"),
                "volume_24h": db_price.get("volume_24h"),
                "price_change_24h": db_price.get("price_change_24h"),
                "last_updated": db_price["last_updated"],
            }
            self._update_cache(symbol, price_data)
            return price_data

        if symbol in self.TRACKED_TOKENS:
            try:
                price_data = await self.coingecko.get_token_price(symbol)
                if price_data:
                    await self._save_price_data(symbol, price_data)
                    self._update_cache(symbol, price_data)
                    return price_data
            except Exception as e:
                logger.error(f"Failed to fetch price for {symbol}: {e}")

        return None

    async def get_all_prices(self) -> dict[str, dict[str, Any]]:
        """Get current prices for all tracked tokens"""
        prices = {}

        for symbol in self.TRACKED_TOKENS:
            price_data = await self.get_price(symbol)
            if price_data:
                prices[symbol] = price_data

        return prices

    async def get_price_history(self, symbol: str, timeframe: str = "24h") -> list[dict[str, Any]]:
        """Get price history for a token

        Args:
            symbol: Token symbol
            timeframe: Time period ('1h', '24h', '7d', '30d')

        Returns:
            List of historical price points
        """
        symbol = symbol.upper()

        now = time.time()
        if timeframe == "1h":
            since = now - 3600
            limit = 60
        elif timeframe == "24h":
            since = now - 86400
            limit = 24
        elif timeframe == "7d":
            since = now - (7 * 86400)
            limit = 168
        elif timeframe == "30d":
            since = now - (30 * 86400)
            limit = 720
        else:
            since = now - 86400
            limit = 24

        history = self.db.get_price_history(symbol, since=since, limit=limit)

        if len(history) < limit // 2 and symbol in self.TRACKED_TOKENS:
            try:
                days = 1 if timeframe in ["1h", "24h"] else (7 if timeframe == "7d" else 30)
                cg_history = await self.coingecko.get_historical_prices(symbol, days=days)

                for point in cg_history:
                    self.db.save_price_history(
                        symbol=point["symbol"],
                        price_usd=point["price_usd"],
                        timestamp=point["timestamp"],
                        interval_type="hourly",
                    )

                history = self.db.get_price_history(symbol, since=since, limit=limit)

            except Exception as e:
                logger.error(f"Failed to fetch price history for {symbol}: {e}")

        return history

    async def calculate_portfolio_value(self, balances: dict[str, float]) -> dict[str, Any]:
        """Calculate total portfolio value in USD

        Args:
            balances: Dict mapping token symbol to balance amount

        Returns:
            Portfolio valuation data
        """
        total_usd = 0.0
        token_values = {}

        for symbol, balance in balances.items():
            if balance <= 0:
                continue

            price_data = await self.get_price(symbol)
            if price_data:
                price_usd = price_data["price_usd"]
                value_usd = balance * price_usd
                total_usd += value_usd

                token_values[symbol] = {
                    "balance": balance,
                    "price_usd": price_usd,
                    "value_usd": value_usd,
                    "percentage": 0.0,
                }

        if total_usd > 0:
            for token_data in token_values.values():
                token_data["percentage"] = (token_data["value_usd"] / total_usd) * 100

        return {"total_value_usd": total_usd, "tokens": token_values, "timestamp": time.time()}

    def get_status(self) -> dict[str, Any]:
        """Get price oracle status"""
        return {
            "running": self._running,
            "last_update": self.last_update,
            "cached_tokens": list(self.price_cache.keys()),
            "tracked_tokens": self.TRACKED_TOKENS,
            "update_interval": self.update_interval,
            "cache_ttl": self.cache_ttl,
        }

    async def cleanup_old_data(self, days: int = 30):
        """Cleanup old price data"""
        try:
            success = self.db.cleanup_old_prices(days)
            if success:
                logger.info(f"Cleaned up price data older than {days} days")
            return success
        except Exception as e:
            logger.error(f"Failed to cleanup old price data: {e}")
            return False


_price_oracle = None


def get_price_oracle() -> PriceOracle:
    """Get or create price oracle instance"""
    global _price_oracle
    if _price_oracle is None:
        _price_oracle = PriceOracle()
    return _price_oracle
