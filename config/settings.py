"""
Configuration settings for the Autonomous Liquidity Manager Agent
"""

import os

from dotenv import load_dotenv

load_dotenv()


SOMNIA_RPC_URL = os.getenv("SOMNIA_RPC_URL", "https://dream-rpc.somnia.network")
CHAIN_ID = 50312


PRIVATE_KEY = os.getenv("PRIVATE_KEY")
if not PRIVATE_KEY:
    raise ValueError("PRIVATE_KEY environment variable is required")


MANAGER_ADDRESS = os.getenv("MANAGER_ADDRESS")
TOKOS_ADDRESS = os.getenv("TOKOS_ADDRESS")
WETH_ADDRESS = os.getenv("WETH_ADDRESS")
USDC_ADDRESS = os.getenv("USDC_ADDRESS")
MGV_READER_ADDRESS = os.getenv("MGV_READER_ADDRESS", "0xe3dbF8bAB1c5D4B3386Fc05e207Bd8f91552ACc0")


required_addresses = {
    "MANAGER_ADDRESS": MANAGER_ADDRESS,
    "TOKOS_ADDRESS": TOKOS_ADDRESS,
    "WETH_ADDRESS": WETH_ADDRESS,
    "USDC_ADDRESS": USDC_ADDRESS,
}

for name, addr in required_addresses.items():
    if not addr:
        raise ValueError(f"{name} environment variable is required")


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY environment variable is required")

AI_MODEL = os.getenv("AI_MODEL", "gpt-4o")
AI_TEMPERATURE = float(os.getenv("AI_TEMPERATURE", "0.3"))


LOOP_INTERVAL = int(os.getenv("LOOP_INTERVAL", "60"))
HEALTH_FACTOR_PANIC_THRESHOLD = float(os.getenv("HEALTH_FACTOR_PANIC_THRESHOLD", "1.3"))
REBALANCE_THRESHOLD = float(os.getenv("REBALANCE_THRESHOLD", "1.1"))


ELIX_ALLOCATION_PERCENT = float(os.getenv("ELIX_ALLOCATION_PERCENT", "0.8"))
TOKOS_ALLOCATION_PERCENT = float(os.getenv("TOKOS_ALLOCATION_PERCENT", "0.9"))


KANDEL_SPREAD_BPS = int(os.getenv("KANDEL_SPREAD_BPS", "50"))
KANDEL_PRICE_POINTS = int(os.getenv("KANDEL_PRICE_POINTS", "10"))
KANDEL_STEP_SIZE_BPS = int(os.getenv("KANDEL_STEP_SIZE_BPS", "100"))


LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE = os.getenv("LOG_FILE", "agent.log")


GAS_BUFFER_MULTIPLIER = float(os.getenv("GAS_BUFFER_MULTIPLIER", "1.2"))
MAX_GAS_LIMIT = int(os.getenv("MAX_GAS_LIMIT", "50000000"))
DEFAULT_GAS_LIMIT = int(os.getenv("DEFAULT_GAS_LIMIT", "2000000"))
GAS_PRICE_BUFFER_MULTIPLIER = float(os.getenv("GAS_PRICE_BUFFER_MULTIPLIER", "1.1"))


MAX_WETH_PER_TRANSACTION = int(os.getenv("MAX_WETH_PER_TRANSACTION", "10000000000000000000"))
MAX_USDC_PER_TRANSACTION = int(os.getenv("MAX_USDC_PER_TRANSACTION", "10000000000"))


MAX_RETRY_ATTEMPTS = int(os.getenv("MAX_RETRY_ATTEMPTS", "3"))
RETRY_DELAY_SECONDS = float(os.getenv("RETRY_DELAY_SECONDS", "5.0"))
RETRY_BACKOFF_MULTIPLIER = float(os.getenv("RETRY_BACKOFF_MULTIPLIER", "2.0"))


ENABLE_TRANSACTION_SPLITTING = os.getenv("ENABLE_TRANSACTION_SPLITTING", "true").lower() == "true"
TRANSACTION_SPLIT_RATIO = float(os.getenv("TRANSACTION_SPLIT_RATIO", "0.5"))


ABI_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "abi")
MANAGER_ABI_PATH = os.path.join(ABI_DIR, "agent-manager.json")
TOKOS_ABI_PATH = os.path.join(ABI_DIR, "tokos-lending.json")
ERC20_ABI_PATH = os.path.join(ABI_DIR, "erc20.json")
