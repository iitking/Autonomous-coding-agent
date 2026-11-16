"""Code search tools — keyword + semantic search."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any


def search_code(
    query: str,
    workspace: str = ".",
    file_pattern: str = "*",
    max_results: int = 20,
) -> dict[str, Any]:
    """Search for code using ripgrep with Python fallback."""
    matches: list[dict[str, Any]] = []

    # Try ripgrep first
    try:
        cmd = ["rg", "--json", "-i", "-n", "--max-count=5", query, workspace]
        if file_pattern != "*":
            cmd.extend(["--glob", file_pattern])
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if result.returncode in (0, 1):
            import json

            for line in result.stdout.splitlines():
                try:
                    obj = json.loads(line)
                    if obj.get("type") == "match":
                        data = obj["data"]
                        matches.append(
                            {
                                "file": data["path"]["text"],
                                "line": data["line_number"],
                                "content": data["lines"]["text"].rstrip(),
                            }
                        )
                        if len(matches) >= max_results:
                            break
                except Exception:
                    continue
            if matches:
                return {"query": query, "matches": matches}
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Fallback: Python grep
    ws = Path(workspace)
    extensions = {".py", ".js", ".ts", ".java", ".go", ".rs", ".rb", ".cpp", ".c", ".h"}
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    skip_dirs = {"__pycache__", "node_modules", ".git", "venv", ".venv"}

    for fpath in ws.rglob("*"):
        if fpath.suffix not in extensions:
            continue
        if any(p in skip_dirs for p in fpath.parts):
            continue
        try:
            lines = fpath.read_text(encoding="utf-8", errors="replace").splitlines()
            for i, line in enumerate(lines, 1):
                if pattern.search(line):
                    matches.append(
                        {
                            "file": str(fpath.relative_to(ws)),
                            "line": i,
                            "content": line.rstrip(),
                        }
                    )
                    if len(matches) >= max_results:
                        break
        except Exception:
            continue
        if len(matches) >= max_results:
            break

    return {"query": query, "matches": matches}


def find_symbol(name: str, workspace: str = ".", language: str = "python") -> dict[str, Any]:
    """Find where a function/class/symbol is defined."""
    patterns: dict[str, list[str]] = {
        "python": [f"def {name}", f"class {name}"],
        "javascript": [f"function {name}", f"const {name}", f"class {name}"],
        "typescript": [f"function {name}", f"const {name}", f"class {name}", f"interface {name}"],
        "java": [f"class {name}", f"interface {name}", f"void {name}"],
    }
    search_patterns = patterns.get(language, [name])
    results: list[dict[str, Any]] = []
    for pat in search_patterns:
        r = search_code(pat, workspace=workspace)
        results.extend(r.get("matches", []))

    seen: set[tuple[str, int]] = set()
    unique = []
    for m in results:
        key = (m["file"], m["line"])
        if key not in seen:
            seen.add(key)
            unique.append(m)

    return {"symbol": name, "definitions": unique[:10]}
