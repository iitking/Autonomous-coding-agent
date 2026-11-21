"""Repo map generator — compact signature-level summary (Aider-style)."""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

logger = get_logger(__name__)

_SKIP_DIRS = {"__pycache__", "node_modules", ".git", "venv", ".venv", "dist", "build"}


def _extract_python_symbols(content: str, file_path: str) -> list[dict[str, Any]]:
    """Extract top-level functions and classes from Python source."""
    symbols: list[dict[str, Any]] = []
    try:
        tree = ast.parse(content)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.col_offset == 0:  # top-level only
                    args = [a.arg for a in node.args.args]
                    symbols.append(
                        {
                            "type": "function",
                            "name": node.name,
                            "line": node.lineno,
                            "args": args,
                            "file": file_path,
                        }
                    )
            elif isinstance(node, ast.ClassDef):
                if node.col_offset == 0:
                    methods = [
                        n.name
                        for n in ast.walk(node)
                        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and n.col_offset == 4
                    ]
                    symbols.append(
                        {
                            "type": "class",
                            "name": node.name,
                            "line": node.lineno,
                            "methods": methods[:10],
                            "file": file_path,
                        }
                    )
    except SyntaxError:
        pass
    return symbols


def build_repo_map(workspace: str, max_files: int = 50) -> str:
    """
    Build a compact repo map as a text string.

    Returns:
        Multi-line string with file paths and their top-level symbol signatures.
    """
    ws = Path(workspace)
    lines: list[str] = []
    file_count = 0

    for fpath in sorted(ws.rglob("*.py")):
        if any(d in fpath.parts for d in _SKIP_DIRS):
            continue
        if file_count >= max_files:
            break
        rel = str(fpath.relative_to(ws))
        try:
            content = fpath.read_text(encoding="utf-8", errors="replace")
            symbols = _extract_python_symbols(content, rel)
        except Exception:
            symbols = []

        if symbols:
            lines.append(f"\n{rel}:")
            for sym in symbols:
                if sym["type"] == "function":
                    lines.append(f"  def {sym['name']}({', '.join(sym['args'][:5])})")
                elif sym["type"] == "class":
                    methods_str = ", ".join(sym["methods"][:5])
                    lines.append(f"  class {sym['name']} [{methods_str}]")
        file_count += 1

    return "\n".join(lines) if lines else "(empty repo)"
