"""
Multi-user agent manager - Manages autonomous agents for multiple users
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass

from config.settings import LOOP_INTERVAL
from src.agent.act import ActionExecutor
from src.agent.sense import sense_environment
from src.agent.user_statistics import get_statistics_tracker
from src.ai.brain import get_ai_brain
from src.persistence import get_database

logger = logging.getLogger(__name__)


@dataclass
class UserAgentState:
    """State for a single user's agent"""

    user_address: str
    enabled: bool = False
    running: bool = False
    task: asyncio.Task | None = None
    iteration_count: int = 0
    last_iteration: float | None = None
    last_sensor_data: dict | None = None
    last_decision: dict | None = None


class MultiUserAgentManager:
    """Manages autonomous agents for multiple users"""

    def __init__(self):
        self.user_agents: dict[str, UserAgentState] = {}
        self.brain = get_ai_brain()
        self._lock = asyncio.Lock()
        self.db = get_database()
        self.stats_tracker = get_statistics_tracker()

        self._restore_from_database()

        logger.info("Multi-user agent manager initialized")

    def _restore_from_database(self):
        """Restore user states and agent states from database"""
        try:
            users = self.db.get_all_users()
            agent_states = {s["user_address"]: s for s in self.db.get_all_agent_states()}

            for user_data in users:
                user_address = user_data["user_address"]

                state = UserAgentState(
                    user_address=user_address,
                    enabled=bool(user_data["enabled"]),
                    running=False,
                    iteration_count=agent_states.get(user_address, {}).get("iteration_count", 0),
                    last_iteration=agent_states.get(user_address, {}).get("last_iteration"),
                )

                agent_state = agent_states.get(user_address, {})
                if agent_state.get("last_sensor_data"):
                    try:
                        state.last_sensor_data = json.loads(agent_state["last_sensor_data"])
                    except (json.JSONDecodeError, TypeError):
                        logger.warning(f"Failed to parse sensor data for {user_address}")

                if agent_state.get("last_decision"):
                    try:
                        state.last_decision = json.loads(agent_state["last_decision"])
                    except (json.JSONDecodeError, TypeError):
                        logger.warning(f"Failed to parse decision data for {user_address}")

                self.user_agents[user_address] = state
                logger.info(
                    f"Restored user from database: {user_address} (enabled: {state.enabled}, iterations: {state.iteration_count})"
                )

            logger.info(f"Restored {len(self.user_agents)} users from database")

        except Exception as e:
            logger.error(f"Failed to restore state from database: {e}", exc_info=True)

    def _save_agent_state(self, user_address: str):
        """Save current agent state to database"""
        try:
            if user_address not in self.user_agents:
                return

            state = self.user_agents[user_address]

            last_sensor_data = (
                json.dumps(state.last_sensor_data) if state.last_sensor_data else None
            )
            last_decision = json.dumps(state.last_decision) if state.last_decision else None

            self.db.save_agent_state(
                user_address=user_address,
                running=state.running,
                iteration_count=state.iteration_count,
                last_iteration=state.last_iteration,
                last_sensor_data=last_sensor_data,
                last_decision=last_decision,
            )

        except Exception as e:
            logger.error(f"Failed to save agent state for {user_address}: {e}")

    async def register_user(self, user_address: str, enabled: bool = True) -> dict:
        """Register a new user for autonomous management"""
        async with self._lock:
            if user_address in self.user_agents:
                return {
                    "status": "already_registered",
                    "message": f"User {user_address} already registered",
                }

            if not self.db.save_user(user_address, enabled):
                return {
                    "status": "error",
                    "message": "Failed to save user to database",
                }

            self.user_agents[user_address] = UserAgentState(
                user_address=user_address,
                enabled=enabled,
            )

            logger.info(f"Registered user: {user_address}")

            return {
                "status": "success",
                "message": f"User {user_address} registered successfully",
                "user_address": user_address,
            }

    async def update_user_config(self, user_address: str, enabled: bool) -> dict:
        """Update user's agent configuration"""
        async with self._lock:
            if user_address not in self.user_agents:
                return {
                    "status": "error",
                    "message": "User not registered",
                }

            if not self.db.update_user_config(user_address, enabled):
                return {
                    "status": "error",
                    "message": "Failed to update database",
                }

            self.user_agents[user_address].enabled = enabled

            if not enabled and self.user_agents[user_address].running:
                await self._stop_user_agent(user_address)

            return {
                "status": "success",
                "message": "User config updated",
                "enabled": enabled,
            }

    async def start_user_agent(self, user_address: str) -> dict:
        """Start autonomous agent for a specific user"""
        async with self._lock:
            if user_address not in self.user_agents:
                return {
                    "status": "error",
                    "message": "User not registered",
                }

            state = self.user_agents[user_address]

            if state.running:
                return {
                    "status": "already_running",
                    "message": f"Agent already running for user {user_address}",
                }

            if not state.enabled:
                return {
                    "status": "disabled",
                    "message": "User has disabled autonomous management",
                }

            try:
                from src.blockchain.contracts import get_contract_manager

                contracts = get_contract_manager()

                weth_balance, usdc_balance = contracts.manager.functions.getUserBalance(
                    user_address
                ).call()

                min_weth = 1000000000000000
                min_usdc = 1000000

                if weth_balance < min_weth and usdc_balance < min_usdc:
                    return {
                        "status": "insufficient_funds",
                        "message": "Please deposit at least 0.001 WETH OR 1 USDC before starting the agent",
                        "weth_balance": weth_balance,
                        "usdc_balance": usdc_balance,
                    }

            except Exception as e:
                logger.warning(f"Could not check balance for {user_address}: {e}")

            state.task = asyncio.create_task(self._run_user_agent_loop(user_address))
            state.running = True

            self._save_agent_state(user_address)

            logger.info(f"Started agent for user: {user_address}")

            return {
                "status": "started",
                "message": f"Agent started for user {user_address}",
            }

    async def stop_user_agent(self, user_address: str) -> dict:
        """Stop autonomous agent for a specific user"""
        async with self._lock:
            return await self._stop_user_agent(user_address)

    async def _stop_user_agent(self, user_address: str) -> dict:
        """Internal method to stop user agent (no lock)"""
        if user_address not in self.user_agents:
            return {
                "status": "error",
                "message": "User not registered",
            }

        state = self.user_agents[user_address]

        if not state.running:
            return {
                "status": "not_running",
                "message": f"Agent not running for user {user_address}",
            }

        state.running = False

        if state.task:
            state.task.cancel()
            state.task = None

        self._save_agent_state(user_address)

        logger.info(f"Stopped agent for user: {user_address}")

        return {
            "status": "stopped",
            "message": f"Agent stopped for user {user_address}",
            "total_iterations": state.iteration_count,
        }

    async def get_user_status(self, user_address: str) -> dict:
        """Get status for a specific user"""
        if user_address not in self.user_agents:
            return {
                "status": "error",
                "message": "User not registered",
            }

        state = self.user_agents[user_address]

        return {
            "user_address": user_address,
            "enabled": state.enabled,
            "running": state.running,
            "iteration_count": state.iteration_count,
            "last_iteration": state.last_iteration,
            "last_sensor_data": state.last_sensor_data,
            "last_decision": state.last_decision,
        }

    async def get_all_users_status(self) -> dict:
        """Get status for all registered users"""
        return {
            "total_users": len(self.user_agents),
            "active_agents": sum(1 for s in self.user_agents.values() if s.running),
            "users": {
                addr: {
                    "enabled": state.enabled,
                    "running": state.running,
                    "iteration_count": state.iteration_count,
                }
                for addr, state in self.user_agents.items()
            },
        }

    async def execute_once_for_user(self, user_address: str) -> dict:
        """Execute one Sense-Think-Act cycle for a specific user"""
        if user_address not in self.user_agents:
            return {
                "status": "error",
                "message": "User not registered",
            }

        try:
            state = self.user_agents[user_address]

            logger.info(f"Manual execution for user: {user_address}")

            executor = ActionExecutor(user_address)

            sensor_data = sense_environment(user_address)

            decision = self.brain.think(sensor_data)

            success = executor.execute_decision(decision)

            try:
                self.stats_tracker.record_iteration(user_address, sensor_data, decision, success)

                self.stats_tracker.record_portfolio_snapshot(user_address, sensor_data)

            except Exception as e:
                logger.error(
                    f"Failed to record statistics for manual execution {user_address}: {e}"
                )

            state.last_sensor_data = sensor_data.to_dict()
            state.last_decision = {
                "reasoning": decision.reasoning,
                "actions": decision.actions,
            }
            state.last_iteration = time.time()

            return {
                "status": "success" if success else "failed",
                "user_address": user_address,
                "sensor_data": sensor_data.to_dict(),
                "decision": {
                    "reasoning": decision.reasoning,
                    "actions": decision.actions,
                },
            }
        except Exception as e:
            logger.error(f"Error in manual execution for user {user_address}: {e}", exc_info=True)
            return {
                "status": "error",
                "message": str(e),
            }

    async def _run_user_agent_loop(self, user_address: str):
        """Background loop for a specific user's agent"""
        state = self.user_agents[user_address]

        logger.info(f"Starting agent loop for user: {user_address}")

        executor = ActionExecutor(user_address)

        while state.running and state.enabled:
            try:
                state.iteration_count += 1
                logger.info(f"[User: {user_address}] Iteration {state.iteration_count}")

                sensor_data = sense_environment(user_address)
                state.last_sensor_data = sensor_data.to_dict()

                decision = self.brain.think(sensor_data)
                state.last_decision = {
                    "reasoning": decision.reasoning,
                    "actions": decision.actions,
                }

                execution_success = executor.execute_decision(decision)

                try:
                    self.stats_tracker.record_iteration(
                        user_address, sensor_data, decision, execution_success
                    )

                    self.stats_tracker.record_portfolio_snapshot(user_address, sensor_data)

                except Exception as e:
                    logger.error(f"Failed to record statistics for {user_address}: {e}")

                state.last_iteration = time.time()

                if state.iteration_count % 10 == 0:
                    self._save_agent_state(user_address)

                if state.running and state.enabled:
                    await asyncio.sleep(LOOP_INTERVAL)

            except asyncio.CancelledError:
                logger.info(f"Agent loop cancelled for user: {user_address}")
                break
            except Exception as e:
                logger.error(f"Error in agent loop for user {user_address}: {e}", exc_info=True)
                await asyncio.sleep(10)

        state.running = False
        logger.info(f"Agent loop stopped for user: {user_address}")

    async def stop_all_agents(self):
        """Stop all running agents (for shutdown)"""
        logger.info("Stopping all agents...")

        for user_address in list(self.user_agents.keys()):
            if self.user_agents[user_address].running:
                await self._stop_user_agent(user_address)

        logger.info("All agents stopped")


_multi_user_manager = None


def get_multi_user_manager() -> MultiUserAgentManager:
    """Get or create MultiUserAgentManager singleton"""
    global _multi_user_manager
    if _multi_user_manager is None:
        _multi_user_manager = MultiUserAgentManager()
    return _multi_user_manager
