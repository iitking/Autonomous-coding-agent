"""Coder Agent — applies code patches to implement a plan step."""
from __future__ import annotations

import re
from typing import Any

from src.llm.client import LLMClient, get_llm_client
from src.orchestrator.state import AgentState, Patch
from src.tools.file_tools import create_file, edit_file, read_file
from src.tools.git_tools import git_diff
from src.utils.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are an expert software engineer implementing a specific plan step.

Output format — use SEARCH/REPLACE blocks for each change:
<<<SEARCH
(exact existing code to find)
>>>
<<<REPLACE
(new code to replace it with)
>>>

For NEW files:
<<<NEW_FILE path/to/file.py
(full file content)
>>>

Rules:
- Output edits as SEARCH/REPLACE blocks. Do NOT rewrite whole files.
- Follow existing code style exactly.
- Do not touch unrelated code.
- Keep changes minimal and focused."""


def _parse_edits(content: str) -> list[dict[str, Any]]:
    """Parse SEARCH/REPLACE and NEW_FILE blocks from LLM output."""
    edits: list[dict[str, Any]] = []

    new_file_pattern = re.compile(r"<<<NEW_FILE\s+(.+?)\n(.*?)>>>", re.DOTALL)
    for m in new_file_pattern.finditer(content):
        edits.append({"type": "new_file", "path": m.group(1).strip(), "content": m.group(2)})

    sr_pattern = re.compile(
        r"<<<SEARCH(?:\s+file:(.+?))?\n(.*?)>>>\s*<<<REPLACE\n(.*?)>>>", re.DOTALL
    )
    for m in sr_pattern.finditer(content):
        edits.append(
            {
                "type": "search_replace",
                "file": m.group(1).strip() if m.group(1) else None,
                "search": m.group(2),
                "replace": m.group(3),
            }
        )

    return edits


def code_step(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Implement the current plan step."""
    if llm is None:
        llm = get_llm_client()

    step = state.current_plan_step()
    if step is None:
        return {"status": "failed"}

    repo_path = state.repo_path or "."
    file_contexts = ""
    files_to_read = step.files_to_touch or state.relevant_files[:3]
    for fpath in files_to_read[:4]:
        result = read_file(fpath, workspace=repo_path, max_chars=4000)
        if "content" in result:
            file_contexts += f"\n--- {fpath} (current content) ---\n{result['content']}\n"
        else:
            file_contexts += f"\n--- {fpath} (new file — does not exist yet) ---\n"

    error_ctx = ""
    if state.error_history:
        error_ctx = (
            "\nPrevious attempt failed with:\n"
            + "\n".join(state.error_history[-2:])
            + "\n\nFix this error.\n"
        )

    task_ctx = f"Goal: {state.task_spec.goal}\n" if state.task_spec else ""
    user_msg = (
        f"{task_ctx}"
        f"Current step ({step.id}/{len(state.plan)}): {step.description}\n"
        f"Files to touch: {', '.join(step.files_to_touch) or 'as needed'}\n"
        f"Verification: {step.verification}\n"
        f"{error_ctx}"
        f"\nCurrent file contents:{file_contexts}"
    )

    logger.info("code_step_start", step_id=step.id, description=step.description[:80])
    response = llm.complete(messages=[{"role": "user", "content": user_msg}], system=SYSTEM_PROMPT)
    state.budget.used_tokens += response["input_tokens"] + response["output_tokens"]
    state.budget.used_cost_usd += response["cost_usd"]

    edits = _parse_edits(response["content"])
    applied: list[str] = []
    errors: list[str] = []

    for edit in edits:
        if edit["type"] == "new_file":
            result = create_file(edit["path"], edit["content"], workspace=repo_path)
            if result.get("success"):
                applied.append(f"Created {edit['path']}")
            else:
                errors.append(f"Failed to create {edit['path']}: {result.get('error')}")
        elif edit["type"] == "search_replace":
            target_files = [edit["file"]] if edit["file"] else step.files_to_touch
            for fpath in target_files:
                result = edit_file(fpath, edit["search"], edit["replace"], workspace=repo_path)
                if result.get("success"):
                    applied.append(f"Edited {fpath}")
                    break

    diff_result = git_diff(workspace=repo_path)
    patch = Patch(
        step_id=step.id,
        file_path=", ".join(step.files_to_touch or ["(various)"]),
        diff=diff_result.get("diff", response["content"]),
    )

    patches = list(state.patches) + [patch]
    logger.info("code_step_done", step_id=step.id, applied=len(applied), errors=len(errors))
    return {"patches": patches}
