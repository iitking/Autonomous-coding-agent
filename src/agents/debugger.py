"""Debugger Agent — analyzes test failures and proposes fixes."""
from __future__ import annotations

import re
from typing import Any

from src.llm.client import LLMClient, get_llm_client
from src.orchestrator.state import AgentState
from src.tools.file_tools import read_file
from src.utils.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are an expert debugger analyzing a test failure.

Given: failing test output, the diff applied, and relevant source code.

1. Identify the ROOT CAUSE in 2 sentences
2. Propose the SMALLEST fix as SEARCH/REPLACE blocks

If this is the same error seen before, change your approach.

Format:
ROOT_CAUSE: <explanation>
FIX:
<<<SEARCH file:path/to/file.py
(exact code)
>>>
<<<REPLACE
(corrected code)
>>>"""


def debug(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Analyze the last test failure and propose a fix."""
    if llm is None:
        llm = get_llm_client()

    last_test = state.last_test_result()
    if not last_test:
        return {}

    last_patch = state.last_patch()
    repo_path = state.repo_path or "."
    step = state.current_plan_step()

    error_logs = last_test.error_logs[:3000]
    diff_text = last_patch.diff[:2000] if last_patch else "No previous patch"

    file_ctx = ""
    files_to_read = step.files_to_touch[:3] if step else state.relevant_files[:3]
    for fpath in files_to_read:
        result = read_file(fpath, workspace=repo_path, max_chars=2000)
        if "content" in result:
            file_ctx += f"\n--- {fpath} ---\n{result['content']}\n"

    prev_errors = "\n".join(state.error_history[-3:]) if state.error_history else "None"
    user_msg = (
        f"FAILING TESTS OUTPUT:\n{error_logs}\n\n"
        f"PATCH APPLIED:\n{diff_text}\n\n"
        f"RELEVANT CODE:{file_ctx}\n\n"
        f"PREVIOUS ERRORS (loop detection):\n{prev_errors}"
    )

    logger.info("debug_start", retry_count=state.retry_count, step_id=step.id if step else 0)
    response = llm.complete(messages=[{"role": "user", "content": user_msg}], system=SYSTEM_PROMPT)
    state.budget.used_tokens += response["input_tokens"] + response["output_tokens"]
    state.budget.used_cost_usd += response["cost_usd"]

    content = response["content"]
    root_cause = ""
    rc_match = re.search(r"ROOT_CAUSE:\s*(.+?)(?:\nFIX:|$)", content, re.DOTALL)
    if rc_match:
        root_cause = rc_match.group(1).strip()

    new_error = f"Step {step.id if step else '?'}: {root_cause or error_logs[:200]}"
    error_history = list(state.error_history) + [new_error]
    messages = list(state.messages) + [{"role": "assistant", "content": content}]

    logger.info("debug_done", root_cause=root_cause[:100])
    return {
        "error_history": error_history,
        "messages": messages,
        "retry_count": state.retry_count + 1,
    }
