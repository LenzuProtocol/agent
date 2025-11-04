"""
Tests for User Statistics Tracker
"""

import pytest

from src.agent.user_statistics import UserStatisticsTracker


@pytest.fixture
def tracker():
    """Create UserStatisticsTracker instance"""
    return UserStatisticsTracker()


def test_register_user(tracker, sample_user_address):
    """Test registering a user for statistics tracking"""
    tracker.register_user(sample_user_address)

    assert sample_user_address in tracker.user_stats
    assert tracker.user_stats[sample_user_address].user_address == sample_user_address


def test_add_snapshot(tracker, sample_user_address, mock_sensor_data):
    """Test adding a portfolio snapshot"""
    tracker.add_snapshot(sample_user_address, mock_sensor_data)

    stats = tracker.user_stats[sample_user_address]
    assert len(stats.snapshots) == 1
    assert stats.snapshots[0].stt_balance == 1.5
    assert stats.snapshots[0].health_factor == 2.5


def test_add_snapshot_auto_register(tracker, sample_user_address, mock_sensor_data):
    """Test snapshot auto-registers user if not exists"""
    tracker.add_snapshot(sample_user_address, mock_sensor_data)

    assert sample_user_address in tracker.user_stats


def test_add_snapshot_limits_history(tracker, sample_user_address):
    """Test snapshot history is limited to 1000 entries"""
    # Add 1100 snapshots
    for i in range(1100):
        tracker.add_snapshot(
            sample_user_address,
            {
                "wallet_balance_stt": float(i),
                "total_value_usd": float(i * 100),
            },
        )

    stats = tracker.user_stats[sample_user_address]
    assert len(stats.snapshots) == 1000


def test_add_transaction(tracker, sample_user_address):
    """Test recording a transaction"""
    tracker.add_transaction(
        sample_user_address,
        action="start_elix_kandel",
        params={"weth_amount": 1000, "usdc_amount": 2000},
        tx_hash="0xabc123",
        status="success",
        reasoning="Starting market making",
    )

    stats = tracker.user_stats[sample_user_address]
    assert len(stats.transactions) == 1
    assert stats.transactions[0].action == "start_elix_kandel"
    assert stats.transactions[0].status == "success"
    assert stats.total_actions_executed == 1
    assert stats.successful_actions == 1


def test_add_transaction_failed(tracker, sample_user_address):
    """Test recording a failed transaction"""
    tracker.add_transaction(
        sample_user_address,
        action="borrow_tokos",
        params={"asset": "WETH", "amount": 1000},
        status="failed",
    )

    stats = tracker.user_stats[sample_user_address]
    assert stats.failed_actions == 1


def test_add_transaction_limits_history(tracker, sample_user_address):
    """Test transaction history is limited to 500 entries"""
    # Add 600 transactions
    for _i in range(600):
        tracker.add_transaction(
            sample_user_address, action="test_action", params={}, status="success"
        )

    stats = tracker.user_stats[sample_user_address]
    assert len(stats.transactions) == 500


def test_update_iteration_count(tracker, sample_user_address):
    """Test updating iteration count"""
    tracker.register_user(sample_user_address)

    tracker.update_iteration_count(sample_user_address)
    tracker.update_iteration_count(sample_user_address)

    stats = tracker.user_stats[sample_user_address]
    assert stats.total_iterations == 2


def test_set_initial_deposit(tracker, sample_user_address):
    """Test setting initial deposit for PnL calculation"""
    tracker.register_user(sample_user_address)

    tracker.set_initial_deposit(sample_user_address, 10000.0)

    stats = tracker.user_stats[sample_user_address]
    assert stats.initial_deposit_usd == 10000.0


def test_get_user_statistics(tracker, sample_user_address):
    """Test getting user statistics"""
    tracker.register_user(sample_user_address)
    tracker.set_initial_deposit(sample_user_address, 5000.0)

    stats = tracker.get_user_statistics(sample_user_address)

    assert stats is not None
    assert stats["user_address"] == sample_user_address
    assert stats["initial_deposit_usd"] == 5000.0
    assert "total_iterations" in stats
    assert "success_rate" in stats


def test_get_user_statistics_not_found(tracker, sample_user_address):
    """Test getting statistics for non-existent user"""
    stats = tracker.get_user_statistics(sample_user_address)

    assert stats is None


def test_get_portfolio_history(tracker, sample_user_address):
    """Test getting portfolio history"""
    # Add some snapshots
    for i in range(5):
        tracker.add_snapshot(
            sample_user_address,
            {
                "wallet_balance_stt": float(i),
                "total_value_usd": float(i * 100),
            },
        )

    history = tracker.get_portfolio_history(sample_user_address, timeframe="all")

    assert len(history) == 5


def test_get_portfolio_history_timeframe(tracker, sample_user_address):
    """Test portfolio history with timeframe filter"""
    tracker.add_snapshot(sample_user_address, {"total_value_usd": 100.0})

    history = tracker.get_portfolio_history(sample_user_address, timeframe="1h")

    assert len(history) >= 1


def test_get_transaction_history(tracker, sample_user_address):
    """Test getting transaction history"""
    # Add some transactions
    for i in range(10):
        tracker.add_transaction(
            sample_user_address, action=f"action_{i}", params={}, status="success"
        )

    history = tracker.get_transaction_history(sample_user_address, limit=5)

    assert len(history) == 5


def test_get_performance_summary(tracker, sample_user_address, mock_sensor_data):
    """Test getting performance summary"""
    tracker.set_initial_deposit(sample_user_address, 2000.0)
    mock_sensor_data["total_value_usd"] = 2500.0
    tracker.add_snapshot(sample_user_address, mock_sensor_data)

    summary = tracker.get_performance_summary(sample_user_address)

    assert summary is not None
    assert "current_portfolio" in summary
    assert "daily_change_usd" in summary
    assert "average_health_factor" in summary


def test_get_global_statistics(tracker, sample_user_address, sample_user_address_2):
    """Test getting global platform statistics"""
    # Register users first
    tracker.register_user(sample_user_address)
    tracker.register_user(sample_user_address_2)

    # Set initial deposits BEFORE adding snapshots
    tracker.set_initial_deposit(sample_user_address, 1000.0)
    tracker.set_initial_deposit(sample_user_address_2, 2000.0)

    # Now add snapshots - PnL will be calculated
    tracker.add_snapshot(sample_user_address, {"total_value_usd": 1200.0})
    tracker.add_snapshot(sample_user_address_2, {"total_value_usd": 2300.0})

    global_stats = tracker.get_global_statistics()

    assert global_stats["total_users"] == 2
    assert global_stats["total_value_locked_usd"] == 3500.0
    assert global_stats["total_pnl_usd"] == 500.0  # (1200-1000) + (2300-2000)


def test_pnl_calculation(tracker, sample_user_address):
    """Test PnL calculation updates correctly"""
    # Register user first
    tracker.register_user(sample_user_address)

    # Set initial deposit BEFORE adding snapshots
    tracker.set_initial_deposit(sample_user_address, 1000.0)

    # First snapshot
    tracker.add_snapshot(sample_user_address, {"total_value_usd": 1100.0})
    stats = tracker.user_stats[sample_user_address]
    assert stats.total_pnl_usd == 100.0
    assert stats.total_pnl_percentage == 10.0

    # Second snapshot
    tracker.add_snapshot(sample_user_address, {"total_value_usd": 1250.0})
    stats = tracker.user_stats[sample_user_address]
    assert stats.total_pnl_usd == 250.0
    assert stats.total_pnl_percentage == 25.0
