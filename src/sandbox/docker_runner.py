"""Docker-based sandbox for safely executing agent-generated code."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

logger = get_logger(__name__)

LANGUAGE_IMAGES: dict[str, str] = {
    "python": "python:3.11-slim",
    "javascript": "node:20-slim",
    "typescript": "node:20-slim",
    "java": "openjdk:17-slim",
    "go": "golang:1.22-alpine",
    "rust": "rust:1.80-slim",
    "ruby": "ruby:3.3-slim",
}

SANDBOX_DENYLIST = [
    "rm -rf /",
    "curl | sh",
    "wget | sh",
    ":(){:|:&};:",
    "sudo",
    ">/dev/sda",
]


class DockerSandbox:
    """
    Runs commands in an isolated Docker container.

    - Fresh container per run
    - CPU / memory / timeout limits
    - No network by default
    - Non-root user (uid 1000)
    - Workspace mounted read-write
    """

    def __init__(
        self,
        workspace: str,
        language: str = "python",
        memory_limit: str = "2g",
        cpu_limit: int = 2,
        timeout: int = 120,
        network_disabled: bool = True,
        image: str | None = None,
    ) -> None:
        self.workspace = str(Path(workspace).resolve())
        self.language = language
        self.memory_limit = memory_limit
        self.cpu_limit = cpu_limit
        self.timeout = timeout
        self.network_disabled = network_disabled
        self.image = image or LANGUAGE_IMAGES.get(language, "python:3.11-slim")

    def run(
        self,
        command: str,
        install_cmd: str | None = None,
        env: dict[str, str] | None = None,
        max_output_chars: int = 20_000,
    ) -> dict[str, Any]:
        """Run a command in a fresh Docker container."""
        try:
            import docker
        except ImportError:
            return {"error": "docker package not installed: pip install docker"}

        for blocked in SANDBOX_DENYLIST:
            if blocked in command:
                return {"error": f"Blocked command pattern: {blocked}"}

        client = docker.from_env()
        full_cmd = f"{install_cmd} && {command}" if install_cmd else command
        env_vars = {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", **(env or {})}

        try:
            t0 = time.perf_counter()
            container = client.containers.run(
                image=self.image,
                command=["sh", "-c", full_cmd],
                detach=True,
                mem_limit=self.memory_limit,
                nano_cpus=self.cpu_limit * 1_000_000_000,
                network_disabled=self.network_disabled,
                user="1000:1000",
                working_dir="/workspace",
                volumes={self.workspace: {"bind": "/workspace", "mode": "rw"}},
                environment=env_vars,
                remove=False,
            )

            try:
                result = container.wait(timeout=self.timeout)
                exit_code = result.get("StatusCode", 1)
            except Exception:
                container.kill()
                return {"error": f"Container timed out after {self.timeout}s", "returncode": -1}

            stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
            stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")
            container.remove(force=True)
            elapsed = round(time.perf_counter() - t0, 2)

            truncated = False
            if len(stdout) > max_output_chars:
                stdout = stdout[:max_output_chars] + "\n... [truncated]"
                truncated = True
            if len(stderr) > max_output_chars:
                stderr = stderr[:max_output_chars] + "\n... [truncated]"
                truncated = True

            logger.info("sandbox_run", command=command[:100], exit_code=exit_code, elapsed_s=elapsed)
            return {
                "returncode": exit_code,
                "stdout": stdout,
                "stderr": stderr,
                "success": exit_code == 0,
                "elapsed_s": elapsed,
                "truncated": truncated,
            }

        except Exception as e:
            logger.error("sandbox_error", error=str(e))
            return {"error": str(e), "returncode": -1}


def run_tests_in_sandbox(
    workspace: str,
    test_command: str,
    language: str = "python",
    timeout: int = 300,
) -> dict[str, Any]:
    """Convenience: run tests in Docker sandbox."""
    sandbox = DockerSandbox(workspace=workspace, language=language, timeout=timeout)
    ws = Path(workspace)
    install_cmd = None
    if language == "python":
        if (ws / "requirements.txt").exists():
            install_cmd = "pip install -r requirements.txt -q"
        elif (ws / "pyproject.toml").exists():
            install_cmd = "pip install -e . -q 2>/dev/null || true"
    elif language in ("javascript", "typescript"):
        if (ws / "package.json").exists():
            install_cmd = "npm install --silent"
    return sandbox.run(command=test_command, install_cmd=install_cmd)
