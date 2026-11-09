"""Budget and step limit guardrails."""
from __future__ import annotations

from src.orchestrator.state import AgentState


def check_budget(state: AgentState) -> str | None:
    """Check if the run is within budget. Returns None if OK, error string if exceeded."""
    budget = state.budget
    if budget.is_exhausted:
        return (
            f"Budget exhausted: used ${budget.used_cost_usd:.4f} / ${budget.max_cost_usd}, "
            f"{budget.used_tokens} / {budget.max_tokens} tokens"
        )
    if state.retry_count > 15:
        return f"Too many retries: {state.retry_count}"
    return None


def check_step_limit(state: AgentState, max_steps: int = 40) -> str | None:
    """Check if the step limit is exceeded."""
    if state.current_step >= max_steps:
        return f"Step limit reached: {state.current_step}/{max_steps}"
    return None
