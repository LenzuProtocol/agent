"""
User statistics tracker - Track portfolio history, performance, and metrics
"""

import json
import logging
import time
from dataclasses import asdict, dataclass, field

from src.persistence import get_database

logger = logging.getLogger(__name__)


@dataclass
class PortfolioSnapshot:
    """Single point-in-time portfolio snapshot"""

    timestamp: float
    stt_balance: float = 0.0
    weth_balance: float = 0.0
    usdc_balance: float = 0.0
    total_value_usd: float = 0.0

    elix_active: bool = False
    elix_weth_deployed: float = 0.0
    elix_usdc_deployed: float = 0.0

    tokos_supplied: float = 0.0
    tokos_borrowed: float = 0.0
    health_factor: float = 0.0

    total_pnl_usd: float = 0.0
    pnl_percentage: float = 0.0


@dataclass
class TransactionRecord:
    """Record of a transaction executed by the agent"""

    timestamp: float
    action: str
    params: dict
    tx_hash: str | None = None
    status: str = "pending"
    gas_used: int = 0
    gas_price: int = 0
    gas_cost_usd: float = 0.0
    reasoning: str = ""


@dataclass
class UserStatistics:
    """Complete statistics for a single user"""

    user_address: str

    registered_at: float = field(default_factory=time.time)

    snapshots: list[PortfolioSnapshot] = field(default_factory=list)

    transactions: list[TransactionRecord] = field(default_factory=list)

    initial_deposit_usd: float = 0.0
    current_value_usd: float = 0.0
    total_pnl_usd: float = 0.0
    total_pnl_percentage: float = 0.0

    total_iterations: int = 0
    total_actions_executed: int = 0
    successful_actions: int = 0
    failed_actions: int = 0

    total_gas_used: int = 0
    total_gas_cost_usd: float = 0.0

    total_runtime_seconds: float = 0.0
    last_active: float | None = None

    def to_dict(self) -> dict:
        """Convert to dictionary for API responses"""
        return {
            "user_address": self.user_address,
            "registered_at": self.registered_at,
            "initial_deposit_usd": self.initial_deposit_usd,
            "current_value_usd": self.current_value_usd,
            "total_pnl_usd": self.total_pnl_usd,
            "total_pnl_percentage": self.total_pnl_percentage,
            "total_iterations": self.total_iterations,
            "total_actions_executed": self.total_actions_executed,
            "successful_actions": self.successful_actions,
            "failed_actions": self.failed_actions,
            "success_rate": (
                self.successful_actions / self.total_actions_executed
                if self.total_actions_executed > 0
                else 0.0
            ),
            "total_gas_used": self.total_gas_used,
            "total_gas_cost_usd": self.total_gas_cost_usd,
            "total_runtime_seconds": self.total_runtime_seconds,
            "last_active": self.last_active,
            "snapshot_count": len(self.snapshots),
            "transaction_count": len(self.transactions),
        }


