"""
Main agent loop - Orchestrates the Sense-Think-Act cycle
"""

import logging
import time

from config.settings import LOOP_INTERVAL
from src.agent.act import get_action_executor
from src.agent.sense import sense_environment
from src.ai.brain import get_ai_brain

logger = logging.getLogger(__name__)


def run_agent_loop(max_iterations: int = -1):
    """
    Run the main agent loop

    Args:
        max_iterations: Maximum number of iterations (-1 for infinite)
    """
    logger.info("========================================")
    logger.info("AUTONOMOUS LIQUIDITY MANAGER AGENT")
    logger.info("========================================")

    brain = get_ai_brain()
    executor = get_action_executor()

    iteration = 0

    try:
        while max_iterations < 0 or iteration < max_iterations:
            iteration += 1
            logger.info(f"\n{'=' * 60}")
            logger.info(f"ITERATION {iteration}")
            logger.info(f"{'=' * 60}\n")

            try:
                sensor_data = sense_environment()

                decision = brain.think(sensor_data)

                executor.execute_decision(decision)

            except Exception as e:
                logger.error(f"Error in iteration {iteration}: {e}", exc_info=True)

            if max_iterations < 0 or iteration < max_iterations:
                logger.info(f"\nSleeping for {LOOP_INTERVAL} seconds...\n")
                time.sleep(LOOP_INTERVAL)

    except KeyboardInterrupt:
        logger.info("\n\nAgent stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
    finally:
        logger.info("Agent shutting down")
