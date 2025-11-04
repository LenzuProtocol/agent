import logging
import os


import sys
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

sys.path.append(os.path.join(os.path.dirname(__file__), "src"))

from src.agent.multi_user_manager import get_multi_user_manager
from src.agent.user_statistics import get_statistics_tracker
from src.services.price_oracle import get_price_oracle
from utils.logger import setup_logging


setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize agents at startup."""
    logger.info("Agent Service startup")

    multi_user_manager = get_multi_user_manager()
    price_oracle = get_price_oracle()

    await price_oracle.start()

    logger.info("Agent Service ready")

    yield

    logger.info("Shutting down Agent Service")
    await price_oracle.stop()
    await multi_user_manager.stop_all_agents()
    logger.info("All agents stopped")


app = FastAPI(
    title="Lenzu Agent Service",
    description="Internal service for autonomous liquidity management operations",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """
    Root endpoint
    """
    manager = get_multi_user_manager()
    all_status = await manager.get_all_users_status()

    return {
        "service": "Lenzu Agent Service",
        "version": "1.0.0",
        "status": "operational",
        "total_users": all_status.get("total_users", 0),
        "active_agents": all_status.get("active_agents", 0),
    }


@app.get("/health")
async def health_check():
    """
    Health check endpoint
    """
    manager = get_multi_user_manager()
    all_status = await manager.get_all_users_status()

    return {
        "status": "healthy",
        "active_agents": all_status.get("active_agents", 0),
    }


class RegisterUserRequest(BaseModel):
    user_address: str
    enabled: bool = True


@app.post("/users/register")
async def register_user(request: RegisterUserRequest):
    """
    Register a new user for autonomous agent management

    Args:
        user_address: User's wallet address
        enabled: Whether to enable autonomous management (default: True)
    """
    manager = get_multi_user_manager()
    return await manager.register_user(request.user_address, request.enabled)


class UpdateConfigRequest(BaseModel):
    enabled: bool


@app.post("/users/{user_address}/config")
async def update_user_config(user_address: str, request: UpdateConfigRequest):
    """
    Update user's autonomous agent configuration

    Args:
        user_address: User's wallet address
        enabled: Enable/disable autonomous management
    """
    manager = get_multi_user_manager()
    return await manager.update_user_config(user_address, request.enabled)


@app.post("/users/{user_address}/agent/start")
async def start_user_agent(user_address: str):
    """
    Start autonomous agent for a specific user
    """
    manager = get_multi_user_manager()
    return await manager.start_user_agent(user_address)


@app.post("/users/{user_address}/agent/stop")
async def stop_user_agent(user_address: str):
    """
    Stop autonomous agent for a specific user
    """
    manager = get_multi_user_manager()
    return await manager.stop_user_agent(user_address)


@app.get("/users/{user_address}/status")
async def get_user_status(user_address: str):
    """
    Get status and latest data for a specific user
    """
    manager = get_multi_user_manager()
    return await manager.get_user_status(user_address)


@app.post("/users/{user_address}/execute-once")
async def execute_once_for_user(user_address: str):
    """
    Execute one Sense-Think-Act cycle for a specific user
    """
    manager = get_multi_user_manager()
    return await manager.execute_once_for_user(user_address)


@app.get("/users/status")
async def get_all_users_status():
    """
    Get status for all registered users
    """
    manager = get_multi_user_manager()
    return await manager.get_all_users_status()


@app.get("/users/{user_address}/statistics")
async def get_user_statistics(user_address: str):
    """
    Get complete statistics for a user
    """
    tracker = get_statistics_tracker()
    stats = tracker.get_user_statistics(user_address)

    if stats is None:
        return {
            "status": "error",
            "message": "User not found in statistics",
        }

    return stats


@app.get("/users/{user_address}/performance")
async def get_user_performance(user_address: str):
    """
    Get performance summary with detailed metrics
    """
    tracker = get_statistics_tracker()
    performance = tracker.get_performance_summary(user_address)

    if performance is None:
        return {
            "status": "error",
            "message": "User not found in statistics",
        }

    return performance


@app.get("/users/{user_address}/portfolio-history")
async def get_portfolio_history(user_address: str, timeframe: str = "24h"):
    """
    Get portfolio history for visualization

    Args:
        user_address: User's wallet address
        timeframe: "1h", "24h", "7d", "30d", "all"
    """
    tracker = get_statistics_tracker()
    history = tracker.get_portfolio_history(user_address, timeframe)

    return {
        "user_address": user_address,
        "timeframe": timeframe,
        "data_points": len(history),
        "history": history,
    }


@app.get("/users/{user_address}/transactions")
async def get_user_transactions(user_address: str, limit: int = 50):
    """
    Get transaction history for a user

    Args:
        user_address: User's wallet address
        limit: Maximum number of transactions to return (default: 50)
    """
    tracker = get_statistics_tracker()
    transactions = tracker.get_transaction_history(user_address, limit)

    return {
        "user_address": user_address,
        "transaction_count": len(transactions),
        "transactions": transactions,
    }


@app.get("/statistics/global")
async def get_global_statistics():
    """
    Get global platform statistics across all users
    """
    tracker = get_statistics_tracker()
    return tracker.get_global_statistics()


class SetInitialDepositRequest(BaseModel):
    amount_usd: float


@app.post("/users/{user_address}/set-initial-deposit")
async def set_initial_deposit(user_address: str, request: SetInitialDepositRequest):
    """
    Set initial deposit for PnL calculation

    Args:
        user_address: User's wallet address
        amount_usd: Initial deposit amount in USD
    """
    tracker = get_statistics_tracker()
    tracker.set_initial_deposit(user_address, request.amount_usd)

    return {
        "status": "success",
        "message": f"Initial deposit set to ${request.amount_usd:.2f}",
        "user_address": user_address,
        "initial_deposit_usd": request.amount_usd,
    }


@app.get("/prices/{symbol}")
async def get_token_price(symbol: str):
    """
    Get current price for a specific token

    Args:
        symbol: Token symbol (e.g., 'ETH', 'USDC')
    """
    price_oracle = get_price_oracle()
    price_data = await price_oracle.get_price(symbol.upper())

    if not price_data:
        return {
            "status": "error",
            "message": f"Price not available for {symbol.upper()}",
        }

    return {"status": "success", "symbol": symbol.upper(), "price_data": price_data}


@app.get("/prices")
async def get_all_prices():
    """
    Get current prices for all tracked tokens
    """
    price_oracle = get_price_oracle()
    prices = await price_oracle.get_all_prices()

    return {"status": "success", "timestamp": time.time(), "prices": prices}


@app.get("/prices/{symbol}/history")
async def get_price_history(symbol: str, timeframe: str = "24h"):
    """
    Get price history for a token

    Args:
        symbol: Token symbol
        timeframe: Time period (1h, 24h, 7d, 30d)
    """
    price_oracle = get_price_oracle()
    history = await price_oracle.get_price_history(symbol.upper(), timeframe)

    return {
        "status": "success",
        "symbol": symbol.upper(),
        "timeframe": timeframe,
        "data_points": len(history),
        "history": history,
    }


@app.get("/prices/oracle/status")
async def get_oracle_status():
    """
    Get price oracle service status
    """
    price_oracle = get_price_oracle()
    status = price_oracle.get_status()

    return {"status": "success", "oracle_status": status}


@app.post("/prices/update")
async def force_price_update():
    """
    Force an immediate price update from CoinGecko
    """
    price_oracle = get_price_oracle()
    await price_oracle.update_all_prices()

    return {
        "status": "success",
        "message": "Price update triggered",
        "last_update": price_oracle.last_update,
    }


class PortfolioBalanceRequest(BaseModel):
    balances: dict[str, float]


@app.post("/prices/calculate-portfolio")
async def calculate_portfolio_value(request: PortfolioBalanceRequest):
    """
    Calculate total portfolio value in USD

    Args:
        balances: Dict mapping token symbol to balance amount
    """
    price_oracle = get_price_oracle()
    portfolio_data = await price_oracle.calculate_portfolio_value(request.balances)

    return {"status": "success", "portfolio": portfolio_data}


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting Lenzu Agent Service")
    logger.info("Service will be available at http://localhost:8000")
    logger.info("API docs at http://localhost:8000/docs")

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, log_level="info")
