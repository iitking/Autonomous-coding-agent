"""Tester Agent — runs tests in sandbox and returns structured results."""
from __future__ import annotations

import re
from typing import Any

from src.orchestrator.state import AgentState, TestResult
from src.sandbox.docker_runner import run_tests_in_sandbox
from src.tools.shell_tools import run_command
from src.utils.logging import get_logger

logger = get_logger(__name__)


def run_tests(state: AgentState) -> dict[str, Any]:
    """Run tests for the current step."""
    repo_path = state.repo_path or "."
    test_cmd = state.test_command or "pytest"
    language = state.language or "python"
    step = state.current_plan_step()
    step_id = step.id if step else 0

    logger.info("run_tests_start", test_cmd=test_cmd, step_id=step_id)

    try:
        result = run_tests_in_sandbox(
            workspace=repo_path,
            test_command=test_cmd,
            language=language,
            timeout=300,
        )
    except Exception as e:
        logger.warning("sandbox_unavailable", error=str(e), fallback="local")
        result = run_command(test_cmd, workspace=repo_path, timeout=180)

    passed = result.get("success", False)
    stdout = result.get("stdout", "")
    stderr = result.get("stderr", "")
    logs = stdout + ("\n" + stderr if stderr else "")

    failed_tests: list[str] = []
    for line in logs.splitlines():
        if re.match(r"FAILED\s+\S+::\S+", line):
            failed_tests.append(line.strip())

    coverage: float | None = None
    cov_match = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", logs)
    if cov_match:
        coverage = float(cov_match.group(1))

    test_result = TestResult(
        step_id=step_id,
        passed=passed,
        failed_tests=failed_tests[:10],
        error_logs=logs[:5000] if not passed else "",
        coverage=coverage,
    )

    test_results = list(state.test_results) + [test_result]
    logger.info("run_tests_done", passed=passed, failed_count=len(failed_tests))
    return {"test_results": test_results}
