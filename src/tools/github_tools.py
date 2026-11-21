"""GitHub API tools using PyGithub."""
from __future__ import annotations

import os
import re
from typing import Any


def parse_github_url(url: str) -> dict[str, str] | None:
    """Parse a GitHub URL into owner, repo, and optionally issue/PR number."""
    pattern = (
        r"https?://github\.com/([^/]+)/([^/]+?)(?:\.git)?"
        r"(?:/issues/(\d+))?(?:/pull/(\d+))?$"
    )
    m = re.match(pattern, url.rstrip("/"))
    if not m:
        return None
    result = {"owner": m.group(1), "repo": m.group(2)}
    if m.group(3):
        result["issue_number"] = m.group(3)
    if m.group(4):
        result["pr_number"] = m.group(4)
    return result


def get_issue(
    target: str,
    issue_number: int | None = None,
    token: str = "",
) -> dict[str, Any]:
    """Fetch a GitHub issue either by full URL or by repo_full_name + issue_number."""
    auth_token = token or os.getenv("GITHUB_TOKEN", "")
    if issue_number is None:
        parsed = parse_github_url(target)
        if not parsed or "issue_number" not in parsed:
            return {"error": f"Invalid issue URL: {target}"}
        repo_full_name = f"{parsed['owner']}/{parsed['repo']}"
        issue_number = int(parsed["issue_number"])
    else:
        repo_full_name = target

    try:
        from github import Github

        g = Github(auth_token) if auth_token else Github()
        repo = g.get_repo(repo_full_name)
        issue = repo.get_issue(issue_number)
        return {
            "number": issue.number,
            "title": issue.title,
            "body": issue.body or "",
            "labels": [label.name for label in issue.labels],
            "state": issue.state,
            "html_url": issue.html_url,
        }
    except Exception as e:
        return {"error": str(e)}


def post_comment(issue_url: str, body: str, token: str = "") -> dict[str, Any]:
    """Post a comment on a GitHub issue or PR."""
    auth_token = token or os.getenv("GITHUB_TOKEN", "")
    parsed = parse_github_url(issue_url)
    if not parsed:
        return {"error": f"Invalid issue URL: {issue_url}", "success": False}

    num_str = parsed.get("issue_number") or parsed.get("pr_number")
    if not num_str:
        return {"error": "No issue or PR number found in URL", "success": False}

    repo_full_name = f"{parsed['owner']}/{parsed['repo']}"
    issue_number = int(num_str)

    try:
        from github import Github

        g = Github(auth_token) if auth_token else Github()
        repo = g.get_repo(repo_full_name)
        issue = repo.get_issue(issue_number)
        comment = issue.create_comment(body)
        return {
            "success": True,
            "comment_id": comment.id,
            "html_url": comment.html_url,
        }
    except Exception as e:
        return {"error": str(e), "success": False}


def create_pull_request(
    repo_full_name: str,
    title: str,
    body: str,
    head_branch: str,
    base_branch: str = "main",
    token: str = "",
) -> dict[str, Any]:
    """Create a GitHub pull request."""
    auth_token = token or os.getenv("GITHUB_TOKEN", "")
    try:
        from github import Github

        g = Github(auth_token) if auth_token else Github()
        repo = g.get_repo(repo_full_name)
        pr = repo.create_pull(title=title, body=body, head=head_branch, base=base_branch)
        return {"success": True, "pr_number": pr.number, "pr_url": pr.html_url, "title": pr.title}
    except Exception as e:
        return {"error": str(e), "success": False}


def list_repo_files(repo_full_name: str, token: str = "", path: str = "") -> dict[str, Any]:
    """List files in a GitHub repo."""
    auth_token = token or os.getenv("GITHUB_TOKEN", "")
    try:
        from github import Github

        g = Github(auth_token) if auth_token else Github()
        repo = g.get_repo(repo_full_name)
        contents = repo.get_contents(path)
        if not isinstance(contents, list):
            contents = [contents]
        return {
            "files": [
                {"name": c.name, "path": c.path, "type": c.type, "size": c.size}
                for c in contents
            ]
        }
    except Exception as e:
        return {"error": str(e)}
