"""GitHub App trigger parser and agent runner.

Parses webhook payloads to find ``@agent`` commands and launches agent runs.

Supported commands (case-insensitive, in issue/PR comments):
    @agent fix this
    @agent fix
    @agent solve
    @agent implement
    @agent help
"""
from __future__ import annotations

import re
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Supported @agent commands
# ---------------------------------------------------------------------------

_AGENT_PATTERN = re.compile(
    r"@agent\s+(fix(?:\s+this)?|solve|implement|help|analyze|review)",
    re.IGNORECASE,
)

_COMMAND_ALIASES: dict[str, str] = {
    "fix": "solve",
    "fix this": "solve",
    "solve": "solve",
    "implement": "solve",
    "help": "solve",
    "analyze": "analyze",
    "review": "review",
}


# ---------------------------------------------------------------------------
# Parse trigger from webhook payload
# ---------------------------------------------------------------------------

def parse_trigger(
    payload: dict[str, Any],
    event_type: str = "issue_comment",
) -> dict[str, Any] | None:
    """Return a trigger dict if the comment contains an @agent command.

    Returns ``None`` if the comment is not an agent trigger.
    """
    # Only act on new comments (not edits/deletes)
    action = payload.get("action", "")
    if action not in {"created", "submitted"}:
        return None

    # Extract comment body
    if event_type == "issue_comment":
        comment = payload.get("comment", {})
        issue = payload.get("issue", {})
        repo = payload.get("repository", {})
        issue_url = issue.get("html_url", "")
        issue_number = issue.get("number")
        is_pr = "pull_request" in issue
    elif event_type == "pull_request_review_comment":
        comment = payload.get("comment", {})
        pr = payload.get("pull_request", {})
        repo = payload.get("repository", {})
        issue_url = pr.get("html_url", "")
        issue_number = pr.get("number")
        is_pr = True
    else:
        return None

    comment_body: str = comment.get("body", "")
    commenter_login: str = comment.get("user", {}).get("login", "")

    # Match @agent command
    match = _AGENT_PATTERN.search(comment_body)
    if match is None:
        return None

    raw_command = match.group(1).lower().strip()
    command = _COMMAND_ALIASES.get(raw_command, "solve")

    repo_url = repo.get("html_url", "")
    repo_full_name = repo.get("full_name", "")

    log.info(
        "trigger.parsed",
        command=command,
        commenter=commenter_login,
        issue_number=issue_number,
        repo=repo_full_name,
    )

    return {
        "command": command,
        "issue_url": issue_url,
        "repo_url": repo_url,
        "repo_full_name": repo_full_name,
        "issue_number": issue_number,
        "is_pr": is_pr,
        "commenter": commenter_login,
        "comment_body": comment_body,
        "raw_payload": {
            "event_type": event_type,
            "action": action,
        },
    }


# ---------------------------------------------------------------------------
# Agent runner (called in background)
# ---------------------------------------------------------------------------

async def run_agent_for_issue(trigger: dict[str, Any]) -> None:
    """Launch an agent run for the triggered issue.

    Posts a "working on it" comment, runs the agent, then posts the result.
    """
    from src.orchestrator.graph import run_agent
    from src.tools.github_tools import post_comment

    issue_url: str = trigger["issue_url"]
    repo_url: str = trigger["repo_url"]
    command: str = trigger["command"]

    # Acknowledge the trigger with a comment
    try:
        await _post_comment_async(
            issue_url,
            "🤖 **Autonomous Agent** is working on this — I'll post an update when done.",
        )
    except Exception as exc:
        log.warning("trigger.ack_comment_failed", error=str(exc))

    try:
        result = await _run_agent_async(issue_url=issue_url, repo_url=repo_url)
        pr_url = result.get("pr_url")
        if pr_url:
            msg = f"✅ Done! Pull Request ready: {pr_url}"
        else:
            error = result.get("error", "Unknown error")
            msg = f"❌ Agent finished with an error: `{error}`"
    except Exception as exc:
        log.error("trigger.agent_failed", error=str(exc))
        msg = f"❌ Agent crashed: `{exc}`"

    try:
        await _post_comment_async(issue_url, msg)
    except Exception as exc:
        log.error("trigger.result_comment_failed", error=str(exc))


# ---------------------------------------------------------------------------
# Async helpers
# ---------------------------------------------------------------------------

async def _run_agent_async(issue_url: str, repo_url: str) -> dict[str, Any]:
    """Run the synchronous agent in a thread pool executor."""
    import asyncio
    from functools import partial
    from src.orchestrator.graph import run_agent

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        partial(run_agent, issue_url=issue_url, repo_url=repo_url),
    )
    return result or {}


async def _post_comment_async(issue_url: str, body: str) -> None:
    import asyncio
    from functools import partial
    from src.tools.github_tools import post_comment

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, partial(post_comment, issue_url, body))
