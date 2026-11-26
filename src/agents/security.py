"""Security Agent — runs bandit/semgrep security scans."""
from __future__ import annotations

import json
from typing import Any

from src.orchestrator.state import AgentState, SecurityReport
from src.tools.shell_tools import run_command
from src.utils.logging import get_logger

logger = get_logger(__name__)


def security_scan(state: AgentState) -> dict[str, Any]:
    """Run security scans on the codebase."""
    repo_path = state.repo_path or "."
    language = state.language or "python"
    issues: list[dict[str, Any]] = []
    tools_used: list[str] = []

    if language == "python":
        result = run_command("bandit -r . -f json -q", workspace=repo_path, timeout=60)
        if result.get("returncode", 1) in (0, 1):
            tools_used.append("bandit")
            try:
                data = json.loads(result.get("stdout", "{}"))
                for issue in data.get("results", [])[:10]:
                    issues.append(
                        {
                            "tool": "bandit",
                            "severity": issue.get("issue_severity", "LOW"),
                            "file": issue.get("filename", ""),
                            "line": issue.get("line_number", 0),
                            "description": issue.get("issue_text", ""),
                        }
                    )
            except Exception:
                pass

    result = run_command("semgrep --config=auto --json . 2>/dev/null", workspace=repo_path, timeout=90)
    if result.get("success"):
        tools_used.append("semgrep")
        try:
            data = json.loads(result.get("stdout", "{}"))
            for finding in data.get("results", [])[:10]:
                issues.append(
                    {
                        "tool": "semgrep",
                        "severity": finding.get("extra", {}).get("severity", "WARNING"),
                        "file": finding.get("path", ""),
                        "line": finding.get("start", {}).get("line", 0),
                        "description": finding.get("extra", {}).get("message", ""),
                    }
                )
        except Exception:
            pass

    high_severity = [i for i in issues if i.get("severity") in ("HIGH", "ERROR", "CRITICAL")]
    passed = len(high_severity) == 0
    report = SecurityReport(issues=issues, passed=passed, tools_used=tools_used)
    logger.info("security_scan_done", issues=len(issues), passed=passed)
    return {"security_report": report}
