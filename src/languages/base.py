"""Multi-language support for Autonomous Coding Agent.

Provides language-specific configurations and adapters for:
- Python (pytest, unittest, ruff, black)
- JavaScript / TypeScript (jest, vitest, npm/yarn/pnpm, eslint)
- Java (Maven, Gradle, JUnit)
- Go (go test, go build, golangci-lint)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass
class LanguageConfig:
    """Configuration and commands for a supported language."""

    name: str
    extensions: list[str]
    config_files: list[str]
    test_command: str
    install_command: str
    lint_command: str
    symbol_regexes: list[str] = field(default_factory=list)


@runtime_checkable
class LanguageAdapter(Protocol):
    """Protocol that each language handler implements."""

    config: LanguageConfig

    def detect(self, repo_dir: Path) -> bool:
        """Return True if this language is detected in repo_dir."""
        ...

    def get_test_command(self, repo_dir: Path, target_file: str | None = None) -> str:
        """Return the appropriate test execution command."""
        ...

    def get_install_command(self, repo_dir: Path) -> str:
        """Return dependency installation command."""
        ...
