"""Python language adapter."""
from __future__ import annotations

from pathlib import Path

from src.languages.base import LanguageAdapter, LanguageConfig

_SKIP_DIRS = {"__pycache__", ".git", "venv", ".venv", "build", "dist", ".pytest_cache"}


class PythonAdapter(LanguageAdapter):
    """Adapter for Python projects."""

    config = LanguageConfig(
        name="python",
        extensions=[".py", ".pyi"],
        config_files=["pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Pipfile"],
        test_command="pytest",
        install_command="pip install -e . || pip install -r requirements.txt",
        lint_command="ruff check .",
        symbol_regexes=[
            r"^\s*def\s+([a-zA-Z_][a-zA-Z0-9_]*)",
            r"^\s*class\s+([a-zA-Z_][a-zA-Z0-9_]*)",
            r"^\s*async\s+def\s+([a-zA-Z_][a-zA-Z0-9_]*)",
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
            return f"pytest {target_file} -v"
        return "pytest -v"

    def get_install_command(self, repo_dir: Path) -> str:
        if (repo_dir / "pyproject.toml").exists():
            return "pip install -e '.[dev]'"
        if (repo_dir / "requirements.txt").exists():
            return "pip install -r requirements.txt"
        return "pip install pytest"
