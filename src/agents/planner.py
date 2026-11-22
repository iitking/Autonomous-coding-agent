"""Planner Agent — decomposes task into ordered steps."""
from __future__ import annotations

import json
import re
from typing import Any

from src.llm.client import LLMClient, get_llm_client
from src.orchestrator.state import AgentState, PlanStep
from src.tools.file_tools import read_file
from src.utils.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a senior software architect creating an implementation plan.

Output MUST be a JSON array of steps:
[
  {
    "id": 1,
    "description": "What to do in this step",
    "files_to_touch": ["src/module.py"],
    "verification": "How to verify this step (test command or assertion)"
  }
]

Rules:
- Each step must be small and independently verifiable
- Maximum 10 steps
- Return ONLY valid JSON array, no markdown fences"""


def plan(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Generate (or re-generate) the implementation plan."""
    if llm is None:
        llm = get_llm_client()

    task_info = ""
    if state.task_spec:
        task_info = (
            f"Goal: {state.task_spec.goal}\n"
            f"Type: {state.task_spec.task_type}\n"
            f"Acceptance criteria:\n"
            + "\n".join(f"  - {c}" for c in state.task_spec.acceptance_criteria)
        )
    else:
        task_info = f"Task: {state.task}"

    repo_context = f"\nRepo summary: {state.repo_summary or 'N/A'}"
    if state.language:
        repo_context += f"\nLanguage: {state.language}"
    if state.test_command:
        repo_context += f"\nTest command: {state.test_command}"
    if state.relevant_files:
        repo_context += "\nRelevant files:\n" + "\n".join(f"  - {f}" for f in state.relevant_files)

    file_contents = ""
    if state.repo_path and state.relevant_files:
        for fpath in state.relevant_files[:2]:
            result = read_file(fpath, workspace=state.repo_path, max_chars=3000)
            if "content" in result:
                file_contents += f"\n--- {fpath} ---\n{result['content']}\n"

    error_ctx = ""
    if state.error_history:
        error_ctx = "\nPrevious errors:\n" + "\n".join(f"  - {e}" for e in state.error_history[-3:])

    user_msg = task_info + repo_context + file_contents + error_ctx
    logger.info("plan_start", task=state.task[:80], replan=bool(state.error_history))

    response = llm.complete(messages=[{"role": "user", "content": user_msg}], system=SYSTEM_PROMPT)
    state.budget.used_tokens += response["input_tokens"] + response["output_tokens"]
    state.budget.used_cost_usd += response["cost_usd"]

    try:
        content_clean = re.sub(r"```(?:json)?\n?", "", response["content"]).strip()
        steps_data = json.loads(content_clean)
        plan_steps = [
            PlanStep(
                id=s.get("id", i + 1),
                description=s.get("description", ""),
                files_to_touch=s.get("files_to_touch", []),
                verification=s.get("verification", ""),
            )
            for i, s in enumerate(steps_data)
        ]
    except (json.JSONDecodeError, ValueError, KeyError) as e:
        logger.warning("plan_parse_error", error=str(e))
        plan_steps = [
            PlanStep(
                id=1,
                description=state.task_spec.goal if state.task_spec else state.task,
                files_to_touch=state.relevant_files[:3],
                verification=state.test_command or "Manual review",
            )
        ]

    logger.info("plan_done", steps=len(plan_steps))
    return {"plan": plan_steps, "current_step": 0}
