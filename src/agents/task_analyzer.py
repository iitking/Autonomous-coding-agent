"""Task Analyzer Agent — converts raw task/issue into structured TaskSpec."""
from __future__ import annotations

import json
import re
from typing import Any

from src.llm.client import LLMClient, get_llm_client
from src.orchestrator.state import AgentState, TaskSpec, TaskType
from src.utils.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a senior software architect and task analyst.

Given a GitHub issue or plain-text task, extract a structured task specification.

Output MUST be valid JSON:
{
  "goal": "one-sentence description",
  "acceptance_criteria": ["criterion 1"],
  "constraints": [],
  "task_type": "bugfix|feature|refactor|docs|unknown",
  "clarifying_questions": []
}

Return ONLY valid JSON, no markdown fences."""


def analyze_task(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Analyze a task and return a structured TaskSpec."""
    if llm is None:
        llm = get_llm_client()

    task_text = state.task
    if state.repo_url:
        task_text = f"Repository: {state.repo_url}\n\nTask: {state.task}"

    logger.info("analyze_task_start", task=state.task[:100])
    response = llm.complete(messages=[{"role": "user", "content": task_text}], system=SYSTEM_PROMPT)
    content = response["content"].strip()

    try:
        content_clean = re.sub(r"```(?:json)?\n?", "", content).strip()
        data = json.loads(content_clean)
        task_spec = TaskSpec(
            goal=data.get("goal", state.task),
            acceptance_criteria=data.get("acceptance_criteria", []),
            constraints=data.get("constraints", []),
            task_type=TaskType(data.get("task_type", "unknown")),
            clarifying_questions=data.get("clarifying_questions", []),
        )
    except (json.JSONDecodeError, ValueError, KeyError) as e:
        logger.warning("analyze_task_parse_error", error=str(e))
        task_spec = TaskSpec(
            goal=state.task,
            acceptance_criteria=["Task is completed successfully"],
            task_type=TaskType.UNKNOWN,
        )

    state.budget.used_tokens += response["input_tokens"] + response["output_tokens"]
    state.budget.used_cost_usd += response["cost_usd"]

    logger.info("analyze_task_done", goal=task_spec.goal, task_type=task_spec.task_type)
    return {"task_spec": task_spec}
