"""Repo Analyst Agent — clones repo, indexes it, finds relevant files."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from src.llm.client import LLMClient, get_llm_client
from src.orchestrator.state import AgentState
from src.tools.file_tools import get_file_tree
from src.utils.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a code repository analyst.

Given a directory listing and file contents, produce a structured repo summary.

Output MUST be valid JSON:
{
  "language": "python|javascript|typescript|java|go|rust|other",
  "framework": "django|flask|fastapi|react|vue|spring|none|other",
  "test_command": "pytest",
  "lint_command": "ruff check .",
  "entry_points": ["src/main.py"],
  "key_directories": {"src": "main source"},
  "summary": "2-3 sentence description"
}

Return ONLY valid JSON."""

RELEVANCE_PROMPT = """Given a task goal and a file tree, identify the most relevant files.
Return a JSON array of file paths (relative to repo root), maximum 15, most important first.
Return ONLY a JSON array.

Task: {goal}

File tree:
{tree}"""


def setup_repo(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Clone repo (if URL given) and analyze its structure."""
    if llm is None:
        llm = get_llm_client(fast=True)

    repo_path = state.repo_path

    if state.repo_url and not repo_path:
        tmpdir = tempfile.mkdtemp(prefix="agent_repo_")
        logger.info("cloning_repo", url=state.repo_url, target=tmpdir)
        result = subprocess.run(
            ["git", "clone", state.repo_url, tmpdir, "--depth=1"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            logger.error("clone_failed", stderr=result.stderr)
            return {"status": "failed"}
        repo_path = tmpdir

    if not repo_path:
        repo_path = tempfile.mkdtemp(prefix="agent_workspace_")
        logger.info("created_workspace", path=repo_path)

    tree = get_file_tree(workspace=repo_path, max_depth=3)
    key_files_content = ""
    for fname in [
        "README.md",
        "pyproject.toml",
        "package.json",
        "pom.xml",
        "requirements.txt",
        "Cargo.toml",
        "go.mod",
        "Makefile",
    ]:
        fp = Path(repo_path) / fname
        if fp.exists():
            content = fp.read_text(encoding="utf-8", errors="replace")[:2000]
            key_files_content += f"\n--- {fname} ---\n{content}\n"

    prompt = f"File tree:\n{tree}\n\nKey files:{key_files_content}"
    response = llm.complete(messages=[{"role": "user", "content": prompt}], system=SYSTEM_PROMPT)
    state.budget.used_tokens += response["input_tokens"] + response["output_tokens"]
    state.budget.used_cost_usd += response["cost_usd"]

    repo_info: dict[str, Any] = {}
    try:
        content_clean = re.sub(r"```(?:json)?\n?", "", response["content"]).strip()
        repo_info = json.loads(content_clean)
    except (json.JSONDecodeError, ValueError):
        repo_info = {"language": "python", "test_command": "pytest", "summary": "Repository analyzed."}

    logger.info("repo_analyzed", language=repo_info.get("language"), repo_path=repo_path)
    return {
        "repo_path": repo_path,
        "repo_summary": repo_info.get("summary", ""),
        "test_command": repo_info.get("test_command", "pytest"),
        "language": repo_info.get("language", "python"),
    }


def retrieve_context(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Find files relevant to the current task."""
    if llm is None:
        llm = get_llm_client(fast=True)
    if not state.repo_path:
        return {"relevant_files": []}

    goal = state.task_spec.goal if state.task_spec else state.task
    tree = get_file_tree(workspace=state.repo_path, max_depth=4)
    prompt = RELEVANCE_PROMPT.format(goal=goal, tree=tree)
    response = llm.complete(messages=[{"role": "user", "content": prompt}])
    state.budget.used_tokens += response["input_tokens"] + response["output_tokens"]
    state.budget.used_cost_usd += response["cost_usd"]

    try:
        content_clean = re.sub(r"```(?:json)?\n?", "", response["content"]).strip()
        relevant_files = json.loads(content_clean)
        if not isinstance(relevant_files, list):
            relevant_files = []
    except (json.JSONDecodeError, ValueError):
        relevant_files = []

    logger.info("context_retrieved", count=len(relevant_files))
    return {"relevant_files": relevant_files[:15]}
