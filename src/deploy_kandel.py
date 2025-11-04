#!/usr/bin/env python3
"""
Deploy Kandel market-making instance via provisionToElix transaction.
This will update the kandelInstance address from zero to the deployed contract.
"""

from blockchain.contracts import ContractManager
from config.settings import get_settings
from utils.logger import setup_logger

logger = setup_logger("deploy_kandel")


def main():
    """Deploy Kandel instance using provisionToElix"""

    try:
        settings = get_settings()
        contracts = ContractManager(settings.private_key)

        logger.info("Starting Kandel deployment via provisionToElix...")

        weth_amount = 0
        usdc_amount = 900_000_000
        spread_bps = 100
        price_points = 10

        logger.info("Deployment parameters:")
        logger.info(f"  WETH: {weth_amount} wei")
        logger.info(f"  USDC: {usdc_amount} (900 USDC)")
        logger.info(f"  Spread: {spread_bps} bps (1%)")
        logger.info(f"  Price points: {price_points}")

        current_kandel = contracts.manager.functions.kandelInstance().call()
        logger.info(f"Current kandelInstance: {current_kandel}")

        if current_kandel != "0x0000000000000000000000000000000000000000":
            logger.warning(f"Kandel instance already exists: {current_kandel}")
            response = input("Do you want to proceed anyway? (y/N): ")
            if response.lower() != "y":
                logger.info("Deployment cancelled")
                return

        logger.info("Deploying Kandel...")
        tx_hash = contracts.start_elix_kandel(
            weth_amount=weth_amount,
            usdc_amount=usdc_amount,
            spread_bps=spread_bps,
            price_points=price_points,
        )

        logger.info(f"✅ Kandel deployment transaction sent: {tx_hash}")

        new_kandel = contracts.manager.functions.kandelInstance().call()
        logger.info(f"New kandelInstance address: {new_kandel}")

        if new_kandel != "0x0000000000000000000000000000000000000000":
            logger.info("✅ Kandel successfully deployed!")
        else:
            logger.warning("⚠️  kandelInstance still shows zero address")

    except Exception as e:
        logger.error(f"❌ Kandel deployment failed: {e}")
        raise


if __name__ == "__main__":
    main()
