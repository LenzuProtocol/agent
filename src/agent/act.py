"""
Act module - Execute actions decided by the AI
"""

import logging
from typing import Any

from config.settings import (
    ENABLE_TRANSACTION_SPLITTING,
    KANDEL_PRICE_POINTS,
    KANDEL_SPREAD_BPS,
    MAX_RETRY_ATTEMPTS,
    MAX_USDC_PER_TRANSACTION,
    MAX_WETH_PER_TRANSACTION,
    TRANSACTION_SPLIT_RATIO,
)
from src.ai.brain import Decision
from src.blockchain.contracts import get_contract_manager

logger = logging.getLogger(__name__)


class ActionExecutor:
    """Executes blockchain actions based on AI decisions"""

    def __init__(self, user_address: str | None = None):
        self.contracts = get_contract_manager()
        self.user_address = user_address

    def _should_split_transaction(self, weth_amount: int, usdc_amount: int) -> bool:
        """Check if transaction should be split due to size"""
        return ENABLE_TRANSACTION_SPLITTING and (
            weth_amount > MAX_WETH_PER_TRANSACTION or usdc_amount > MAX_USDC_PER_TRANSACTION
        )

    def _execute_supply_tokos_with_retry(
        self, weth_amount: int, usdc_amount: int, max_attempts: int | None = None
    ) -> bool:
        """Execute supply_tokos with retry logic and transaction splitting"""
        max_attempts = max_attempts or MAX_RETRY_ATTEMPTS
        original_weth = weth_amount
        original_usdc = usdc_amount

        for attempt in range(max_attempts):
            try:
                logger.info(
                    f"Supply attempt {attempt + 1}/{max_attempts}: {weth_amount} WETH, {usdc_amount} USDC"
                )
                result = self.contracts.supply_to_tokos(weth_amount, usdc_amount, self.user_address)

                if result == "EXISTING_POSITION_DETECTED":
                    logger.info(
                        "Existing Tokos position detected - skipping additional provisioning"
                    )
                    return True

                logger.info(f"Supply successful on attempt {attempt + 1}: {result}")
                return True

            except Exception as e:
                logger.warning(f"Supply attempt {attempt + 1} failed: {e}")

                if (
                    attempt == 0
                    and ENABLE_TRANSACTION_SPLITTING
                    and self._should_split_transaction(weth_amount, usdc_amount)
                ):
                    if weth_amount > MAX_WETH_PER_TRANSACTION:
                        weth_amount = int(weth_amount * TRANSACTION_SPLIT_RATIO)
                        logger.info(
                            f"Reducing WETH amount for retry: {original_weth} -> {weth_amount}"
                        )

                    if usdc_amount > MAX_USDC_PER_TRANSACTION:
                        usdc_amount = int(usdc_amount * TRANSACTION_SPLIT_RATIO)
                        logger.info(
                            f"Reducing USDC amount for retry: {original_usdc} -> {usdc_amount}"
                        )

                if attempt < max_attempts - 1:
                    continue
                else:
                    logger.error(f"All {max_attempts} supply attempts failed")
                    return False

        return False

    def _execute_kandel_with_retry(
        self,
        weth_amount: int,
        usdc_amount: int,
        spread_bps: int | None = None,
        price_points: int | None = None,
        max_attempts: int | None = None,
    ) -> bool:
        """Execute start_elix_kandel with retry logic and transaction splitting"""
        max_attempts = max_attempts or MAX_RETRY_ATTEMPTS
        spread_bps = spread_bps or KANDEL_SPREAD_BPS
        price_points = price_points or KANDEL_PRICE_POINTS
        original_weth = weth_amount
        original_usdc = usdc_amount

        for attempt in range(max_attempts):
            try:
                logger.info(
                    f"Kandel attempt {attempt + 1}/{max_attempts}: {weth_amount} WETH, {usdc_amount} USDC"
                )
                logger.info(f"Kandel params: {spread_bps} bps spread, {price_points} price points")

                tx_hash = self.contracts.start_elix_kandel(
                    weth_amount, usdc_amount, spread_bps, price_points
                )
                logger.info(f"Kandel deployment successful on attempt {attempt + 1}: {tx_hash}")
                return True

            except Exception as e:
                logger.warning(f"Kandel attempt {attempt + 1} failed: {e}")

                if (
                    attempt == 0
                    and ENABLE_TRANSACTION_SPLITTING
                    and self._should_split_transaction(weth_amount, usdc_amount)
                ):
                    if weth_amount > MAX_WETH_PER_TRANSACTION:
                        weth_amount = int(weth_amount * TRANSACTION_SPLIT_RATIO)
                        logger.info(
                            f"Reducing WETH amount for Kandel retry: {original_weth} -> {weth_amount}"
                        )

                    if usdc_amount > MAX_USDC_PER_TRANSACTION:
                        usdc_amount = int(usdc_amount * TRANSACTION_SPLIT_RATIO)
                        logger.info(
                            f"Reducing USDC amount for Kandel retry: {original_usdc} -> {usdc_amount}"
                        )

                if attempt < max_attempts - 1:
                    continue
                else:
                    logger.error(f"All {max_attempts} Kandel attempts failed")
                    return False

        return False

    def execute_decision(self, decision: Decision) -> bool:
        """
        Execute all actions in a decision
        Returns True if all actions succeeded
        """
        if not decision.has_actions():
            logger.info("No actions to execute (waiting)")
            return True

        logger.info(f"=== EXECUTING {len(decision.actions)} ACTIONS ===")
        logger.info(f"Reasoning: {decision.reasoning}")

        success = True
        for i, action_dict in enumerate(decision.actions):
            action_name = action_dict.get("action")
            params = action_dict.get("params", {})

            logger.info(
                f"[{i + 1}/{len(decision.actions)}] Executing: {action_name} with params {params}"
            )

            try:
                result = self._execute_single_action(action_name, params)
                if result:
                    logger.info(f"Action {action_name} successful")
                else:
                    logger.error(f"Action {action_name} failed")
                    success = False
            except Exception as e:
                logger.error(f"Action {action_name} raised exception: {e}")
                success = False

        logger.info("=== EXECUTION COMPLETE ===")
        return success

    def _execute_single_action(self, action_name: str, params: dict[str, Any]) -> bool:
        """Execute a single action and return success status"""

        if action_name == "start_elix_kandel":
            weth_amount = params.get("weth_amount", 0)
            usdc_amount = params.get("usdc_amount", 0)
            spread_bps = params.get("spread_bps")
            price_points = params.get("price_points")

            logger.info(f"Starting Elix Kandel: {weth_amount} WETH, {usdc_amount} USDC")

            try:
                position_summary = self.contracts.manager.functions.getPositionSummary().call()
                in_tokos = position_summary[5]

                if in_tokos:
                    logger.info("Funds currently in Tokos - withdrawing before Elix provisioning")
                    withdraw_result = self.contracts.emergency_withdraw()
                    if withdraw_result == "NO_POSITIONS":
                        logger.info("No Tokos position to withdraw")
                    else:
                        logger.info(f"Tokos withdrawal successful: {withdraw_result}")
            except Exception as e:
                logger.warning(f"Failed to check/withdraw from Tokos: {e}")

            return self._execute_kandel_with_retry(
                weth_amount, usdc_amount, spread_bps, price_points
            )

        elif action_name == "close_elix_kandel":
            logger.info("Closing Elix Kandel position")
            try:
                result = self.contracts.close_elix_kandel()
                if result == "NO_POSITIONS":
                    logger.info("No Kandel position to close")
                    return True
                logger.info(f"Kandel position closed successfully: {result}")
                return True
            except Exception as e:
                logger.error(f"Failed to close Kandel position: {e}")
                return False

        elif action_name == "supply_tokos":
            asset = params.get("asset")
            amount = params.get("amount", 0)

            if asset:
                if asset.lower() == "weth":
                    weth_amount = amount
                    usdc_amount = 0
                elif asset.lower() == "usdc":
                    weth_amount = 0
                    usdc_amount = amount
                else:
                    logger.error(f"Unknown asset: {asset}")
                    return False
            else:
                weth_amount = params.get("weth_amount", 0)
                usdc_amount = params.get("usdc_amount", 0)

            return self._execute_supply_tokos_with_retry(weth_amount, usdc_amount)

        elif action_name == "emergency_withdraw":
            result = self.contracts.emergency_withdraw()
            if result == "NO_POSITIONS":
                logger.info("No positions to emergency withdraw")
                return True
            return True

        elif action_name == "wait":
            logger.info("Explicit wait action, doing nothing")
            return True

        else:
            logger.error(f"Unknown action: {action_name}")
            return False


_action_executor = None


def get_action_executor() -> ActionExecutor:
    """Get or create ActionExecutor singleton"""
    global _action_executor
    if _action_executor is None:
        _action_executor = ActionExecutor()
    return _action_executor
