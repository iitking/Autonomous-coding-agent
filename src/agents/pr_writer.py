"""PR Writer Agent — creates branch, commits, and opens a pull request."""
from __future__ import annotations

from typing import Any

from src.llm.client import LLMClient, get_llm_client
from src.orchestrator.state import AgentState
from src.tools.git_tools import create_branch, git_commit, git_push
from src.tools.github_tools import create_pull_request, parse_github_url
from src.utils.logging import get_logger

logger = get_logger(__name__)

PR_BODY_PROMPT = """Write a clear GitHub Pull Request description.

Task: {goal}
Test results: {test_summary}
Files changed: {files_changed}

Include sections:
## Summary
## Changes
## Testing
## Notes

Be concise and professional."""


def open_pr(state: AgentState, llm: LLMClient | None = None) -> dict[str, Any]:
    """Create git branch, commit, push, and open a PR."""
    if llm is None:
        llm = get_llm_client(fast=True)

    repo_path = state.repo_path or "."
    run_id_short = state.run_id[:8]
    goal = state.task_spec.goal if state.task_spec else state.task

    # Create branch
    branch_name = f"agent/fix-{run_id_short}"
    create_branch(branch_name, workspace=repo_path)

    # Commit
    commit_msg = (
        f"fix: {goal[:72]}\n\n"
        f"Automated fix by autonomous-coding-agent (run: {state.run_id})"
    )
    git_commit(commit_msg, workspace=repo_path)

    # Generate PR description
    test_summary = (
        "All tests passing"
        if state.test_results and state.test_results[-1].passed
        else "Tests not run"
    )
    files_changed = list({f for p in state.patches for f in p.file_path.split(", ")})

    pr_body_response = llm.complete(
        messages=[
            {
                "role": "user",
                "content": PR_BODY_PROMPT.format(
                    goal=goal,
                    test_summary=test_summary,
                    files_changed=", ".join(files_changed[:10]),
                ),
            }
        ]
    )
    pr_body = pr_body_response["content"]
    state.budget.used_tokens += pr_body_response["input_tokens"] + pr_body_response["output_tokens"]
    state.budget.used_cost_usd += pr_body_response["cost_usd"]

    pr_url = None
    pr_number = None

    if state.repo_url:
        try:
            from src.config import settings

            token = settings.github_token
        except Exception:
            token = ""

        push_result = git_push(branch=branch_name, workspace=repo_path)
        if push_result.get("success") and token:
            parsed = parse_github_url(state.repo_url)
            if parsed:
                repo_full = f"{parsed['owner']}/{parsed['repo']}"
                pr_result = create_pull_request(
                    repo_full_name=repo_full,
                    title=f"fix: {goal[:72]}",
                    body=pr_body,
                    head_branch=branch_name,
                    token=token,
                )
                pr_url = pr_result.get("pr_url")
                pr_number = pr_result.get("pr_number")
                logger.info("pr_created", pr_url=pr_url)

    return {
        "branch_name": branch_name,
        "pr_url": pr_url,
        "pr_number": pr_number,
        "status": "success",
    }
