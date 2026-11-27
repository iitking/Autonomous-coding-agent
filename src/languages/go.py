"""Go language adapter."""
from __future__ import annotations

from pathlib import Path

from src.languages.base import LanguageAdapter, LanguageConfig

_SKIP_DIRS = {".git", "vendor", "bin"}


class GoAdapter(LanguageAdapter):
    """Adapter for Go projects."""

    config = LanguageConfig(
        name="go",
        extensions=[".go"],
        config_files=["go.mod", "go.sum"],
        test_command="go test ./...",
        install_command="go mod download",
        lint_command="golangci-lint run",
        symbol_regexes=[
            r"^\s*func\s+(?:\([^\)]+\)\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\(",
            r"^\s*type\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+(?:struct|interface)",
        ],
    )

    def detect(self, repo_dir: Path) -> bool:
        for cfg in self.config.config_files:
            if (repo_dir / cfg).exists():
                return True
        try:
            for item in repo_dir.iterdir():
                if item.name in _SKIP_DIRS:
                    continue
                if item.suffix in self.config.extensions:
                    return True
                if item.is_dir():
                    for sub in item.iterdir():
                        if sub.suffix in self.config.extensions:
                            return True
        except Exception:
            pass
        return False

    def get_test_command(self, repo_dir: Path, target_file: str | None = None) -> str:
        if target_file:
            return f"go test -v {target_file}"
        return "go test -v ./..."

    def get_install_command(self, repo_dir: Path) -> str:
        return "go mod download"
