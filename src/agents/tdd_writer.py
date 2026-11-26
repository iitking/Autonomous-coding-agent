"""Test-Driven Development (TDD) agent.

Workflow
--------
1. **Write failing tests** — given the task spec, generate pytest test cases
   that will *fail* against the current codebase (red phase).
2. Commit the tests to the branch.
3. Hand control to the standard Coder → Tester loop which makes them green.

This inverts the normal flow so the agent starts with a clear, executable
acceptance criterion before touching any implementation code.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

_TDD_SYSTEM = """\
You are a senior software engineer practising Test-Driven Development (TDD).
Given a task description and the current repository structure, your ONLY job is
to write high-quality pytest tests that:
1. Import the functions / classes the task requires (they may not exist yet).
2. Assert the EXPECTED behaviour described in the task.
3. Will FAIL when run against the unmodified codebase.
4. Will PASS once the implementation is correct.

Output rules:
- Output ONLY valid Python code — no prose, no markdown fences.
- Use plain `assert` statements or `pytest.raises`.
- Each test function name must start with `test_`.
- Group tests in a class named `TestTask`.
- Add a module-level docstring: "Auto-generated TDD tests for: <task title>".
- Keep each test short and focused on ONE behaviour.
"""

_TDD_USER_TEMPLATE = """\
## Task title
{title}

## Task description
{description}

## Acceptance criteria
{criteria}

## Relevant files in the repo (repo map excerpt)
{repo_map}

## Target test file path
{test_file_path}

Write the pytest test file now.
"""


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

def _infer_test_path(task: Any, repo_map: str) -> str:
    """Guess a sensible path for the new test file."""
    title: str = getattr(task, "title", "task").lower()
    # Simple slug
    slug = "_".join(c if c.isalnum() else "_" for c in title.split())[:40]
    slug = slug.strip("_")
    return f"tests/test_{slug}_tdd.py"


def write_failing_tests(state: dict[str, Any]) -> dict[str, Any]:
    """LangGraph node: generate & write failing tests for the current task.

    Reads
    -----
    state["task"]        — TaskSpec
    state["repo_map"]    — str (from RepoAnalyst)
    state["_work_dir"]   — str (repo root on disk)

    Writes
    ------
    state["tdd_test_file"]   — relative path of the generated test file
    state["tdd_test_code"]   — the generated test source code
    """
    from src.llm.client import get_llm_client

    task = state.get("task")
    repo_map: str = state.get("repo_map", "")
    work_dir: str = state.get("_work_dir", ".")

    if task is None:
        log.warning("tdd.no_task")
        return state

    title = getattr(task, "title", "unknown task")
    description = getattr(task, "body", "")
    criteria = "\n".join(
        f"- {c}"
        for c in getattr(task, "acceptance_criteria", [])
    ) or "See task description."

    test_file_rel = _infer_test_path(task, repo_map)
    test_file_abs = Path(work_dir) / test_file_rel

    user_msg = _TDD_USER_TEMPLATE.format(
        title=title,
        description=description[:2000],
        criteria=criteria[:1000],
        repo_map=repo_map[:3000],
        test_file_path=test_file_rel,
    )

    llm = get_llm_client()
    try:
        test_code = llm.complete(
            system=_TDD_SYSTEM,
            user=user_msg,
            temperature=0.2,
            max_tokens=2048,
        )
    except Exception as exc:
        log.error("tdd.llm_failed", error=str(exc))
        return state

    # Strip accidental markdown fences
    if test_code.startswith("```"):
        lines = test_code.splitlines()
        test_code = "\n".join(
            l for l in lines if not l.startswith("```")
        ).strip()

    # Write to disk
    test_file_abs.parent.mkdir(parents=True, exist_ok=True)
    test_file_abs.write_text(test_code, encoding="utf-8")

    log.info("tdd.tests_written", path=test_file_rel, lines=test_code.count("\n"))

    new_state = dict(state)
    new_state["tdd_test_file"] = test_file_rel
    new_state["tdd_test_code"] = test_code
    # Flag the coder agent to know tests already exist
    new_state["_tdd_mode"] = True
    return new_state


def verify_tests_fail(state: dict[str, Any]) -> dict[str, Any]:
    """Run the TDD tests BEFORE implementation to confirm they're red.

    If tests unexpectedly pass the task may already be implemented — flag it.
    """
    from src.agents.tester import run_tests

    tdd_file = state.get("tdd_test_file")
    if not tdd_file:
        return state

    # Run only the TDD test file
    tdd_state = dict(state)
    tdd_state["_test_path_override"] = tdd_file

    tdd_state = run_tests(tdd_state)
    result = tdd_state.get("test_result")

    if result and result.passed:
        log.warning("tdd.tests_already_pass", file=tdd_file)
        tdd_state["_tdd_already_implemented"] = True
    else:
        log.info("tdd.tests_correctly_fail", file=tdd_file)
        tdd_state["_tdd_already_implemented"] = False

    return tdd_state
