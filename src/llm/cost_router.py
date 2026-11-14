"""Cost-aware LLM router.

Routes each agent call to the cheapest model that can handle the task.

Routing strategy
----------------
*Complexity* is estimated from the task type, token count, and retry depth:

| Tier | Models | Use when |
|------|--------|----------|
| CHEAP | gpt-4o-mini, claude-haiku | Simple tasks, small context, early retries |
| MID   | gpt-4o, claude-sonnet     | Medium complexity, standard context |
| STRONG| o3-mini, claude-opus      | Hard tasks, large context, many retries |

The thresholds and model names are fully configurable via environment variables.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Tier definition
# ---------------------------------------------------------------------------

class ModelTier(str, Enum):
    CHEAP = "cheap"
    MID = "mid"
    STRONG = "strong"


@dataclass(frozen=True)
class TierConfig:
    """Models available at each tier (primary + fallback)."""

    cheap_primary: str
    cheap_fallback: str
    mid_primary: str
    mid_fallback: str
    strong_primary: str
    strong_fallback: str

    @classmethod
    def from_env(cls) -> "TierConfig":
        return cls(
            cheap_primary=os.getenv("AGENT_CHEAP_MODEL", "gpt-4o-mini"),
            cheap_fallback=os.getenv("AGENT_CHEAP_FALLBACK", "claude-3-haiku-20240307"),
            mid_primary=os.getenv("AGENT_MID_MODEL", "gpt-4o"),
            mid_fallback=os.getenv("AGENT_MID_FALLBACK", "claude-3-5-sonnet-20241022"),
            strong_primary=os.getenv("AGENT_STRONG_MODEL", "o3-mini"),
            strong_fallback=os.getenv("AGENT_STRONG_FALLBACK", "claude-opus-4-5"),
        )

    def model_for(self, tier: ModelTier, use_fallback: bool = False) -> str:
        if tier == ModelTier.CHEAP:
            return self.cheap_fallback if use_fallback else self.cheap_primary
        if tier == ModelTier.MID:
            return self.mid_fallback if use_fallback else self.mid_primary
        return self.strong_fallback if use_fallback else self.strong_primary


# ---------------------------------------------------------------------------
# Complexity estimation
# ---------------------------------------------------------------------------

# Token thresholds
_CHEAP_MAX_TOKENS = int(os.getenv("AGENT_CHEAP_TOKEN_LIMIT", "4000"))
_STRONG_MIN_TOKENS = int(os.getenv("AGENT_STRONG_TOKEN_LIMIT", "16000"))
_STRONG_MIN_RETRIES = int(os.getenv("AGENT_STRONG_RETRY_THRESHOLD", "2"))

# Task type → minimum tier
_TASK_TYPE_TIERS: dict[str, ModelTier] = {
    "bug_fix": ModelTier.CHEAP,
    "feature": ModelTier.MID,
    "refactor": ModelTier.MID,
    "performance": ModelTier.MID,
    "security": ModelTier.STRONG,
    "architecture": ModelTier.STRONG,
    "unknown": ModelTier.MID,
}


def estimate_tier(
    task_type: str = "unknown",
    prompt_tokens: int = 0,
    retry_count: int = 0,
    agent_name: str = "coder",
) -> ModelTier:
    """Return the appropriate tier for this call.

    Rules (applied in order, highest tier wins):
    1. Task type sets a minimum tier.
    2. Large context (> STRONG threshold) → STRONG.
    3. Many retries (>= STRONG threshold) → STRONG (agent is struggling).
    4. Small context (< CHEAP threshold) + cheap task → CHEAP.
    """
    # Agent-specific overrides
    if agent_name in {"reviewer", "security"}:
        # Always use a capable model for review/security
        return ModelTier.STRONG if prompt_tokens > _CHEAP_MAX_TOKENS else ModelTier.MID

    type_tier = _TASK_TYPE_TIERS.get(task_type.lower(), ModelTier.MID)

    if prompt_tokens >= _STRONG_MIN_TOKENS:
        return ModelTier.STRONG
    if retry_count >= _STRONG_MIN_RETRIES:
        return ModelTier.STRONG
    if type_tier == ModelTier.CHEAP and prompt_tokens <= _CHEAP_MAX_TOKENS:
        return ModelTier.CHEAP
    if type_tier == ModelTier.STRONG:
        return ModelTier.STRONG
    return ModelTier.MID


# ---------------------------------------------------------------------------
# Cost router
# ---------------------------------------------------------------------------

class CostRouter:
    """Select the right model for each LLM call."""

    def __init__(self, config: TierConfig | None = None) -> None:
        self.config = config or TierConfig.from_env()
        self._call_count: dict[ModelTier, int] = {t: 0 for t in ModelTier}
        self._total_cost: float = 0.0

    def select_model(
        self,
        task_type: str = "unknown",
        prompt_tokens: int = 0,
        retry_count: int = 0,
        agent_name: str = "coder",
        force_tier: ModelTier | None = None,
    ) -> str:
        """Return the model string to pass to LiteLLM."""
        tier = force_tier or estimate_tier(task_type, prompt_tokens, retry_count, agent_name)
        model = self.config.model_for(tier)
        self._call_count[tier] += 1
        log.debug(
            "cost_router.selected",
            tier=tier.value,
            model=model,
            agent=agent_name,
            tokens=prompt_tokens,
            retries=retry_count,
        )
        return model

    def record_cost(self, cost_usd: float, tier: ModelTier) -> None:
        self._total_cost += cost_usd
        log.info("cost_router.cost", tier=tier.value, cost_usd=round(cost_usd, 6))

    @property
    def summary(self) -> dict[str, Any]:
        return {
            "calls_per_tier": {t.value: n for t, n in self._call_count.items()},
            "total_cost_usd": round(self._total_cost, 4),
        }


# Singleton — imported and reused across agents
_ROUTER: CostRouter | None = None


def get_cost_router() -> CostRouter:
    global _ROUTER
    if _ROUTER is None:
        _ROUTER = CostRouter()
    return _ROUTER
