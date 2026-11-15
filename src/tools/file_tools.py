"""File system tools for the coding agent."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def _safe_path(path: str, workspace: str) -> Path:
    """Resolve path and ensure it stays within workspace."""
    resolved = (Path(workspace) / path).resolve()
    ws_resolved = Path(workspace).resolve()
    if not str(resolved).startswith(str(ws_resolved)):
        raise PermissionError(f"Path escapes workspace: {path}")
    return resolved


def list_dir(path: str = ".", workspace: str = ".") -> dict[str, Any]:
    """List directory contents with file sizes."""
    target = _safe_path(path, workspace)
    if not target.exists():
        return {"error": f"Path not found: {path}"}
    if target.is_file():
        return {"files": [{"name": target.name, "size": target.stat().st_size}], "dirs": []}

    files = []
    dirs = []
    try:
        for item in sorted(target.iterdir()):
            if item.name.startswith(".") and item.name not in {".github", ".gitignore"}:
                continue
            if item.name in {"__pycache__", "node_modules", ".git", "venv", ".venv"}:
                continue
            if item.is_dir():
                dirs.append(item.name)
            else:
                files.append({"name": item.name, "size": item.stat().st_size, "ext": item.suffix})
    except PermissionError:
        return {"error": f"Permission denied: {path}"}

    return {"path": path, "files": files, "dirs": dirs}


def read_file(
    path: str,
    workspace: str = ".",
    start_line: int | None = None,
    end_line: int | None = None,
    max_chars: int = 20_000,
) -> dict[str, Any]:
    """Read a file, optionally a line range."""
    target = _safe_path(path, workspace)
    if not target.exists():
        return {"error": f"File not found: {path}"}
    if not target.is_file():
        return {"error": f"Not a file: {path}"}

    try:
        content = target.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return {"error": str(e)}

    lines = content.splitlines(keepends=True)
    total_lines = len(lines)

    if start_line is not None or end_line is not None:
        s = max(0, (start_line or 1) - 1)
        e = end_line if end_line is not None else total_lines
        lines = lines[s:e]
        content = "".join(lines)

    truncated = False
    if len(content) > max_chars:
        content = content[:max_chars] + "\n... [truncated]"
        truncated = True

    return {"path": path, "content": content, "total_lines": total_lines, "truncated": truncated}


def create_file(path: str, content: str, workspace: str = ".") -> dict[str, Any]:
    """Create a new file (fails if exists)."""
    target = _safe_path(path, workspace)
    if target.exists():
        return {"error": f"File already exists: {path}. Use edit_file to modify."}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {"success": True, "path": path, "size": len(content)}


def edit_file(path: str, old_content: str, new_content: str, workspace: str = ".") -> dict[str, Any]:
    """Replace old_content with new_content in a file (search-replace)."""
    target = _safe_path(path, workspace)
    if not target.exists():
        return {"error": f"File not found: {path}"}

    current = target.read_text(encoding="utf-8")
    if old_content not in current:
        # Try with normalized line endings
        normalized = current.replace("\r\n", "\n")
        old_normalized = old_content.replace("\r\n", "\n")
        if old_normalized not in normalized:
            return {
                "error": f"Content not found in {path}. Make sure old_content matches exactly.",
                "hint": "Use read_file to see the current file content first.",
            }
        current = normalized
        old_content = old_normalized

    if current.count(old_content) > 1:
        return {
            "error": (
                f"Found {current.count(old_content)} matches for old_content in {path}. "
                "Make old_content more specific."
            )
        }

    updated = current.replace(old_content, new_content, 1)
    target.write_text(updated, encoding="utf-8")
    return {"success": True, "path": path}


def apply_patch(
    diff_or_patch: str | Any,
    workspace: str = ".",
    base_dir: str | None = None,
) -> dict[str, Any]:
    """Apply a unified diff or Patch object to files in workspace."""
    import subprocess

    target_ws = base_dir or workspace
    if hasattr(diff_or_patch, "diff"):
        diff_str = diff_or_patch.diff
    elif hasattr(diff_or_patch, "unified_diff"):
        diff_str = diff_or_patch.unified_diff
    else:
        diff_str = str(diff_or_patch)

    result = subprocess.run(
        ["patch", "-p1"],
        input=diff_str,
        capture_output=True,
        text=True,
        cwd=target_ws,
    )
    if result.returncode != 0:
        return {"error": f"Patch failed: {result.stderr}"}
    return {"success": True, "output": result.stdout}


def search_in_file(path: str, pattern: str, workspace: str = ".") -> dict[str, Any]:
    """Find pattern in file and return matching lines with line numbers."""
    target = _safe_path(path, workspace)
    if not target.exists():
        return {"error": f"File not found: {path}"}
    matches = []
    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        for i, line in enumerate(lines, 1):
            if pattern.lower() in line.lower():
                matches.append({"line": i, "content": line.rstrip()})
    except Exception as e:
        return {"error": str(e)}
    return {"path": path, "pattern": pattern, "matches": matches[:50]}


def get_file_tree(workspace: str = ".", max_depth: int = 3) -> str:
    """Return a compact file tree as a string."""
    lines: list[str] = []

    def _walk(path: Path, depth: int, prefix: str) -> None:
        if depth > max_depth:
            return
        try:
            entries = sorted(path.iterdir(), key=lambda x: (x.is_file(), x.name))
        except PermissionError:
            return
        skip = {"__pycache__", "node_modules", ".git", "venv", ".venv", ".pytest_cache"}
        entries = [e for e in entries if e.name not in skip and not e.name.startswith(".")]
        for i, entry in enumerate(entries):
            connector = "└── " if i == len(entries) - 1 else "├── "
            lines.append(f"{prefix}{connector}{entry.name}")
            if entry.is_dir():
                extension = "    " if i == len(entries) - 1 else "│   "
                _walk(entry, depth + 1, prefix + extension)

    root = Path(workspace)
    lines.append(root.name)
    _walk(root, 1, "")
    return "\n".join(lines)
