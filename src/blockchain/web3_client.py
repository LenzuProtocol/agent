"""
Web3 client initialization and connection management
"""

import logging
import time

from eth_account import Account
from web3 import Web3
from web3.exceptions import TransactionNotFound

from config.settings import (
    CHAIN_ID,
    DEFAULT_GAS_LIMIT,
    GAS_BUFFER_MULTIPLIER,
    GAS_PRICE_BUFFER_MULTIPLIER,
    MAX_GAS_LIMIT,
    MAX_RETRY_ATTEMPTS,
    PRIVATE_KEY,
    RETRY_BACKOFF_MULTIPLIER,
    RETRY_DELAY_SECONDS,
    SOMNIA_RPC_URL,
)

logger = logging.getLogger(__name__)


class Web3Client:
    """Manages Web3 connection and account"""

    def __init__(self):
        self.w3 = Web3(Web3.HTTPProvider(SOMNIA_RPC_URL))
        self.account = Account.from_key(PRIVATE_KEY)
        self.address = self.account.address

        # Verify connection
        if not self.w3.is_connected():
            raise ConnectionError(f"Failed to connect to Somnia RPC at {SOMNIA_RPC_URL}")

        logger.info(f"Connected to Somnia network (Chain ID: {CHAIN_ID})")
        logger.info(f"Agent wallet: {self.address}")

    def get_balance(self) -> int:
        """Get native STT balance in wei"""
        return self.w3.eth.get_balance(self.address)

    def get_balance_eth(self) -> float:
        """Get native STT balance in ETH units"""
        return self.w3.from_wei(self.get_balance(), "ether")

    def get_nonce(self) -> int:
        """Get current nonce for the account"""
        return self.w3.eth.get_transaction_count(self.address)

    def get_gas_price(self) -> int:
        """Get current gas price with buffer"""
        base_gas_price = self.w3.eth.gas_price
        return int(base_gas_price * GAS_PRICE_BUFFER_MULTIPLIER)

    def estimate_gas_with_buffer(self, transaction: dict) -> int:
        """Estimate gas with proper error handling and buffer"""
        try:
            # First try with a simple estimation
            gas_estimate = self.w3.eth.estimate_gas(transaction)

            # Apply buffer and ensure within limits
            buffered_gas = int(gas_estimate * GAS_BUFFER_MULTIPLIER)

            # Ensure minimum reasonable buffer - especially important for complex contracts
            min_buffer = max(
                gas_estimate + 100000, int(gas_estimate * 1.5)
            )  # At least 100k extra or 50%
            buffered_gas = max(buffered_gas, min_buffer)

            # Cap at maximum gas limit
            final_gas = min(buffered_gas, MAX_GAS_LIMIT)

            logger.debug(f"Gas estimation: {gas_estimate} -> {buffered_gas} -> {final_gas}")

            # If we hit the max limit, warn about potential issues
            if final_gas == MAX_GAS_LIMIT and buffered_gas > MAX_GAS_LIMIT:
                logger.warning(
                    f"Gas estimation ({buffered_gas}) exceeded max limit ({MAX_GAS_LIMIT}), transaction may fail"
                )

            return final_gas

        except Exception as e:
            logger.warning(f"Gas estimation failed ({e}), using default: {DEFAULT_GAS_LIMIT}")
            return DEFAULT_GAS_LIMIT

    def wait_for_transaction(self, tx_hash: str, timeout: int = 120):
        """Wait for transaction confirmation with better error handling"""
        logger.info(f"Waiting for transaction {tx_hash}...")

        try:
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
            if receipt.status == 1:
                logger.info(f"Transaction successful: {tx_hash}")
            else:
                logger.error(f"Transaction failed: {tx_hash} (status: {receipt.status})")
                # Try to get more detailed error information
                self._log_transaction_failure_details(tx_hash, receipt)
            return receipt

        except TransactionNotFound:
            logger.error(f"Transaction not found: {tx_hash}")
            raise
        except Exception as e:
            logger.error(f"Error waiting for transaction {tx_hash}: {e}")
            raise

    def _log_transaction_failure_details(self, tx_hash: str, receipt):
        """Log additional details about transaction failure"""
        try:
            # Get transaction details
            tx = self.w3.eth.get_transaction(tx_hash)
            logger.error("Failed transaction details:")
            logger.error(f"  - Gas used: {receipt.gasUsed}/{tx.gas}")
            logger.error(f"  - Gas price: {tx.gasPrice}")
            logger.error(f"  - Value: {tx.value}")
            logger.error(f"  - To: {tx.to}")

            # Try to get revert reason if available
            try:
                self.w3.eth.call(tx, receipt.blockNumber)
            except Exception as call_error:
                revert_msg = str(call_error)
                if "execution reverted" in revert_msg.lower():
                    # Extract revert reason if available
                    if "revert" in revert_msg:
                        logger.error(f"  - Contract reverted: {revert_msg}")
                    else:
                        logger.error(f"  - Execution reverted: {revert_msg}")
                else:
                    logger.error(f"  - Call simulation failed: {revert_msg}")

        except Exception as e:
            logger.warning(f"Could not get transaction failure details: {e}")

    def send_transaction_with_retry(
        self, transaction_function, max_attempts: int | None = None
    ) -> str:
        """Send transaction with retry logic and fresh nonces"""
        max_attempts = max_attempts or MAX_RETRY_ATTEMPTS
        delay = RETRY_DELAY_SECONDS

        for attempt in range(max_attempts):
            try:
                # Build fresh transaction with current nonce for each attempt
                tx = transaction_function()

                # Sign the transaction
                signed = self.account.sign_transaction(tx)
                raw_tx = (
                    signed.raw_transaction
                    if hasattr(signed, "raw_transaction")
                    else signed.rawTransaction
                )

                # Send the transaction
                tx_hash = self.w3.eth.send_raw_transaction(raw_tx)
                tx_hash_hex = self.w3.to_hex(tx_hash)

                # Wait for confirmation
                receipt = self.wait_for_transaction(tx_hash_hex)

                if receipt.status == 1:
                    return tx_hash_hex
                else:
                    # Check if it's a gas issue
                    if receipt.gasUsed == tx["gas"]:
                        logger.error(
                            f"Transaction failed due to out of gas. Used: {receipt.gasUsed}, Limit: {tx['gas']}"
                        )
                        raise Exception(
                            f"Transaction failed: Out of gas (used all {receipt.gasUsed} gas)"
                        )
                    else:
                        raise Exception(f"Transaction failed with status {receipt.status}")

            except Exception as e:
                error_msg = str(e)
                logger.warning(
                    f"Transaction attempt {attempt + 1}/{max_attempts} failed: {error_msg}"
                )

                # Don't retry on certain permanent errors
                if "insufficient funds" in error_msg.lower():
                    logger.error("Insufficient funds - not retrying")
                    raise

                if attempt < max_attempts - 1:
                    logger.info(f"Retrying in {delay:.1f} seconds...")
                    time.sleep(delay)
                    delay *= RETRY_BACKOFF_MULTIPLIER
                else:
                    logger.error(f"All {max_attempts} transaction attempts failed")
                    raise


# Global singleton
_web3_client = None


def get_web3_client() -> Web3Client:
    """Get or create Web3Client singleton"""
    global _web3_client
    if _web3_client is None:
        _web3_client = Web3Client()
    return _web3_client
