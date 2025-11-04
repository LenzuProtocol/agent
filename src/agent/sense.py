"""
Sense module - Gather on-chain data for decision making
"""

import logging
from typing import Any

from src.blockchain.contracts import get_contract_manager
from src.blockchain.web3_client import get_web3_client

logger = logging.getLogger(__name__)


class SensorData:
    """Data class holding all sensed information"""

    def __init__(self):
        self.wallet_balance: float = 0.0
        self.weth_balance: int = 0
        self.usdc_balance: int = 0

        self.elix_position: dict[str, Any] = {}
        self.tokos_position: dict[str, Any] = {}
        self.tokos_user_data: dict[str, Any] = {}
        self.health_factor: float = 0.0

        self.timestamp: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Convert sensor data to dictionary for logging/AI"""
        return {
            "wallet_balance_stt": float(self.wallet_balance),
            "weth_balance": int(self.weth_balance),
            "usdc_balance": int(self.usdc_balance),
            "elix_position": self.elix_position,
            "tokos_position": self.tokos_position,
            "tokos_user_data": self.tokos_user_data,
            "health_factor": float(self.health_factor),
        }


def sense_environment(user_address: str | None = None) -> SensorData:
    """
    Gather all on-chain data needed for decision making
    Returns a SensorData object with current state
    """
    logger.info("=== SENSING ENVIRONMENT ===")

    client = get_web3_client()
    contracts = get_contract_manager()

    target_user = user_address or client.address

    data = SensorData()

    try:
        data.wallet_balance = client.get_balance_eth()
        logger.info(f"Wallet STT balance: {data.wallet_balance:.4f}")
    except Exception as e:
        logger.error(f"Failed to get wallet balance: {e}")

    try:
        data.weth_balance, data.usdc_balance = contracts.manager.functions.getUserBalance(
            target_user
        ).call()
        logger.info(f"User WETH balance: {data.weth_balance}")
        logger.info(f"User USDC balance: {data.usdc_balance}")
    except Exception as e:
        logger.error(f"Failed to get user balances: {e}")

    try:
        data.elix_position = contracts.get_elix_position(target_user)
        logger.info(f"Elix position: {data.elix_position}")
    except Exception as e:
        logger.error(f"Failed to get Elix position: {e}")

    try:
        data.tokos_position = contracts.get_tokos_position(target_user)
        logger.info(f"Tokos position: {data.tokos_position}")
    except Exception as e:
        logger.error(f"Failed to get Tokos position: {e}")

    try:
        data.health_factor = contracts.get_tokos_health_factor(target_user)
        data.tokos_user_data = contracts.get_tokos_user_data(target_user)
        logger.info(f"Health factor: {data.health_factor:.4f}")
        logger.info(f"Tokos user data: {data.tokos_user_data}")
    except Exception as e:
        logger.error(f"Failed to get Tokos health data: {e}")

    import time

    data.timestamp = time.time()

    logger.info("=== SENSING COMPLETE ===")
    return data
