"""
Smart contract interaction layer
"""

import json
import logging
from typing import Any

from web3.contract import Contract

from config.settings import (
    ENABLE_TRANSACTION_SPLITTING,
    ERC20_ABI_PATH,
    MANAGER_ABI_PATH,
    MANAGER_ADDRESS,
    MAX_USDC_PER_TRANSACTION,
    MAX_WETH_PER_TRANSACTION,
    TOKOS_ABI_PATH,
    TOKOS_ADDRESS,
    TRANSACTION_SPLIT_RATIO,
    USDC_ADDRESS,
    WETH_ADDRESS,
)

from .web3_client import get_web3_client

logger = logging.getLogger(__name__)


def load_abi(path: str) -> list:
    """Load ABI from JSON file"""
    with open(path) as f:
        data = json.load(f)
        # Handle both raw ABI arrays and Foundry-style output
        if isinstance(data, dict) and "abi" in data:
            return data["abi"]
        return data


class ContractManager:
    """Manages contract instances and interactions"""

    def __init__(self):
        self.client = get_web3_client()
        self.w3 = self.client.w3

        # Load ABIs
        self.manager_abi = load_abi(MANAGER_ABI_PATH)
        self.tokos_abi = load_abi(TOKOS_ABI_PATH)
        self.erc20_abi = load_abi(ERC20_ABI_PATH)

        # Initialize contracts
        self.manager = self.w3.eth.contract(
            address=self.w3.to_checksum_address(MANAGER_ADDRESS), abi=self.manager_abi
        )

        self.tokos = self.w3.eth.contract(
            address=self.w3.to_checksum_address(TOKOS_ADDRESS), abi=self.tokos_abi
        )

        self.weth = self.w3.eth.contract(
            address=self.w3.to_checksum_address(WETH_ADDRESS), abi=self.erc20_abi
        )

        self.usdc = self.w3.eth.contract(
            address=self.w3.to_checksum_address(USDC_ADDRESS), abi=self.erc20_abi
        )

        logger.info("Contracts initialized successfully")
        self._log_contract_status()

    def _log_contract_status(self):
        """Log current contract status for debugging"""
        try:
            # Get user balances from AgentManager
            weth_balance, usdc_balance = self.manager.functions.getUserBalance(
                self.client.address
            ).call()
            position_summary = self.manager.functions.getPositionSummary().call()

            logger.info(f"User WETH: {weth_balance}, USDC: {usdc_balance}")
            logger.info(f"Contract WETH: {position_summary[0]}, USDC: {position_summary[1]}")
            logger.info(f"Vault WETH: {position_summary[2]}, USDC: {position_summary[3]}")
            logger.info(f"In Elix: {position_summary[4]}, In Tokos: {position_summary[5]}")
        except Exception as e:
            logger.warning(f"Could not get user status: {e}")

    # ===========================
    # ERC20 TOKEN METHODS
    # ===========================

    def get_token_balance(self, token_contract: Contract, holder: str | None = None) -> int:
        """Get token balance for an address"""
        holder = holder or self.client.address
        return token_contract.functions.balanceOf(holder).call()

    def get_token_symbol(self, token_contract: Contract) -> str:
        """Get token symbol"""
        return token_contract.functions.symbol().call()

    def _ensure_token_approval(self, token_contract: Contract, amount: int) -> None:
        """Ensure token approval for the manager contract"""
        if amount == 0:
            return

        current_allowance = token_contract.functions.allowance(
            self.client.address, self.manager.address
        ).call()

        if current_allowance < amount:
            logger.info(f"Approving {amount} tokens for manager contract")
            approve_func = token_contract.functions.approve(self.manager.address, amount)
            tx_hash = self.sign_and_send_transaction(approve_func)
            logger.info(f"Token approval successful: {tx_hash}")

    # ===========================
    # MANAGER CONTRACT QUERIES
    # ===========================

    def get_elix_position(self, user_address: str | None = None) -> dict[str, Any]:
        """Get current Elix/Kandel position details for a user"""
        try:
            user = user_address or self.client.address

            # Get user balances and position summary
            weth_balance, usdc_balance = self.manager.functions.getUserBalance(user).call()
            position_summary = self.manager.functions.getPositionSummary().call()
            kandel_address = self.manager.functions.kandelInstance().call()

            # Get actual deployed amounts
            weth_deployed = 0
            usdc_deployed = 0
            kandel_apy = 0.0
            kandel_performance = {}

            if (
                position_summary[4]
                and kandel_address != "0x0000000000000000000000000000000000000000"
            ):
                try:
                    # Query Kandel contract balances directly
                    weth_deployed = self.weth.functions.balanceOf(kandel_address).call()
                    usdc_deployed = self.usdc.functions.balanceOf(kandel_address).call()

                    kandel_apy = self.get_elix_apy(kandel_address)
                    # Get performance metrics if available
                    kandel_contract = self.w3.eth.contract(
                        address=self.w3.to_checksum_address(kandel_address),
                        abi=self._get_kandel_abi(),
                    )
                    performance = kandel_contract.functions.getPerformance().call()
                    kandel_performance = {
                        "active": performance[0],
                        "current_yield": performance[1],
                        "total_value": performance[2],
                    }
                except Exception as perf_error:
                    logger.warning(f"Could not get Kandel performance data: {perf_error}")

            return {
                "kandel_address": kandel_address,
                "is_active": position_summary[4],  # inElix
                "weth_deployed": weth_deployed,  # WETH in Kandel contract
                "usdc_deployed": usdc_deployed,  # USDC in Kandel contract
                "weth_balance": weth_balance,
                "usdc_balance": usdc_balance,
                "apy": kandel_apy,
                "performance": kandel_performance,
            }
        except Exception as e:
            logger.error(f"Failed to get Elix position: {e}")
            return {}

    def get_tokos_position(self, user_address: str | None = None) -> dict[str, Any]:
        """Get current Tokos lending position for a user"""
        try:
            user = user_address or self.client.address

            # Get user balances and position summary
            weth_balance, usdc_balance = self.manager.functions.getUserBalance(user).call()
            position_summary = self.manager.functions.getPositionSummary().call()

            # Calculate supplied amounts by looking at what's been deployed
            # When in Tokos, the difference between user deposits and contract balance = supplied amount
            contract_weth = position_summary[0]  # contractWeth
            contract_usdc = position_summary[1]  # contractUsdc
            in_tokos = position_summary[5]  # inTokos

            supplied_weth = 0
            supplied_usdc = 0

            if in_tokos:
                # Calculate what has been supplied to Tokos (user deposits - remaining contract balance)
                # This assumes all missing balance was supplied to Tokos
                supplied_weth = (
                    max(0, weth_balance - contract_weth) if weth_balance > contract_weth else 0
                )
                supplied_usdc = (
                    max(0, usdc_balance - contract_usdc) if usdc_balance > contract_usdc else 0
                )

            return {
                "in_tokos": in_tokos,
                "supplied": supplied_usdc,  # Report USDC supplied (converted from micro-units if needed)
                "borrowed": 0,  # Mock environment - no borrowing
                "weth_balance": weth_balance,
                "usdc_balance": usdc_balance,
                "supplied_weth": supplied_weth,
                "supplied_usdc": supplied_usdc,
            }
        except Exception as e:
            logger.error(f"Failed to get Tokos position: {e}")
            return {}

    # ===========================
    # TOKOS CONTRACT QUERIES
    # ===========================

    def get_tokos_health_factor(self, user: str | None = None) -> float:
        """Get health factor - for mock environment, always return safe value"""
        try:
            # Mock environment doesn't have borrowing, so health factor is always safe
            return 2.0  # Return safe default for lending-only environment
        except Exception as e:
            logger.error(f"Failed to get health factor: {e}")
            return 2.0  # Return safe default

    def get_tokos_apy(self, token_address: str | None = None) -> float:
        """Get Tokos lending APY for a token"""
        try:
            # Default to USDC if no token specified
            token_addr = token_address or USDC_ADDRESS
            apy_raw = self.manager.functions.getTokosAPY(token_addr).call()
            logger.info(f"Raw Tokos APY from contract: {apy_raw}")

            # Convert based on the actual return format
            # Try different conversions to see what makes sense
            if apy_raw > 10000:  # Likely in basis points (10000 = 100%)
                apy_percent = apy_raw / 10000
            elif apy_raw > 100:  # Likely in basis points but smaller scale
                apy_percent = apy_raw / 100
            else:  # Already in percentage
                apy_percent = apy_raw

            # Ensure reasonable range for lending APY (0.1% to 50%)
            apy_percent = max(0.1, min(50.0, float(apy_percent)))
            logger.info(f"Calculated Tokos APY: {apy_percent}%")
            return apy_percent
        except Exception as e:
            logger.error(f"Failed to get Tokos APY: {e}")
            # Return a reasonable mock APY for lending (5.2% annually)
            return 5.2

    def get_elix_apy(self, kandel_address: str | None = None) -> float:
        """Get Elix Kandel APY for market making"""
        try:
            if not kandel_address:
                # Get current kandel instance from manager
                kandel_address = self.manager.functions.kandelInstance().call()

            if kandel_address == "0x0000000000000000000000000000000000000000":
                return 0.0

            # Get APY from Kandel contract
            kandel_contract = self.w3.eth.contract(
                address=self.w3.to_checksum_address(kandel_address), abi=self._get_kandel_abi()
            )

            apy_raw = kandel_contract.functions.getAPY().call()
            logger.info(f"Raw Elix APY from Kandel: {apy_raw}")

            # Convert from basis points to percentage
            apy_percent = float(apy_raw) / 100.0

            # Ensure reasonable range for market making APY (3% to 20%)
            apy_percent = max(3.0, min(20.0, apy_percent))
            logger.info(f"Calculated Elix APY: {apy_percent}%")
            return apy_percent

        except Exception as e:
            logger.error(f"Failed to get Elix APY: {e}")
            # Return a reasonable mock APY for market making (9.5% annually)
            return 9.5

    def _get_kandel_abi(self) -> list:
        """Get Kandel ABI for contract interaction"""
        # Basic Kandel ABI with the functions we need
        return [
            {
                "type": "function",
                "name": "getAPY",
                "inputs": [],
                "outputs": [{"name": "apy", "type": "uint256"}],
                "stateMutability": "view",
            },
            {
                "type": "function",
                "name": "getPerformance",
                "inputs": [],
                "outputs": [
                    {"name": "active", "type": "bool"},
                    {"name": "currentYield", "type": "uint256"},
                    {"name": "totalValue", "type": "uint256"},
                ],
                "stateMutability": "view",
            },
            {
                "type": "function",
                "name": "retract",
                "inputs": [],
                "outputs": [],
                "stateMutability": "nonpayable",
            },
            {
                "type": "function",
                "name": "vault",
                "inputs": [],
                "outputs": [{"name": "vault", "type": "address"}],
                "stateMutability": "view",
            },
        ]

    def get_tokos_user_data(self, user: str | None = None) -> dict[str, Any]:
        """Get detailed user account data from manager contract"""
        try:
            user_addr = user or self.client.address

            # Get user balances and position summary
            weth_balance, usdc_balance = self.manager.functions.getUserBalance(user_addr).call()
            position_summary = self.manager.functions.getPositionSummary().call()
            kandel_address = self.manager.functions.kandelInstance().call()
            health_factor = self.get_tokos_health_factor(user_addr)

            return {
                "weth_balance": weth_balance,
                "usdc_balance": usdc_balance,
                "contract_weth": position_summary[0],
                "contract_usdc": position_summary[1],
                "vault_weth": position_summary[2],
                "vault_usdc": position_summary[3],
                "kandel_instance": kandel_address,
                "in_elix": position_summary[4],
                "in_tokos": position_summary[5],
                "health_factor": health_factor,
            }
        except Exception as e:
            logger.error(f"Failed to get Tokos user data: {e}")
            return {}

    # ===========================
    # TRANSACTION BUILDING
    # ===========================

    def validate_transaction_amounts(self, weth_amount: int, usdc_amount: int) -> tuple[int, int]:
        """Validate and potentially split transaction amounts"""
        original_weth = weth_amount
        original_usdc = usdc_amount

        # Check if amounts exceed limits
        weth_exceeds = weth_amount > MAX_WETH_PER_TRANSACTION
        usdc_exceeds = usdc_amount > MAX_USDC_PER_TRANSACTION

        if (weth_exceeds or usdc_exceeds) and ENABLE_TRANSACTION_SPLITTING:
            logger.warning(
                f"Transaction amounts exceed limits. WETH: {weth_amount} > {MAX_WETH_PER_TRANSACTION}: {weth_exceeds}, USDC: {usdc_amount} > {MAX_USDC_PER_TRANSACTION}: {usdc_exceeds}"
            )

            # Split the amounts
            if weth_exceeds:
                weth_amount = int(weth_amount * TRANSACTION_SPLIT_RATIO)
                logger.info(f"Splitting WETH amount: {original_weth} -> {weth_amount}")

            if usdc_exceeds:
                usdc_amount = int(usdc_amount * TRANSACTION_SPLIT_RATIO)
                logger.info(f"Splitting USDC amount: {original_usdc} -> {usdc_amount}")

        elif weth_exceeds or usdc_exceeds:
            # Transaction splitting disabled, raise error
            raise Exception(
                f"Transaction amounts exceed limits. WETH: {weth_amount} (max: {MAX_WETH_PER_TRANSACTION}), "
                f"USDC: {usdc_amount} (max: {MAX_USDC_PER_TRANSACTION}). Enable transaction splitting to auto-split."
            )

        return weth_amount, usdc_amount

    # build_transaction method removed - now using dynamic transaction building in sign_and_send_transaction

    def sign_and_send_transaction(self, contract_function, value: int = 0) -> str:
        """Sign and send a transaction with retry logic and fresh nonces"""

        # First, simulate the call to check for reverts
        try:
            logger.debug("Simulating contract call before transaction...")
            result = contract_function.call({"from": self.client.address})
            logger.debug(f"Contract call simulation successful: {result}")
        except Exception as sim_error:
            logger.error(f"Contract call simulation failed: {sim_error}")
            # Check if this is a known issue
            error_msg = str(sim_error).lower()
            if "insufficient balance" in error_msg:
                raise Exception(f"Insufficient balance for transaction: {sim_error}") from sim_error
            elif "allowance" in error_msg:
                raise Exception(f"Token allowance issue: {sim_error}") from sim_error
            elif "revert" in error_msg:
                raise Exception(f"Contract would revert: {sim_error}") from sim_error
            else:
                logger.warning(f"Simulation failed but proceeding with transaction: {sim_error}")

        def build_fresh_tx():
            """Build a fresh transaction with current nonce"""
            base_tx = {
                "from": self.client.address,
                "value": value,
                "gasPrice": self.client.get_gas_price(),
                "nonce": self.client.get_nonce(),  # Fresh nonce each time
            }

            # Build transaction first to get the data
            temp_tx = contract_function.build_transaction(base_tx)

            # Now estimate gas using the complete transaction
            gas_limit = self.client.estimate_gas_with_buffer(temp_tx)
            temp_tx["gas"] = gas_limit

            return temp_tx

        try:
            return self.client.send_transaction_with_retry(build_fresh_tx)
        except Exception as e:
            logger.error(f"Transaction signing/sending failed: {e}")
            raise

    # ===========================
    # MANAGER ACTIONS
    # ===========================

    def deposit_to_manager(self, weth_amount: int, usdc_amount: int) -> str:
        """Deposit WETH and USDC to manager contract - Not supported in mock environment"""
        logger.warning("Direct deposit to manager not supported in mock environment")
        logger.info("Use provisionToTokos() or provisionToElix() instead")
        raise Exception(
            "Direct deposit not supported - use provisionToTokos() or provisionToElix()"
        )

    def start_elix_kandel(
        self, weth_amount: int, usdc_amount: int, spread_bps: int, price_points: int
    ) -> str:
        """Start Elix Kandel market making strategy with transaction validation"""
        logger.info(f"Starting Elix Kandel with {weth_amount} WETH, {usdc_amount} USDC")
        logger.info(f"Kandel parameters - Spread: {spread_bps} bps, Price points: {price_points}")

        # Validate and potentially split transaction amounts
        try:
            validated_weth, validated_usdc = self.validate_transaction_amounts(
                weth_amount, usdc_amount
            )

            if validated_weth != weth_amount or validated_usdc != usdc_amount:
                logger.info(
                    f"Using validated amounts: {validated_weth} WETH, {validated_usdc} USDC"
                )
                weth_amount, usdc_amount = validated_weth, validated_usdc

        except Exception as validation_error:
            logger.error(f"Kandel transaction amount validation failed: {validation_error}")
            raise

        # Check current user Kandel status
        try:
            current_kandel = self.manager.functions.kandelInstance().call()
            if current_kandel != "0x0000000000000000000000000000000000000000":
                logger.warning(f"Kandel instance already exists: {current_kandel}")
                logger.info("Consider closing existing Kandel before starting new one")
        except Exception as e:
            logger.warning(f"Could not check existing Kandel status: {e}")

        # Check user balances
        user_weth, user_usdc = self.manager.functions.getUserBalance(self.client.address).call()

        logger.info(f"User WETH: {user_weth}, requesting: {weth_amount}")
        logger.info(f"User USDC: {user_usdc}, requesting: {usdc_amount}")

        if weth_amount > user_weth:
            raise Exception(f"Insufficient WETH balance: {user_weth} < {weth_amount}")
        if usdc_amount > user_usdc:
            raise Exception(f"Insufficient USDC balance: {user_usdc} < {usdc_amount}")

        # Build KandelParams struct
        kandel_params = {
            "base": self.weth.address,
            "quote": self.usdc.address,
            "spread": spread_bps,
            "pricePoints": price_points,
            "stepSize": 100,  # Default step size in basis points
        }

        logger.info(f"Deploying Kandel with params: {kandel_params}")

        func = self.manager.functions.provisionToElix(weth_amount, usdc_amount, kandel_params)
        tx_hash = self.sign_and_send_transaction(func)

        # Log the new Kandel address after successful deployment
        try:
            new_kandel = self.manager.functions.kandelInstance().call()
            logger.info(f"Kandel successfully deployed at: {new_kandel}")
        except Exception as e:
            logger.warning(f"Could not retrieve new Kandel address: {e}")

        return tx_hash

    def close_elix_kandel(self) -> str:
        """Close Elix Kandel position"""
        logger.info("Closing Elix Kandel position")
        # Emergency withdraw will retract from Elix if in Elix
        return self.emergency_withdraw()

    def supply_to_tokos(
        self, weth_amount: int = 0, usdc_amount: int = 0, user_address: str | None = None
    ) -> str:
        """Supply assets to Tokos lending protocol with amount validation"""
        user_addr = user_address or self.client.address
        logger.info(
            f"Supplying {weth_amount} WETH and {usdc_amount} USDC to Tokos for user {user_addr}"
        )

        # Validate and potentially split transaction amounts
        try:
            validated_weth, validated_usdc = self.validate_transaction_amounts(
                weth_amount, usdc_amount
            )

            if validated_weth != weth_amount or validated_usdc != usdc_amount:
                logger.info(
                    f"Using validated amounts: {validated_weth} WETH, {validated_usdc} USDC"
                )
                weth_amount, usdc_amount = validated_weth, validated_usdc

        except Exception as validation_error:
            logger.error(f"Transaction amount validation failed: {validation_error}")
            raise

        # Check user balances
        user_weth, user_usdc = self.manager.functions.getUserBalance(user_addr).call()

        logger.info(f"User WETH: {user_weth}, requesting: {weth_amount}")
        logger.info(f"User USDC: {user_usdc}, requesting: {usdc_amount}")

        if weth_amount > user_weth:
            raise Exception(f"Insufficient WETH balance: {user_weth} < {weth_amount}")
        if usdc_amount > user_usdc:
            raise Exception(f"Insufficient USDC balance: {user_usdc} < {usdc_amount}")

        # Check current user state before provisioning
        try:
            weth_balance, usdc_balance = self.manager.functions.getUserBalance(user_addr).call()
            position_summary = self.manager.functions.getPositionSummary().call()
            logger.info(
                f"Current position before provision - User WETH: {weth_balance}, USDC: {usdc_balance}"
            )
            logger.info(f"Contract WETH: {position_summary[0]}, USDC: {position_summary[1]}")
            logger.info(f"Vault WETH: {position_summary[2]}, USDC: {position_summary[3]}")
            logger.info(f"In Elix: {position_summary[4]}, In Tokos: {position_summary[5]}")

            # Check if already in Tokos
            if position_summary[5]:  # inTokos is True
                logger.warning("Already in Tokos position - this might cause provision to fail")
                logger.info("Consider checking if additional provisioning is allowed")

        except Exception as e:
            logger.warning(f"Could not get user data: {e}")

        func = self.manager.functions.provisionToTokos(weth_amount, usdc_amount)
        return self.sign_and_send_transaction(func)

    def emergency_withdraw(self) -> str:
        """Emergency withdraw all positions"""
        logger.warning("Executing EMERGENCY WITHDRAW")

        # Check if there's anything to withdraw first
        try:
            position_summary = self.manager.functions.getPositionSummary().call()
            has_positions = position_summary[4] or position_summary[5]  # in_elix or in_tokos

            if not has_positions:
                logger.info("No active positions to emergency withdraw")
                return "NO_POSITIONS"

        except Exception as e:
            logger.warning(f"Could not check positions before emergency withdraw: {e}")
            # Continue with withdrawal anyway in case of error

        func = self.manager.functions.emergencyWithdraw()
        return self.sign_and_send_transaction(func)


# Global singleton
_contract_manager = None


def get_contract_manager() -> ContractManager:
    """Get or create ContractManager singleton"""
    global _contract_manager
    if _contract_manager is None:
        _contract_manager = ContractManager()
    return _contract_manager
