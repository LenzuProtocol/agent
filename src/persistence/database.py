"""
SQLite database operations for agent persistence
"""

import logging
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class AgentDatabase:
    """SQLite database manager for agent persistence"""

    def __init__(self, db_path: str = "agent_state.db"):
        """Initialize database connection"""
        self.db_path = db_path
        self._lock = threading.RLock()

        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        self._init_database()
        logger.info(f"Initialized agent database at {db_path}")

    @contextmanager
    def get_connection(self):
        """Get database connection with proper locking"""
        with self._lock:
            conn = sqlite3.connect(self.db_path, timeout=30.0)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()

    def _init_database(self):
        """Initialize database schema"""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_address TEXT PRIMARY KEY,
                    enabled BOOLEAN NOT NULL DEFAULT 0,
                    registered_at REAL NOT NULL,
                    initial_deposit_usd REAL DEFAULT 0.0,
                    last_active REAL,
                    total_iterations INTEGER DEFAULT 0,
                    total_actions_executed INTEGER DEFAULT 0,
                    successful_actions INTEGER DEFAULT 0,
                    failed_actions INTEGER DEFAULT 0,
                    total_gas_used INTEGER DEFAULT 0,
                    total_gas_cost_usd REAL DEFAULT 0.0,
                    total_runtime_seconds REAL DEFAULT 0.0,
                    updated_at REAL NOT NULL DEFAULT (strftime('%s', 'now'))
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS agent_states (
                    user_address TEXT PRIMARY KEY,
                    running BOOLEAN NOT NULL DEFAULT 0,
                    iteration_count INTEGER DEFAULT 0,
                    last_iteration REAL,
                    last_sensor_data TEXT,  -- JSON
                    last_decision TEXT,     -- JSON
                    updated_at REAL NOT NULL DEFAULT (strftime('%s', 'now')),
                    FOREIGN KEY (user_address) REFERENCES users (user_address)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_address TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    stt_balance REAL DEFAULT 0.0,
                    weth_balance REAL DEFAULT 0.0,
                    usdc_balance REAL DEFAULT 0.0,
                    total_value_usd REAL DEFAULT 0.0,
                    elix_active BOOLEAN DEFAULT 0,
                    elix_weth_deployed REAL DEFAULT 0.0,
                    elix_usdc_deployed REAL DEFAULT 0.0,
                    tokos_supplied REAL DEFAULT 0.0,
                    tokos_borrowed REAL DEFAULT 0.0,
                    health_factor REAL DEFAULT 0.0,
                    total_pnl_usd REAL DEFAULT 0.0,
                    pnl_percentage REAL DEFAULT 0.0,
                    FOREIGN KEY (user_address) REFERENCES users (user_address)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_address TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    action TEXT NOT NULL,
                    params TEXT,  -- JSON
                    tx_hash TEXT,
                    status TEXT DEFAULT 'pending',
                    gas_used INTEGER DEFAULT 0,
                    gas_price INTEGER DEFAULT 0,
                    gas_cost_usd REAL DEFAULT 0.0,
                    reasoning TEXT,
                    FOREIGN KEY (user_address) REFERENCES users (user_address)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS system_state (
                    key TEXT PRIMARY KEY,
                    value TEXT,  -- JSON
                    updated_at REAL NOT NULL DEFAULT (strftime('%s', 'now'))
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS token_prices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    coingecko_id TEXT NOT NULL,
                    price_usd REAL NOT NULL,
                    market_cap REAL,
                    volume_24h REAL,
                    price_change_24h REAL,
                    last_updated REAL NOT NULL,
                    timestamp REAL NOT NULL DEFAULT (strftime('%s', 'now')),
                    UNIQUE(symbol, timestamp)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS price_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    price_usd REAL NOT NULL,
                    timestamp REAL NOT NULL,
                    interval_type TEXT DEFAULT 'hourly'  -- hourly, daily, etc
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_snapshots_user_time
                ON portfolio_snapshots (user_address, timestamp)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_transactions_user_time
                ON transactions (user_address, timestamp)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_token_prices_symbol_time
                ON token_prices (symbol, timestamp)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_price_history_symbol_time
                ON price_history (symbol, timestamp)
            """)

            conn.commit()

    def save_user(
        self, user_address: str, enabled: bool = True, registered_at: float | None = None
    ) -> bool:
        """Save or update user registration"""
        try:
            with self.get_connection() as conn:
                if registered_at is None:
                    registered_at = time.time()

                conn.execute(
                    """
                    INSERT OR REPLACE INTO users
                    (user_address, enabled, registered_at, updated_at)
                    VALUES (?, ?, ?, ?)
                """,
                    (user_address, enabled, registered_at, time.time()),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to save user {user_address}: {e}")
            return False

    def get_user(self, user_address: str) -> dict[str, Any] | None:
        """Get user data"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    SELECT * FROM users WHERE user_address = ?
                """,
                    (user_address,),
                )

                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"Failed to get user {user_address}: {e}")
            return None

    def get_all_users(self) -> list[dict[str, Any]]:
        """Get all registered users"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute("SELECT * FROM users ORDER BY registered_at")
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"Failed to get all users: {e}")
            return []

    def update_user_config(self, user_address: str, enabled: bool) -> bool:
        """Update user configuration"""
        try:
            with self.get_connection() as conn:
                conn.execute(
                    """
                    UPDATE users SET enabled = ?, updated_at = ?
                    WHERE user_address = ?
                """,
                    (enabled, time.time(), user_address),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to update user config {user_address}: {e}")
            return False

    def save_agent_state(
        self,
        user_address: str,
        running: bool,
        iteration_count: int = 0,
        last_iteration: float | None = None,
        last_sensor_data: str | None = None,
        last_decision: str | None = None,
    ) -> bool:
        """Save agent running state"""
        try:
            with self.get_connection() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO agent_states
                    (user_address, running, iteration_count, last_iteration,
                     last_sensor_data, last_decision, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        user_address,
                        running,
                        iteration_count,
                        last_iteration,
                        last_sensor_data,
                        last_decision,
                        time.time(),
                    ),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to save agent state {user_address}: {e}")
            return False

    def get_agent_state(self, user_address: str) -> dict[str, Any] | None:
        """Get agent state"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    SELECT * FROM agent_states WHERE user_address = ?
                """,
                    (user_address,),
                )

                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"Failed to get agent state {user_address}: {e}")
            return None

    def get_all_agent_states(self) -> list[dict[str, Any]]:
        """Get all agent states"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute("SELECT * FROM agent_states")
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"Failed to get agent states: {e}")
            return []

    def save_portfolio_snapshot(self, user_address: str, snapshot_data: dict[str, Any]) -> bool:
        """Save portfolio snapshot"""
        try:
            with self.get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO portfolio_snapshots
                    (user_address, timestamp, stt_balance, weth_balance, usdc_balance,
                     total_value_usd, elix_active, elix_weth_deployed, elix_usdc_deployed,
                     tokos_supplied, tokos_borrowed, health_factor, total_pnl_usd, pnl_percentage)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        user_address,
                        snapshot_data.get("timestamp", time.time()),
                        snapshot_data.get("stt_balance", 0.0),
                        snapshot_data.get("weth_balance", 0.0),
                        snapshot_data.get("usdc_balance", 0.0),
                        snapshot_data.get("total_value_usd", 0.0),
                        snapshot_data.get("elix_active", False),
                        snapshot_data.get("elix_weth_deployed", 0.0),
                        snapshot_data.get("elix_usdc_deployed", 0.0),
                        snapshot_data.get("tokos_supplied", 0.0),
                        snapshot_data.get("tokos_borrowed", 0.0),
                        snapshot_data.get("health_factor", 0.0),
                        snapshot_data.get("total_pnl_usd", 0.0),
                        snapshot_data.get("pnl_percentage", 0.0),
                    ),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to save snapshot for {user_address}: {e}")
            return False

    def get_portfolio_snapshots(
        self, user_address: str, since: float | None = None, limit: int = 1000
    ) -> list[dict[str, Any]]:
        """Get portfolio snapshots for user"""
        try:
            with self.get_connection() as conn:
                if since:
                    cursor = conn.execute(
                        """
                        SELECT * FROM portfolio_snapshots
                        WHERE user_address = ? AND timestamp >= ?
                        ORDER BY timestamp DESC LIMIT ?
                    """,
                        (user_address, since, limit),
                    )
                else:
                    cursor = conn.execute(
                        """
                        SELECT * FROM portfolio_snapshots
                        WHERE user_address = ?
                        ORDER BY timestamp DESC LIMIT ?
                    """,
                        (user_address, limit),
                    )

                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"Failed to get snapshots for {user_address}: {e}")
            return []

    def save_transaction(self, user_address: str, transaction_data: dict[str, Any]) -> bool:
        """Save transaction record"""
        try:
            with self.get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO transactions
                    (user_address, timestamp, action, params, tx_hash, status,
                     gas_used, gas_price, gas_cost_usd, reasoning)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        user_address,
                        transaction_data.get("timestamp", time.time()),
                        transaction_data.get("action", ""),
                        transaction_data.get("params", "{}"),
                        transaction_data.get("tx_hash"),
                        transaction_data.get("status", "pending"),
                        transaction_data.get("gas_used", 0),
                        transaction_data.get("gas_price", 0),
                        transaction_data.get("gas_cost_usd", 0.0),
                        transaction_data.get("reasoning", ""),
                    ),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to save transaction for {user_address}: {e}")
            return False

    def get_transactions(self, user_address: str, limit: int = 100) -> list[dict[str, Any]]:
        """Get transaction history for user"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    SELECT * FROM transactions
                    WHERE user_address = ?
                    ORDER BY timestamp DESC LIMIT ?
                """,
                    (user_address, limit),
                )

                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"Failed to get transactions for {user_address}: {e}")
            return []

    def update_user_statistics(self, user_address: str, stats: dict[str, Any]) -> bool:
        """Update user statistics"""
        try:
            with self.get_connection() as conn:
                conn.execute(
                    """
                    UPDATE users SET
                        initial_deposit_usd = ?,
                        last_active = ?,
                        total_iterations = ?,
                        total_actions_executed = ?,
                        successful_actions = ?,
                        failed_actions = ?,
                        total_gas_used = ?,
                        total_gas_cost_usd = ?,
                        total_runtime_seconds = ?,
                        updated_at = ?
                    WHERE user_address = ?
                """,
                    (
                        stats.get("initial_deposit_usd", 0.0),
                        stats.get("last_active"),
                        stats.get("total_iterations", 0),
                        stats.get("total_actions_executed", 0),
                        stats.get("successful_actions", 0),
                        stats.get("failed_actions", 0),
                        stats.get("total_gas_used", 0),
                        stats.get("total_gas_cost_usd", 0.0),
                        stats.get("total_runtime_seconds", 0.0),
                        time.time(),
                        user_address,
                    ),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to update statistics for {user_address}: {e}")
            return False

    def save_system_state(self, key: str, value: str) -> bool:
        """Save system state value"""
        try:
            with self.get_connection() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO system_state (key, value, updated_at)
                    VALUES (?, ?, ?)
                """,
                    (key, value, time.time()),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to save system state {key}: {e}")
            return False

    def get_system_state(self, key: str) -> str | None:
        """Get system state value"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    SELECT value FROM system_state WHERE key = ?
                """,
                    (key,),
                )

                row = cursor.fetchone()
                return row[0] if row else None
        except Exception as e:
            logger.error(f"Failed to get system state {key}: {e}")
            return None

    def save_token_price(self, symbol: str, coingecko_id: str, price_data: dict[str, Any]) -> bool:
        """Save current token price data"""
        try:
            with self.get_connection() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO token_prices
                    (symbol, coingecko_id, price_usd, market_cap, volume_24h,
                     price_change_24h, last_updated, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        symbol,
                        coingecko_id,
                        price_data.get("price_usd", 0.0),
                        price_data.get("market_cap"),
                        price_data.get("volume_24h"),
                        price_data.get("price_change_24h"),
                        price_data.get("last_updated", time.time()),
                        time.time(),
                    ),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to save price for {symbol}: {e}")
            return False

    def get_latest_price(self, symbol: str) -> dict[str, Any] | None:
        """Get latest price for a token"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    """
                    SELECT * FROM token_prices
                    WHERE symbol = ?
                    ORDER BY timestamp DESC LIMIT 1
                """,
                    (symbol,),
                )

                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"Failed to get latest price for {symbol}: {e}")
            return None

    def get_all_latest_prices(self) -> dict[str, dict[str, Any]]:
        """Get latest prices for all tokens"""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute("""
                    SELECT * FROM token_prices tp1
                    WHERE tp1.timestamp = (
                        SELECT MAX(tp2.timestamp) FROM token_prices tp2
                        WHERE tp2.symbol = tp1.symbol
                    )
                """)

                prices = {}
                for row in cursor.fetchall():
                    row_dict = dict(row)
                    prices[row_dict["symbol"]] = row_dict

                return prices
        except Exception as e:
            logger.error(f"Failed to get all latest prices: {e}")
            return {}

    def save_price_history(
        self,
        symbol: str,
        price_usd: float,
        timestamp: float | None = None,
        interval_type: str = "hourly",
    ) -> bool:
        """Save price history data point"""
        try:
            with self.get_connection() as conn:
                if timestamp is None:
                    timestamp = time.time()

                conn.execute(
                    """
                    INSERT INTO price_history (symbol, price_usd, timestamp, interval_type)
                    VALUES (?, ?, ?, ?)
                """,
                    (symbol, price_usd, timestamp, interval_type),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to save price history for {symbol}: {e}")
            return False

    def get_price_history(
        self,
        symbol: str,
        since: float | None = None,
        interval_type: str = "hourly",
        limit: int = 168,
    ) -> list[dict[str, Any]]:
        """Get price history for a token (default: 7 days hourly)"""
        try:
            with self.get_connection() as conn:
                if since:
                    cursor = conn.execute(
                        """
                        SELECT * FROM price_history
                        WHERE symbol = ? AND timestamp >= ? AND interval_type = ?
                        ORDER BY timestamp DESC LIMIT ?
                    """,
                        (symbol, since, interval_type, limit),
                    )
                else:
                    cursor = conn.execute(
                        """
                        SELECT * FROM price_history
                        WHERE symbol = ? AND interval_type = ?
                        ORDER BY timestamp DESC LIMIT ?
                    """,
                        (symbol, interval_type, limit),
                    )

                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"Failed to get price history for {symbol}: {e}")
            return []

    def cleanup_old_prices(self, days: int = 30) -> bool:
        """Cleanup old price data"""
        try:
            cutoff_time = time.time() - (days * 24 * 3600)

            with self.get_connection() as conn:
                conn.execute(
                    """
                    DELETE FROM token_prices WHERE timestamp < ?
                """,
                    (cutoff_time,),
                )

                conn.execute(
                    """
                    DELETE FROM price_history
                    WHERE timestamp < ? AND interval_type = 'hourly'
                """,
                    (cutoff_time,),
                )

                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to cleanup old prices: {e}")
            return False

    def cleanup_old_data(self, days: int = 30) -> bool:
        """Remove old data to keep database size manageable"""
        try:
            cutoff_time = time.time() - (days * 24 * 3600)

            with self.get_connection() as conn:
                conn.execute(
                    """
                    DELETE FROM portfolio_snapshots
                    WHERE timestamp < ? AND id NOT IN (
                        SELECT id FROM portfolio_snapshots
                        WHERE user_address = portfolio_snapshots.user_address
                        ORDER BY timestamp DESC LIMIT 100
                    )
                """,
                    (cutoff_time,),
                )

                conn.execute(
                    """
                    DELETE FROM transactions
                    WHERE timestamp < ? AND id NOT IN (
                        SELECT id FROM transactions
                        WHERE user_address = transactions.user_address
                        ORDER BY timestamp DESC LIMIT 50
                    )
                """,
                    (cutoff_time,),
                )

                conn.commit()
                logger.info(f"Cleaned up data older than {days} days")
                return True
        except Exception as e:
            logger.error(f"Failed to cleanup old data: {e}")
            return False


_database = None


def get_database(db_path: str = "agent_state.db") -> AgentDatabase:
    """Get or create database instance"""
    global _database
    if _database is None:
        _database = AgentDatabase(db_path)
    return _database
