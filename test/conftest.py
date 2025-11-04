"""
Pytest configuration and shared fixtures
"""

import os
import sys
from unittest.mock import Mock

import pytest

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


@pytest.fixture
def mock_web3():
    """Mock Web3 instance"""
    mock = Mock()
    mock.is_connected.return_value = True
    mock.eth.get_balance.return_value = 1000000000000000000  # 1 ETH
    mock.eth.get_transaction_count.return_value = 1
    mock.eth.gas_price = 1000000000  # 1 Gwei
    mock.to_checksum_address = lambda x: x
    mock.from_wei = lambda x, unit: x / 1e18
    mock.to_hex = lambda x: f"0x{x.hex()}" if isinstance(x, bytes) else x
    return mock


@pytest.fixture
def mock_account():
    """Mock Web3 account"""
    mock = Mock()
    mock.address = "0x742d35Cc6634C0532925a3b844Bc9e7595f0bEb"
    mock.sign_transaction = Mock(return_value=Mock(rawTransaction=b"signed_tx"))
    return mock


@pytest.fixture
def mock_contract():
    """Mock Web3 contract"""
    mock = Mock()

    # Mock functions
    mock.functions.balanceOf.return_value.call.return_value = 1000000000000000000
    mock.functions.symbol.return_value.call.return_value = "WETH"
    mock.functions.kandelInstance.return_value.call.return_value = "0xKandel123"
    mock.functions.isElixActive.return_value.call.return_value = True
    mock.functions.elixBaseDeployed.return_value.call.return_value = 500000000000000000
    mock.functions.elixQuoteDeployed.return_value.call.return_value = 1000000000
    mock.functions.tokosSupplied.return_value.call.return_value = 2000000000000000000
    mock.functions.tokosBorrowed.return_value.call.return_value = 1000000000000000000
    mock.functions.getHealthFactor.return_value.call.return_value = 2500000000000000000  # 2.5
    mock.functions.getUserAccountData.return_value.call.return_value = (
        2000000000000000000,  # totalCollateral
        1000000000000000000,  # totalDebt
        500000000000000000,  # availableBorrow
        2500000000000000000,  # healthFactor
    )

    return mock


@pytest.fixture
def mock_sensor_data():
    """Mock sensor data"""
    return {
        "wallet_balance_stt": 1.5,
        "weth_balance": 500000000000000000,
        "usdc_balance": 1000000000,
        "total_value_usd": 2500.0,
        "elix_position": {
            "kandel_address": "0xKandel123",
            "is_active": True,
            "weth_deployed": 500000000000000000,
            "usdc_deployed": 1000000000,
        },
        "tokos_position": {
            "supplied": 2000000000000000000,
            "borrowed": 1000000000000000000,
        },
        "tokos_user_data": {
            "total_collateral": 2000000000000000000,
            "total_debt": 1000000000000000000,
            "available_borrow": 500000000000000000,
            "health_factor": 2.5,
        },
        "health_factor": 2.5,
    }


@pytest.fixture
def mock_ai_decision():
    """Mock AI decision response"""
    return {"reasoning": "Health factor is healthy at 2.5. Continue monitoring.", "actions": []}


@pytest.fixture
def mock_ai_decision_with_actions():
    """Mock AI decision with actions"""
    return {
        "reasoning": "Opportunity to start Kandel market making",
        "actions": [
            {
                "action": "start_elix_kandel",
                "params": {
                    "weth_amount": 500000000000000000,
                    "usdc_amount": 1000000000,
                    "spread_bps": 50,
                    "price_points": 10,
                },
            }
        ],
    }


@pytest.fixture
def sample_user_address():
    """Sample user wallet address"""
    return "0x742d35Cc6634C0532925a3b844Bc9e7595f0bEb"


@pytest.fixture
def sample_user_address_2():
    """Second sample user wallet address"""
    return "0x1234567890123456789012345678901234567890"
