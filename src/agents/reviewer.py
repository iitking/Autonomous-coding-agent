"""Reviewer Agent — reviews the final diff for quality and correctness."""
from __future__ import annotations

import json
import re
from typing import Any

from src.llm.client import LLMClient, get_llm_client
from src.orchestrator.state import AgentState, ReviewReport
from src.tools.git_tools import git_diff
from src.utils.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a strict senior code reviewer.

Review the diff. Output MUST be valid JSON:
{
  "score": 8.5,
  "correctness": 9,
  "edge_cases": 8,
  "readability": 9,
  "security": 9,
  "test_coverage": 7,
  "issues": ["file.py:42 - potential null pointer"],
  "approved": true,
  "summary": "Overall assessment in 2-3 sentences"
}

Approve (approved: true) ONLY if score >= 8.0. Return ONLY valid JSON."""


def review(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Review the full diff and return a ReviewReport."""
    if llm is None:
        llm = get_llm_client()

    repo_path = state.repo_path or "."
    diff_result = git_diff(workspace=repo_path)
    diff_text = diff_result.get("diff", "")[:6000]

    if not diff_text:
        report = ReviewReport(score=9.0, approved=True, summary="No changes detected. Task may already be complete.")
        return {"review_report": report}

    task_goal = state.task_spec.goal if state.task_spec else state.task
    user_msg = f"Task goal: {task_goal}\n\nFull diff to review:\n```diff\n{diff_text}\n```"

    logger.info("review_start", diff_lines=diff_text.count("\n"))
    response = llm.complete(messages=[{"role": "user", "content": user_msg}], system=SYSTEM_PROMPT)
    state.budget.used_tokens += response["input_tokens"] + response["output_tokens"]
    state.budget.used_cost_usd += response["cost_usd"]

    try:
        content_clean = re.sub(r"```(?:json)?\n?", "", response["content"]).strip()
        data = json.loads(content_clean)
        report = ReviewReport(
            score=float(data.get("score", 7.0)),
            issues=data.get("issues", []),
            approved=data.get("approved", False),
            summary=data.get("summary", ""),
        )
    except (json.JSONDecodeError, ValueError):
        report = ReviewReport(score=7.0, approved=False, summary="Review parsing failed.")

    logger.info("review_done", score=report.score, approved=report.approved)
    return {"review_report": report}
