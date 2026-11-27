"""MCP tool definitions — exposes agent tools over Model Context Protocol.

Each ``MCPTool`` has:
- A ``name`` (snake_case identifier)
- A JSON Schema for its ``inputSchema``
- An async ``execute`` coroutine

The ``TOOL_REGISTRY`` dict maps tool names → MCPTool instances.
``dispatch_tool(name, args)`` routes calls and returns a string result.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine

from src.utils.logging import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# MCPTool descriptor
# ---------------------------------------------------------------------------

@dataclass
class MCPTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[..., Coroutine[Any, Any, str]]
    tags: list[str] = field(default_factory=list)

    def to_mcp_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


# ---------------------------------------------------------------------------
# Tool handlers
# ---------------------------------------------------------------------------

async def _handle_read_file(path: str, start_line: int = 1, end_line: int = 200) -> str:
    from src.tools.file_tools import read_file
    result = read_file(path, start_line=start_line, end_line=end_line)
    if isinstance(result, dict) and "content" in result:
        return result["content"]
    return result.get("error", str(result)) if isinstance(result, dict) else str(result)


async def _handle_list_dir(path: str) -> str:
    from src.tools.file_tools import list_dir
    result = list_dir(path)
    if isinstance(result, dict):
        if "error" in result:
            return result["error"]
        lines = [f"[DIR]  {d}" for d in result.get("dirs", [])]
        lines.extend(f"[FILE] {f['name']} ({f.get('size', 0)} bytes)" for f in result.get("files", []))
        return "\n".join(lines) if lines else "(empty directory)"
    return "\n".join(result) if isinstance(result, list) else str(result)


async def _handle_search_code(query: str, path: str = ".", language: str = "") -> str:
    from src.tools.search_tools import search_code
    result = search_code(query, workspace=path)
    matches = result.get("matches", []) if isinstance(result, dict) else []
    if not matches:
        return "No matches found."
    return "\n".join(
        f"{m.get('file')}:{m.get('line')}: {m.get('content', '')}" for m in matches[:30]
    )


async def _handle_run_command(command: str, work_dir: str = ".") -> str:
    from src.tools.shell_tools import run_command
    result = run_command(command, workspace=work_dir)
    if isinstance(result, dict):
        if "error" in result:
            return f"Error: {result['error']}"
        out = result.get("stdout", "")
        err = result.get("stderr", "")
        return (out + ("\nSTDERR:\n" + err if err else "")).strip() or "(no output)"
    return str(result)


async def _handle_git_diff(repo_path: str = ".") -> str:
    from src.tools.git_tools import git_diff
    result = git_diff(workspace=repo_path)
    if isinstance(result, dict):
        return result.get("diff", str(result)) or "(no diff)"
    return str(result)


async def _handle_get_file_tree(path: str = ".", max_depth: int = 3) -> str:
    from src.tools.file_tools import get_file_tree
    return get_file_tree(workspace=path, max_depth=max_depth)


async def _handle_find_symbol(symbol: str, path: str = ".") -> str:
    from src.tools.search_tools import find_symbol
    result = find_symbol(name=symbol, workspace=path)
    defs = result.get("definitions", []) if isinstance(result, dict) else []
    if not defs:
        return f"Symbol '{symbol}' not found."
    return "\n".join(
        f"{d.get('file')}:{d.get('line')}: {d.get('content', '')}" for d in defs[:20]
    )


async def _handle_get_issue(issue_url: str) -> str:
    from src.tools.github_tools import get_issue
    issue = get_issue(issue_url)
    return str(issue)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

TOOL_REGISTRY: dict[str, MCPTool] = {
    "read_file": MCPTool(
        name="read_file",
        description="Read a source file from the repository. Returns the specified line range.",
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute or relative file path"},
                "start_line": {"type": "integer", "description": "First line to read (1-indexed)", "default": 1},
                "end_line": {"type": "integer", "description": "Last line to read (inclusive)", "default": 200},
            },
            "required": ["path"],
        },
        handler=_handle_read_file,
        tags=["file"],
    ),
    "list_dir": MCPTool(
        name="list_dir",
        description="List the contents of a directory.",
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path"},
            },
            "required": ["path"],
        },
        handler=_handle_list_dir,
        tags=["file"],
    ),
    "search_code": MCPTool(
        name="search_code",
        description="Full-text or regex search across the codebase.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query or regex"},
                "path": {"type": "string", "description": "Directory to search in", "default": "."},
                "language": {"type": "string", "description": "Filter by language extension (e.g. 'py')", "default": ""},
            },
            "required": ["query"],
        },
        handler=_handle_search_code,
        tags=["search"],
    ),
    "run_command": MCPTool(
        name="run_command",
        description="Run a shell command in the repository. Dangerous commands are blocked.",
        input_schema={
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "work_dir": {"type": "string", "description": "Working directory", "default": "."},
            },
            "required": ["command"],
        },
        handler=_handle_run_command,
        tags=["shell"],
    ),
    "git_diff": MCPTool(
        name="git_diff",
        description="Show the current git diff (unstaged + staged changes).",
        input_schema={
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the git repository", "default": "."},
            },
        },
        handler=_handle_git_diff,
        tags=["git"],
    ),
    "get_file_tree": MCPTool(
        name="get_file_tree",
        description="Get a tree view of the repository structure.",
        input_schema={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Root path", "default": "."},
                "max_depth": {"type": "integer", "description": "Max directory depth", "default": 3},
            },
        },
        handler=_handle_get_file_tree,
        tags=["file"],
    ),
    "find_symbol": MCPTool(
        name="find_symbol",
        description="Find a function, class, or variable definition by name.",
        input_schema={
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Symbol name to find"},
                "path": {"type": "string", "description": "Search root", "default": "."},
            },
            "required": ["symbol"],
        },
        handler=_handle_find_symbol,
        tags=["search"],
    ),
    "get_issue": MCPTool(
        name="get_issue",
        description="Fetch a GitHub issue by URL and return its title, body, and labels.",
        input_schema={
            "type": "object",
            "properties": {
                "issue_url": {"type": "string", "description": "Full GitHub issue URL"},
            },
            "required": ["issue_url"],
        },
        handler=_handle_get_issue,
        tags=["github"],
    ),
}


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

async def dispatch_tool(name: str, arguments: dict[str, Any]) -> str:
    """Call the named tool with the given arguments."""
    if name not in TOOL_REGISTRY:
        raise KeyError(f"Tool not found: {name!r}. Available: {list(TOOL_REGISTRY)}")
    tool = TOOL_REGISTRY[name]
    log.info("mcp.tool.call", name=name, args=list(arguments.keys()))
    result = await tool.handler(**arguments)
    return result
