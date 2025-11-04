"""
CoinGecko API client for fetching cryptocurrency prices
"""

import asyncio
import logging
import time
from typing import Any, ClassVar

import aiohttp

logger = logging.getLogger(__name__)


class CoinGeckoClient:
    """Client for interacting with CoinGecko API"""

    BASE_URL = "https://api.coingecko.com/api/v3"

    TOKEN_MAPPING: ClassVar[dict[str, str]] = {
        "ETH": "ethereum",
        "WETH": "ethereum",
        "USDC": "usd-coin",
        "USDT": "tether",
        "BTC": "bitcoin",
        "BNB": "binancecoin",
        "MATIC": "matic-network",
        "AVAX": "avalanche-2",
        "LINK": "chainlink",
        "UNI": "uniswap",
    }

    def __init__(self, api_key: str | None = None):
        """Initialize CoinGecko client

        Args:
            api_key: Optional CoinGecko Pro API key for higher rate limits
        """
        self.api_key = api_key
        self.session = None
        self.rate_limit_delay = 1.0
        self.last_request_time = 0.0

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session"""
        if self.session is None or self.session.closed:
            headers = {"User-Agent": "Lenzu-Agent/1.0", "Accept": "application/json"}
            if self.api_key:
                headers["x-cg-pro-api-key"] = self.api_key
                self.rate_limit_delay = 0.1

            timeout = aiohttp.ClientTimeout(total=30)
            self.session = aiohttp.ClientSession(headers=headers, timeout=timeout)

        return self.session

    async def _rate_limit(self):
        """Implement rate limiting"""
        now = time.time()
        time_since_last = now - self.last_request_time
        if time_since_last < self.rate_limit_delay:
            await asyncio.sleep(self.rate_limit_delay - time_since_last)
        self.last_request_time = time.time()

    async def _make_request(
        self, endpoint: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        """Make HTTP request to CoinGecko API"""
        await self._rate_limit()

        session = await self._get_session()
        url = f"{self.BASE_URL}/{endpoint}"

        try:
            async with session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    logger.debug(f"CoinGecko API success: {endpoint}")
                    return data
                elif response.status == 429:
                    logger.warning("CoinGecko API rate limited, backing off...")
                    await asyncio.sleep(5.0)
                    return None
                else:
                    logger.error(f"CoinGecko API error {response.status}: {endpoint}")
                    return None

        except asyncio.TimeoutError:
            logger.error(f"CoinGecko API timeout: {endpoint}")
            return None
        except Exception as e:
            logger.error(f"CoinGecko API exception: {e}")
            return None

    async def get_simple_prices(self, symbols: list[str]) -> dict[str, dict[str, Any]]:
        """Get current prices for multiple tokens

        Args:
            symbols: List of token symbols (e.g., ['ETH', 'USDC'])

        Returns:
            Dict mapping symbol to price data
        """

        coingecko_ids = []
        symbol_to_id = {}

        for symbol in symbols:
            if symbol in self.TOKEN_MAPPING:
                cg_id = self.TOKEN_MAPPING[symbol]
                coingecko_ids.append(cg_id)
                symbol_to_id[cg_id] = symbol
            else:
                logger.warning(f"Unknown token symbol: {symbol}")

        if not coingecko_ids:
            return {}

        params = {
            "ids": ",".join(coingecko_ids),
            "vs_currencies": "usd",
            "include_market_cap": "true",
            "include_24hr_vol": "true",
            "include_24hr_change": "true",
            "include_last_updated_at": "true",
        }

        data = await self._make_request("simple/price", params)
        if not data:
            return {}

        result = {}
        for cg_id, price_data in data.items():
            if cg_id in symbol_to_id:
                symbol = symbol_to_id[cg_id]
                result[symbol] = {
                    "coingecko_id": cg_id,
                    "price_usd": price_data.get("usd", 0.0),
                    "market_cap": price_data.get("usd_market_cap"),
                    "volume_24h": price_data.get("usd_24h_vol"),
                    "price_change_24h": price_data.get("usd_24h_change"),
                    "last_updated": price_data.get("last_updated_at", time.time()),
                }

        return result

    async def get_token_price(self, symbol: str) -> dict[str, Any] | None:
        """Get current price for a single token"""
        prices = await self.get_simple_prices([symbol])
        return prices.get(symbol)

    async def get_historical_prices(self, symbol: str, days: int = 7) -> list[dict[str, Any]]:
        """Get historical prices for a token

        Args:
            symbol: Token symbol
            days: Number of days of history (1-365)

        Returns:
            List of price points with timestamp and price
        """
        if symbol not in self.TOKEN_MAPPING:
            logger.warning(f"Unknown token symbol: {symbol}")
            return []

        cg_id = self.TOKEN_MAPPING[symbol]
        params = {
            "vs_currency": "usd",
            "days": str(days),
            "interval": "hourly" if days <= 90 else "daily",
        }

        data = await self._make_request(f"coins/{cg_id}/market_chart", params)
        if not data or "prices" not in data:
            return []

        prices = []
        for price_point in data["prices"]:
            timestamp_ms, price = price_point
            prices.append(
                {
                    "symbol": symbol,
                    "price_usd": price,
                    "timestamp": timestamp_ms / 1000.0,
                }
            )

        return prices

    async def get_trending_tokens(self) -> list[dict[str, Any]]:
        """Get trending tokens from CoinGecko"""
        data = await self._make_request("search/trending")
        if not data or "coins" not in data:
            return []

        trending = []
        for coin in data["coins"][:10]:
            coin_data = coin.get("item", {})
            trending.append(
                {
                    "symbol": coin_data.get("symbol", "").upper(),
                    "name": coin_data.get("name", ""),
                    "coingecko_id": coin_data.get("id", ""),
                    "market_cap_rank": coin_data.get("market_cap_rank"),
                    "price_btc": coin_data.get("price_btc"),
                }
            )

        return trending

    async def ping(self) -> bool:
        """Ping CoinGecko API to check connectivity"""
        data = await self._make_request("ping")
        return data is not None and data.get("gecko_says") == "(V3) To the Moon!"

    async def close(self):
        """Close the HTTP session"""
        if self.session and not self.session.closed:
            await self.session.close()


_coingecko_client = None


def get_coingecko_client(api_key: str | None = None) -> CoinGeckoClient:
    """Get or create CoinGecko client instance"""
    global _coingecko_client
    if _coingecko_client is None:
        _coingecko_client = CoinGeckoClient(api_key)
    return _coingecko_client
