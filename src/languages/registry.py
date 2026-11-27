"""Language registry and detector."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

from src.languages.base import LanguageAdapter
from src.languages.go import GoAdapter
from src.languages.java import JavaAdapter
from src.languages.javascript import JavaScriptAdapter
from src.languages.python import PythonAdapter

ADAPTERS: list[LanguageAdapter] = [
    PythonAdapter(),
    JavaScriptAdapter(),
    JavaAdapter(),
    GoAdapter(),
]


def detect_language(repo_dir: str | Path) -> LanguageAdapter:
    """Detect the primary programming language of a repository.

    Defaults to PythonAdapter if no other language unambiguously matches.
    """
    path = Path(repo_dir)
    for adapter in ADAPTERS:
        try:
            if adapter.detect(path):
                return adapter
        except Exception:
            continue
    # Default fallback
    return ADAPTERS[0]


def get_adapter(name: str) -> LanguageAdapter | None:
    """Lookup an adapter by language name."""
    name = name.lower().strip()
    for adapter in ADAPTERS:
        if adapter.config.name == name or (name in ["js", "ts", "typescript", "node"] and adapter.config.name == "javascript"):
            return adapter
    return None
