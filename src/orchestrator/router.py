"""Routing logic for LangGraph conditional edges."""
from __future__ import annotations

from typing import Any

from src.orchestrator.state import AgentState
from src.utils.logging import get_logger

logger = get_logger(__name__)

MAX_RETRIES = 3


def route_after_test(state: AgentState | dict[str, Any]) -> str:
    """
    Decide what to do after the Tester agent runs.

    Returns:
        'pass_next_step' — test passed, more steps remain
        'pass_done'      — test passed, all steps done → go to review
        'fail_retry'     — test failed, retries available → debug
        'fail_escalate'  — test failed, retries exhausted → stop
    """
    if isinstance(state, dict):
        last_test = state.get("test_result")
        if last_test is None:
            results = state.get("test_results") or []
            last_test = results[-1] if results else None
        plan = state.get("plan") or []
        current_step = state.get("current_step", 0)
        retry_count = state.get("retry_count", 0)
    else:
        last_test = state.last_test_result()
        plan = state.plan
        current_step = state.current_step
        retry_count = state.retry_count

    passed = getattr(last_test, "passed", True) if last_test is not None else True

    if passed:
        total_steps = len(plan)
        next_step = current_step + 1
        if next_step < total_steps:
            logger.info("route_pass_next_step", next_step=next_step, total=total_steps)
            return "pass_next_step"
        else:
            logger.info("route_pass_done", total=total_steps)
            return "pass_done"
    else:
        if retry_count < MAX_RETRIES:
            logger.info("route_fail_retry", retry_count=retry_count, max=MAX_RETRIES)
            return "fail_retry"
        else:
            logger.warning("route_fail_escalate", retry_count=retry_count)
            return "fail_escalate"


def route_after_review(state: AgentState | dict[str, Any]) -> str:
    """
    Decide what to do after security scan (which follows Reviewer).

    Returns:
        'approved'        — approved, open PR
        'changes_needed'  — issues found, go back to code
    """
    if isinstance(state, dict):
        report = state.get("review_report")
    else:
        report = state.review_report

    if report and getattr(report, "approved", False):
        score = getattr(report, "score", 10.0)
        logger.info("route_approved", score=score)
        return "approved"

    score = getattr(report, "score", 0.0) if report else 0.0
    logger.info("route_changes_needed", score=score)
    return "changes_needed"