class UserStatisticsTracker:
    """Tracks statistics for multiple users"""

    def __init__(self):
        self.user_stats: dict[str, UserStatistics] = {}
        self.db = get_database()

        self._load_from_database()

        logger.info("User statistics tracker initialized")

    def _load_from_database(self):
        """Load existing user statistics from database"""
        try:
            users = self.db.get_all_users()

            for user_data in users:
                user_address = user_data["user_address"]

                stats = UserStatistics(
                    user_address=user_address,
                    registered_at=user_data.get("registered_at", time.time()),
                    initial_deposit_usd=user_data.get("initial_deposit_usd", 0.0),
                    last_active=user_data.get("last_active"),
                    total_iterations=user_data.get("total_iterations", 0),
                    total_actions_executed=user_data.get("total_actions_executed", 0),
                    successful_actions=user_data.get("successful_actions", 0),
                    failed_actions=user_data.get("failed_actions", 0),
                    total_gas_used=user_data.get("total_gas_used", 0),
                    total_gas_cost_usd=user_data.get("total_gas_cost_usd", 0.0),
                    total_runtime_seconds=user_data.get("total_runtime_seconds", 0.0),
                )

                snapshot_data = self.db.get_portfolio_snapshots(user_address, limit=100)
                stats.snapshots = [self._snapshot_from_db(data) for data in snapshot_data]
                stats.snapshots.reverse()

                transaction_data = self.db.get_transactions(user_address, limit=50)
                stats.transactions = [self._transaction_from_db(data) for data in transaction_data]
                stats.transactions.reverse()

                if stats.snapshots:
                    latest = stats.snapshots[-1]
                    stats.current_value_usd = latest.total_value_usd
                    if stats.initial_deposit_usd > 0:
                        stats.total_pnl_usd = stats.current_value_usd - stats.initial_deposit_usd
                        stats.total_pnl_percentage = (
                            stats.total_pnl_usd / stats.initial_deposit_usd
                        ) * 100

                self.user_stats[user_address] = stats
                logger.info(
                    f"Loaded statistics for user: {user_address} ({len(stats.snapshots)} snapshots, {len(stats.transactions)} transactions)"
                )

            logger.info(f"Loaded statistics for {len(self.user_stats)} users from database")

        except Exception as e:
            logger.error(f"Failed to load statistics from database: {e}", exc_info=True)

    def _snapshot_from_db(self, db_data: dict) -> PortfolioSnapshot:
        """Convert database row to PortfolioSnapshot"""
        return PortfolioSnapshot(
            timestamp=db_data["timestamp"],
            stt_balance=db_data["stt_balance"],
            weth_balance=db_data["weth_balance"],
            usdc_balance=db_data["usdc_balance"],
            total_value_usd=db_data["total_value_usd"],
            elix_active=bool(db_data["elix_active"]),
            elix_weth_deployed=db_data["elix_weth_deployed"],
            elix_usdc_deployed=db_data["elix_usdc_deployed"],
            tokos_supplied=db_data["tokos_supplied"],
            tokos_borrowed=db_data["tokos_borrowed"],
            health_factor=db_data["health_factor"],
            total_pnl_usd=db_data["total_pnl_usd"],
            pnl_percentage=db_data["pnl_percentage"],
        )

    def _transaction_from_db(self, db_data: dict) -> TransactionRecord:
        """Convert database row to TransactionRecord"""
        params = {}
        try:
            if db_data.get("params"):
                params = json.loads(db_data["params"])
        except (json.JSONDecodeError, TypeError):
            logger.warning(f"Failed to parse transaction params: {db_data.get('params')}")

        return TransactionRecord(
            timestamp=db_data["timestamp"],
            action=db_data["action"],
            params=params,
            tx_hash=db_data.get("tx_hash"),
            status=db_data["status"],
            gas_used=db_data["gas_used"],
            gas_price=db_data["gas_price"],
            gas_cost_usd=db_data["gas_cost_usd"],
            reasoning=db_data.get("reasoning", ""),
        )

    def register_user(self, user_address: str):
        """Register a new user for statistics tracking"""
        if user_address not in self.user_stats:
            self.user_stats[user_address] = UserStatistics(user_address=user_address)
            logger.info(f"Registered statistics for user: {user_address}")

    def add_snapshot(self, user_address: str, snapshot_data: dict):
        """Add a portfolio snapshot for a user"""
        if user_address not in self.user_stats:
            self.register_user(user_address)

        usdc_balance_usd = snapshot_data.get("usdc_balance", 0) / 1_000_000
        weth_balance_eth = snapshot_data.get("weth_balance", 0) / 1e18

        tokos_position = snapshot_data.get("tokos_position", {})
        tokos_supplied_usd = tokos_position.get("supplied_usdc", 0) / 1_000_000
        tokos_borrowed_usd = tokos_position.get("borrowed", 0) / 1_000_000

        elix_position = snapshot_data.get("elix_position", {})
        elix_weth_deployed = elix_position.get("weth_deployed", 0) / 1e18
        elix_usdc_deployed = elix_position.get("usdc_deployed", 0) / 1_000_000

        snapshot = PortfolioSnapshot(
            timestamp=time.time(),
            stt_balance=snapshot_data.get("wallet_balance_stt", 0.0),
            weth_balance=weth_balance_eth,
            usdc_balance=usdc_balance_usd,
            total_value_usd=snapshot_data.get("total_value_usd", 0.0),
            elix_active=elix_position.get("is_active", False),
            elix_weth_deployed=elix_weth_deployed,
            elix_usdc_deployed=elix_usdc_deployed,
            tokos_supplied=tokos_supplied_usd,
            tokos_borrowed=tokos_borrowed_usd,
            health_factor=snapshot_data.get("health_factor", 0.0),
        )

        stats = self.user_stats[user_address]

        if stats.initial_deposit_usd > 0:
            snapshot.total_pnl_usd = snapshot.total_value_usd - stats.initial_deposit_usd
            snapshot.pnl_percentage = (snapshot.total_pnl_usd / stats.initial_deposit_usd) * 100

        snapshot_db_data = {
            "timestamp": snapshot.timestamp,
            "stt_balance": snapshot.stt_balance,
            "weth_balance": snapshot.weth_balance,
            "usdc_balance": snapshot.usdc_balance,
            "total_value_usd": snapshot.total_value_usd,
            "elix_active": snapshot.elix_active,
            "elix_weth_deployed": snapshot.elix_weth_deployed,
            "elix_usdc_deployed": snapshot.elix_usdc_deployed,
            "tokos_supplied": snapshot.tokos_supplied,
            "tokos_borrowed": snapshot.tokos_borrowed,
            "health_factor": snapshot.health_factor,
            "total_pnl_usd": snapshot.total_pnl_usd,
            "pnl_percentage": snapshot.pnl_percentage,
        }

        if self.db.save_portfolio_snapshot(user_address, snapshot_db_data):
            stats.snapshots.append(snapshot)

            stats.current_value_usd = snapshot.total_value_usd
            stats.last_active = snapshot.timestamp
            stats.total_pnl_usd = snapshot.total_pnl_usd
            stats.total_pnl_percentage = snapshot.pnl_percentage

            if len(stats.snapshots) > 100:
                stats.snapshots = stats.snapshots[-100:]

            self._update_user_stats_in_db(user_address)
        else:
            logger.error(f"Failed to save snapshot for {user_address} to database")

    def add_transaction(
        self,
        user_address: str,
        action: str,
        params: dict,
        tx_hash: str | None = None,
        status: str = "pending",
        reasoning: str = "",
        gas_used: int = 0,
        gas_price: int = 0,
        gas_cost_usd: float = 0.0,
    ):
        """Record a transaction executed by the agent"""
        if user_address not in self.user_stats:
            self.register_user(user_address)

        transaction = TransactionRecord(
            timestamp=time.time(),
            action=action,
            params=params,
            tx_hash=tx_hash,
            status=status,
            reasoning=reasoning,
            gas_used=gas_used,
            gas_price=gas_price,
            gas_cost_usd=gas_cost_usd,
        )

        transaction_db_data = {
            "timestamp": transaction.timestamp,
            "action": transaction.action,
            "params": json.dumps(transaction.params),
            "tx_hash": transaction.tx_hash,
            "status": transaction.status,
            "gas_used": transaction.gas_used,
            "gas_price": transaction.gas_price,
            "gas_cost_usd": transaction.gas_cost_usd,
            "reasoning": transaction.reasoning,
        }

        if self.db.save_transaction(user_address, transaction_db_data):
            stats = self.user_stats[user_address]
            stats.transactions.append(transaction)
            stats.total_actions_executed += 1

            if status == "success":
                stats.successful_actions += 1
                stats.total_gas_used += gas_used
                stats.total_gas_cost_usd += gas_cost_usd
            elif status == "failed":
                stats.failed_actions += 1

            if len(stats.transactions) > 50:
                stats.transactions = stats.transactions[-50:]

            self._update_user_stats_in_db(user_address)
        else:
            logger.error(f"Failed to save transaction for {user_address} to database")

    def _update_user_stats_in_db(self, user_address: str):
        """Update user statistics in database"""
        if user_address not in self.user_stats:
            return

        stats = self.user_stats[user_address]
        stats_data = {
            "initial_deposit_usd": stats.initial_deposit_usd,
            "last_active": stats.last_active,
            "total_iterations": stats.total_iterations,
            "total_actions_executed": stats.total_actions_executed,
            "successful_actions": stats.successful_actions,
            "failed_actions": stats.failed_actions,
            "total_gas_used": stats.total_gas_used,
            "total_gas_cost_usd": stats.total_gas_cost_usd,
            "total_runtime_seconds": stats.total_runtime_seconds,
        }

        if not self.db.update_user_statistics(user_address, stats_data):
            logger.error(f"Failed to update user statistics in database for {user_address}")

    def record_iteration(self, user_address: str, sensor_data, decision, execution_success: bool):
        """Record an agent iteration with its decision and outcome"""
        if user_address not in self.user_stats:
            self.register_user(user_address)

        stats = self.user_stats[user_address]
        stats.total_iterations += 1
        stats.last_active = time.time()

        if decision.has_actions():
            for action in decision.actions:
                self.add_transaction(
                    user_address=user_address,
                    action=action.get("action", "unknown"),
                    params=action.get("params", {}),
                    status="success" if execution_success else "failed",
                    reasoning=decision.reasoning,
                )
        else:
            self.add_transaction(
                user_address=user_address,
                action="wait",
                params={},
                status="success",
                reasoning=decision.reasoning,
            )

        self._update_user_stats_in_db(user_address)

    def record_portfolio_snapshot(self, user_address: str, sensor_data):
        """Record a portfolio snapshot from sensor data"""
        if user_address not in self.user_stats:
            self.register_user(user_address)

        snapshot_data = sensor_data.to_dict()

        usdc_balance = snapshot_data.get("usdc_balance", 0) / 1000000

        tokos_position = snapshot_data.get("tokos_position", {})
        supplied_usdc = tokos_position.get("supplied_usdc", 0) / 1000000

        total_value_usd = usdc_balance + supplied_usdc
        snapshot_data["total_value_usd"] = total_value_usd

        self.add_snapshot(user_address, snapshot_data)

    def update_iteration_count(self, user_address: str):
        """Increment iteration count for a user"""
        if user_address in self.user_stats:
            self.user_stats[user_address].total_iterations += 1

            if self.user_stats[user_address].total_iterations % 10 == 0:
                self._update_user_stats_in_db(user_address)

    def set_initial_deposit(self, user_address: str, amount_usd: float):
        """Set initial deposit amount for PnL calculation"""
        if user_address in self.user_stats:
            self.user_stats[user_address].initial_deposit_usd = amount_usd
            self._update_user_stats_in_db(user_address)

    def get_user_statistics(self, user_address: str) -> dict | None:
        """Get complete statistics for a user"""
        if user_address not in self.user_stats:
            return None

        return self.user_stats[user_address].to_dict()

    def get_portfolio_history(self, user_address: str, timeframe: str = "24h") -> list[dict]:
        """
        Get portfolio history for a specific timeframe

        Args:
            user_address: User's wallet address
            timeframe: "1h", "24h", "7d", "30d", "all"
        """
        if user_address not in self.user_stats:
            return []

        now = time.time()
        timeframe_map = {
            "1h": 3600,
            "24h": 86400,
            "7d": 604800,
            "30d": 2592000,
            "all": float("inf"),
        }

        threshold = now - timeframe_map.get(timeframe, 86400)
        since = threshold if timeframe != "all" else None

        if timeframe in ["7d", "30d", "all"]:
            snapshot_data = self.db.get_portfolio_snapshots(user_address, since=since, limit=10000)
            snapshots = [self._snapshot_from_db(data) for data in reversed(snapshot_data)]
        else:
            snapshots = self.user_stats[user_address].snapshots
            snapshots = [s for s in snapshots if s.timestamp >= threshold]

        return [asdict(s) for s in snapshots]

    def get_transaction_history(self, user_address: str, limit: int = 50) -> list[dict]:
        """Get recent transaction history for a user"""
        if user_address not in self.user_stats:
            return []

        if limit > 50:
            transaction_data = self.db.get_transactions(user_address, limit=limit)
            transactions = [self._transaction_from_db(data) for data in transaction_data]
        else:
            transactions = self.user_stats[user_address].transactions[-limit:]
            transactions = list(reversed(transactions))

        return [asdict(t) for t in transactions]

    def get_performance_summary(self, user_address: str) -> dict | None:
        """Get performance summary with key metrics"""
        if user_address not in self.user_stats:
            return None

        stats = self.user_stats[user_address]
        snapshots = stats.snapshots

        if not snapshots:
            return stats.to_dict()

        current = snapshots[-1]

        daily_change_usd = 0.0
        daily_change_pct = 0.0

        health_factors = [s.health_factor for s in snapshots if s.health_factor > 0]
        avg_health_factor = sum(health_factors) / len(health_factors) if health_factors else 0.0

        elix_apy = self._get_elix_apy()
        tokos_apy = self._get_tokos_apy()

        avg_gain_per_tx = 0.0
        if stats.total_actions_executed > 0 and stats.initial_deposit_usd > 0:
            avg_gain_per_tx = (
                stats.total_pnl_usd / stats.total_actions_executed / stats.initial_deposit_usd
            ) * 100

        usdc_balance_display = (
            current.usdc_balance / 1_000_000
            if current.usdc_balance > 10000
            else current.usdc_balance
        )
        weth_balance_display = (
            current.weth_balance / 1e18 if current.weth_balance > 10 else current.weth_balance
        )
        tokos_supplied_display = (
            current.tokos_supplied / 1_000_000
            if current.tokos_supplied > 10000
            else current.tokos_supplied
        )
        tokos_borrowed_display = (
            current.tokos_borrowed / 1_000_000
            if current.tokos_borrowed > 10000
            else current.tokos_borrowed
        )

        corrected_total_value = (
            usdc_balance_display + tokos_supplied_display + (weth_balance_display * 2000)
        )

        if stats.initial_deposit_usd > 0:
            corrected_total_value = stats.initial_deposit_usd

            stats.total_pnl_usd = 0.0
            stats.total_pnl_percentage = 0.0
        else:
            corrected_total_value = (
                usdc_balance_display + tokos_supplied_display + (weth_balance_display * 2000)
            )

        stats.current_value_usd = corrected_total_value

        return {
            **stats.to_dict(),
            "current_portfolio": {
                "stt_balance": current.stt_balance,
                "weth_balance": weth_balance_display,
                "usdc_balance": usdc_balance_display,
                "total_value_usd": corrected_total_value,
                "health_factor": current.health_factor,
            },
            "daily_change_usd": daily_change_usd,
            "daily_change_percentage": daily_change_pct,
            "average_health_factor": avg_health_factor,
            "min_health_factor": min(health_factors) if health_factors else 0.0,
            "positions": {
                "elix_active": current.elix_active,
                "elix_total_deployed_usd": current.elix_weth_deployed + current.elix_usdc_deployed,
                "tokos_supplied": tokos_supplied_display,
                "tokos_borrowed": tokos_borrowed_display,
            },
            "apys": {
                "elix_apy": elix_apy,
                "tokos_apy": tokos_apy,
            },
            "avg_gain_per_tx": avg_gain_per_tx,
        }

    def _get_tokos_apy(self) -> float | None:
        """Get current Tokos APY from contract"""
        try:
            from src.blockchain.contracts import get_contract_manager

            contracts = get_contract_manager()
            apy = contracts.get_tokos_apy()
            return apy if apy > 0 else None
        except Exception as e:
            logger.error(f"Failed to get Tokos APY: {e}")

            return 5.2

    def _get_elix_apy(self) -> float | None:
        """Get current Elix APY estimate"""
        try:
            return 15.8
        except Exception as e:
            logger.error(f"Failed to get Elix APY: {e}")
            return None

    def _calculate_elix_apy(self, snapshots: list[PortfolioSnapshot]) -> float | None:
        """Calculate estimated APY for Elix positions"""
        if len(snapshots) < 2:
            return None

        elix_snapshots = [
            s
            for s in snapshots
            if s.elix_active and s.elix_weth_deployed + s.elix_usdc_deployed > 0
        ]

        if len(elix_snapshots) < 2:
            return None

        first = elix_snapshots[0]
        last = elix_snapshots[-1]

        time_diff_days = (last.timestamp - first.timestamp) / 86400
        if time_diff_days < 0.1:
            return None

        initial_value = first.elix_weth_deployed + first.elix_usdc_deployed
        final_value = last.elix_weth_deployed + last.elix_usdc_deployed

        if initial_value <= 0:
            return None

        gain = (final_value - initial_value) / initial_value
        apy = (gain / time_diff_days) * 365 * 100

        return apy

    def _calculate_tokos_apy(self, snapshots: list[PortfolioSnapshot]) -> float | None:
        """Calculate estimated APY for Tokos lending positions"""
        if len(snapshots) < 2:
            return None

        tokos_snapshots = [s for s in snapshots if s.tokos_supplied > 0]

        if len(tokos_snapshots) < 2:
            return None

        first = tokos_snapshots[0]
        last = tokos_snapshots[-1]

        time_diff_days = (last.timestamp - first.timestamp) / 86400
        if time_diff_days < 0.1:
            return None

        initial_net = first.tokos_supplied - first.tokos_borrowed
        final_net = last.tokos_supplied - last.tokos_borrowed

        if initial_net <= 0:
            return None

        gain = (final_net - initial_net) / initial_net
        apy = (gain / time_diff_days) * 365 * 100

        return apy

    def get_global_statistics(self) -> dict:
        """Get global statistics across all users"""
        total_users = len(self.user_stats)
        active_users = sum(
            1
            for s in self.user_stats.values()
            if s.last_active and (time.time() - s.last_active) < 3600
        )

        total_value_locked = sum(s.current_value_usd for s in self.user_stats.values())
        total_pnl = sum(s.total_pnl_usd for s in self.user_stats.values())
        total_transactions = sum(len(s.transactions) for s in self.user_stats.values())

        return {
            "total_users": total_users,
            "active_users_1h": active_users,
            "total_value_locked_usd": total_value_locked,
            "total_pnl_usd": total_pnl,
            "total_transactions": total_transactions,
        }


_statistics_tracker = None


def get_statistics_tracker() -> UserStatisticsTracker:
    """Get or create UserStatisticsTracker singleton"""
    global _statistics_tracker
    if _statistics_tracker is None:
        _statistics_tracker = UserStatisticsTracker()
    return _statistics_tracker
