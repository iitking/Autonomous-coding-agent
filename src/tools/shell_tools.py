"""Shell execution tools with safety guardrails."""
from __future__ import annotations

import subprocess
from typing import Any

from src.guardrails.command_filter import CommandFilter

_filter = CommandFilter()


def run_command(
    cmd: str,
    workspace: str = ".",
    timeout: int = 60,
    env: dict[str, str] | None = None,
    max_output_chars: int = 10_000,
) -> dict[str, Any]:
    """Run a shell command in the workspace with safety checks."""
    blocked = _filter.check(cmd)
    if blocked:
        return {"error": f"Command blocked by safety filter: {blocked}"}

    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            cwd=workspace,
            timeout=timeout,
            env=env,
        )
        stdout = result.stdout or ""
        stderr = result.stderr or ""

        truncated = False
        if len(stdout) > max_output_chars:
            stdout = stdout[:max_output_chars] + "\n... [stdout truncated]"
            truncated = True
        if len(stderr) > max_output_chars:
            stderr = stderr[:max_output_chars] + "\n... [stderr truncated]"
            truncated = True

        return {
            "returncode": result.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "truncated": truncated,
            "success": result.returncode == 0,
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Command timed out after {timeout}s: {cmd}"}
    except Exception as e:
        return {"error": str(e)}
