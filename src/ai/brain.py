"""
AI Brain module - Use LLM to make decisions based on sensor data
"""

import json
import logging
from typing import Any

from openai import OpenAI

from config.settings import (
    AI_MODEL,
    AI_TEMPERATURE,
    HEALTH_FACTOR_PANIC_THRESHOLD,
    OPENAI_API_KEY,
    TOKOS_ALLOCATION_PERCENT,
)
from src.agent.sense import SensorData

logger = logging.getLogger(__name__)


class Decision:
    """Represents an AI decision with actions to take"""

    def __init__(self, raw_response: str):
        self.raw_response = raw_response
        self.actions: list[dict[str, Any]] = []
        self.reasoning: str = ""

        # Try to parse JSON from response
        try:
            # Extract JSON if wrapped in markdown code block
            text = raw_response.strip()
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()

            data = json.loads(text)
            self.actions = data.get("actions", [])
            self.reasoning = data.get("reasoning", "")
        except Exception as e:
            logger.warning(f"Failed to parse AI response as JSON: {e}")
            # Fallback: no actions
            self.actions = []
            self.reasoning = raw_response

    def has_actions(self) -> bool:
        """Check if there are any actions to execute"""
        return len(self.actions) > 0


class AIBrain:
    """AI decision maker using OpenAI GPT"""

    def __init__(self):
        self.client = OpenAI(api_key=OPENAI_API_KEY)
        self.model = AI_MODEL
        self.temperature = AI_TEMPERATURE

        logger.info(f"AI Brain initialized with model: {self.model}")

    def think(self, sensor_data: SensorData) -> Decision:
        """
        Analyze sensor data and decide what actions to take
        Returns a Decision object with list of actions
        """
        logger.info("=== AI THINKING ===")

        # Build the prompt
        prompt = self._build_prompt(sensor_data)

        # Call OpenAI
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self._get_system_prompt()},
                    {"role": "user", "content": prompt},
                ],
                temperature=self.temperature,
            )

            raw_response = response.choices[0].message.content
            logger.info(f"AI Response:\n{raw_response}")

            decision = Decision(raw_response)
            logger.info(f"Parsed {len(decision.actions)} actions")

            return decision

        except Exception as e:
            logger.error(f"AI thinking failed: {e}")
            # Return empty decision
            return Decision('{"actions": [], "reasoning": "AI call failed"}')

    def _get_system_prompt(self) -> str:
        """Return the system prompt defining the AI's role"""
        return f"""You are an autonomous DeFi liquidity manager agent operating on the Somnia blockchain.

**IMPORTANT CONTEXT:**
- You manage funds that users have deposited to the AgentManager contract
- You can only work with WETH and USDC tokens that users have deposited
- STT is the native blockchain token (like ETH) - users need to convert/deposit WETH and USDC first
- The wallet_balance_stt represents the agent's gas funds, not investable assets

**Your goal:** Maximize yields using deposited WETH and USDC across two protocols:
1. **Elix (Mangrove)**: Decentralized exchange for Kandel market-making strategies
2. **Tokos**: Lending protocol for supplying collateral

**Available Deposited Funds:**
- Check `weth_balance` and `usdc_balance` fields - these are your investable assets
- Ignore `wallet_balance_stt` - this is just gas money

**Available Actions:**
- `supply_tokos`: Supply WETH/USDC to Tokos (params: asset="WETH" or "USDC", amount=number) - STABLE YIELD
- `start_elix_kandel`: Start Kandel market making (params: weth_amount, usdc_amount, spread_bps, price_points) - HIGHER YIELD
- `close_elix_kandel`: Close Kandel position and return to available balance
- `emergency_withdraw`: Emergency withdraw everything (use only in critical health factor situations)
- `wait`: Do nothing this cycle

**Strategy Constraints:**
- Health Factor Panic Threshold: {HEALTH_FACTOR_PANIC_THRESHOLD} (below this, emergency withdraw!)
- Tokos Allocation: Use up to {TOKOS_ALLOCATION_PERCENT * 100}% of available WETH/USDC

**Decision Rules:**
1. If health factor < {HEALTH_FACTOR_PANIC_THRESHOLD}, IMMEDIATELY emergency withdraw
2. Health factor of 1.0 or above is SAFE - only panic below {HEALTH_FACTOR_PANIC_THRESHOLD}
3. If weth_balance=0 and usdc_balance=0, you have NO DEPOSITED FUNDS - use `wait` action
4. If tokos_position.in_tokos=True, you are ALREADY in Tokos - consider switching to Elix for higher yield
5. If elix_position.is_active=True, you are ALREADY in Elix - monitor performance
6. Choose protocol based on APY: Elix typically offers higher yields (15%+) but Tokos is more stable (3-5%)
7. If you have deposited WETH or USDC and not in any position, choose the best protocol for yield
6. Use conservative amounts (start with smaller portions of available funds)
7. Monitor positions and health factor for rebalancing opportunities
8. Always provide reasoning for your decisions

**CRITICAL:** Only supply assets that are actually available in weth_balance and usdc_balance fields.
**STRATEGY:**
- Compare APYs: If Elix APY > Tokos APY by significant margin (>5%), consider switching
- If in Tokos but Elix offers much higher yield, close Tokos and start Elix
- Balance risk vs reward: Elix = higher yield but more complex, Tokos = stable but lower yield

**Response Format:**
You MUST respond with valid JSON in this exact format:
```json
{{
  "reasoning": "Brief explanation of your decision",
  "actions": [
    {{
      "action": "action_name",
      "params": {{
        "param1": value1,
        "param2": value2
      }}
    }}
  ]
}}
```

If you decide to wait (do nothing), return:
```json
{{
  "reasoning": "Why you're waiting",
  "actions": []
}}
```
"""

    def _build_prompt(self, sensor_data: SensorData) -> str:
        """Build the user prompt with current state"""
        data_dict = sensor_data.to_dict()

        prompt = f"""Analyze the current state and decide what actions to take:

**Current State:**
{json.dumps(data_dict, indent=2)}

**What should I do?**
Provide your decision in JSON format as specified.
"""
        return prompt


# Global singleton
_ai_brain = None


def get_ai_brain() -> AIBrain:
    """Get or create AIBrain singleton"""
    global _ai_brain
    if _ai_brain is None:
        _ai_brain = AIBrain()
    return _ai_brain
