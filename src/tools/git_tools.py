"""Git operation tools."""
from __future__ import annotations

import subprocess
from typing import Any


def git_clone(repo_url: str, target_dir: str) -> dict[str, Any]:
    """Clone a repository to target_dir."""
    try:
        result = subprocess.run(
            ["git", "clone", repo_url, target_dir],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            return {"error": result.stderr}
        return {"success": True, "path": target_dir}
    except Exception as e:
        return {"error": str(e)}


def git_diff(workspace: str = ".") -> dict[str, Any]:
    """Get the current git diff (staged + unstaged)."""
    try:
        result = subprocess.run(
            ["git", "diff", "HEAD"],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        return {"diff": result.stdout, "returncode": result.returncode}
    except Exception as e:
        return {"error": str(e)}


def git_status(workspace: str = ".") -> dict[str, Any]:
    """Get git status as short format."""
    try:
        result = subprocess.run(
            ["git", "status", "--short"],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        return {"status": result.stdout, "returncode": result.returncode}
    except Exception as e:
        return {"error": str(e)}


def git_add(paths: list[str], workspace: str = ".") -> dict[str, Any]:
    """Stage files for commit."""
    try:
        result = subprocess.run(
            ["git", "add", *paths],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        return {"success": result.returncode == 0, "stderr": result.stderr}
    except Exception as e:
        return {"error": str(e)}


def git_commit(message: str, workspace: str = ".") -> dict[str, Any]:
    """Create a git commit."""
    try:
        subprocess.run(["git", "add", "-A"], cwd=workspace, capture_output=True)
        result = subprocess.run(
            ["git", "commit", "-m", message],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except Exception as e:
        return {"error": str(e)}


def create_branch(branch_name: str, workspace: str = ".") -> dict[str, Any]:
    """Create and checkout a new branch."""
    try:
        result = subprocess.run(
            ["git", "checkout", "-b", branch_name],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        return {"success": result.returncode == 0, "branch": branch_name, "stderr": result.stderr}
    except Exception as e:
        return {"error": str(e)}


def git_push(remote: str = "origin", branch: str | None = None, workspace: str = ".") -> dict[str, Any]:
    """Push branch to remote."""
    try:
        cmd = ["git", "push", remote]
        if branch:
            cmd.extend(["--set-upstream", remote, branch])
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=workspace)
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except Exception as e:
        return {"error": str(e)}


def get_repo_info(workspace: str = ".") -> dict[str, Any]:
    """Get basic repo info (remote URL, current branch, last commit)."""
    info: dict[str, Any] = {}
    try:
        r = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        info["remote_url"] = r.stdout.strip()
        r = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        info["current_branch"] = r.stdout.strip()
        r = subprocess.run(
            ["git", "log", "-1", "--oneline"],
            capture_output=True,
            text=True,
            cwd=workspace,
        )
        info["last_commit"] = r.stdout.strip()
    except Exception as e:
        info["error"] = str(e)
    return info
