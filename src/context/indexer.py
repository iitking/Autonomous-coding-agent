"""Code indexer — builds searchable index of a repository."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

logger = get_logger(__name__)

SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".ts", ".java", ".go", ".rs", ".rb",
    ".cpp", ".c", ".h", ".jsx", ".tsx", ".vue", ".cs", ".php", ".kt", ".swift",
}
SKIP_DIRS = {
    "__pycache__", "node_modules", ".git", "venv", ".venv",
    "dist", "build", ".pytest_cache", ".mypy_cache", "htmlcov",
}


def chunk_file(content: str, file_path: str, chunk_size: int = 50) -> list[dict[str, Any]]:
    """Split a file into overlapping chunks of chunk_size lines."""
    lines = content.splitlines()
    chunks = []
    step = max(1, chunk_size - 10)  # 10-line overlap
    for i in range(0, max(1, len(lines)), step):
        chunk_lines = lines[i : i + chunk_size]
        chunks.append(
            {
                "file": file_path,
                "start_line": i + 1,
                "end_line": i + len(chunk_lines),
                "content": "\n".join(chunk_lines),
            }
        )
    return chunks


def index_repository(
    workspace: str,
    output_path: str | None = None,
) -> dict[str, Any]:
    """
    Walk a repository and produce a list of code chunks.

    Returns:
        dict with 'chunks' (list of chunk dicts) and 'stats'
    """
    ws = Path(workspace)
    chunks: list[dict[str, Any]] = []
    files_indexed = 0
    files_skipped = 0

    for fpath in ws.rglob("*"):
        if fpath.is_dir():
            continue
        if any(skip in fpath.parts for skip in SKIP_DIRS):
            continue
        if fpath.suffix not in SUPPORTED_EXTENSIONS:
            files_skipped += 1
            continue
        if fpath.stat().st_size > 500_000:  # skip files > 500 KB
            files_skipped += 1
            continue

        try:
            content = fpath.read_text(encoding="utf-8", errors="replace")
            rel_path = str(fpath.relative_to(ws))
            chunks.extend(chunk_file(content, rel_path))
            files_indexed += 1
        except Exception as e:
            logger.warning("index_file_error", path=str(fpath), error=str(e))

    stats = {
        "files_indexed": files_indexed,
        "files_skipped": files_skipped,
        "total_chunks": len(chunks),
    }
    logger.info("index_complete", **stats)

    if output_path:
        Path(output_path).write_text(
            json.dumps({"chunks": chunks, "stats": stats}, indent=2)
        )

    return {"chunks": chunks, "stats": stats}
