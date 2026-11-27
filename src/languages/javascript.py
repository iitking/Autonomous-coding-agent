"""JavaScript / TypeScript language adapter."""
from __future__ import annotations

from pathlib import Path

from src.languages.base import LanguageAdapter, LanguageConfig

_SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".next", ".nuxt"}


class JavaScriptAdapter(LanguageAdapter):
    """Adapter for Node.js, JavaScript, and TypeScript projects."""

    config = LanguageConfig(
        name="javascript",
        extensions=[".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"],
        config_files=["package.json", "tsconfig.json", "yarn.lock", "pnpm-lock.yaml"],
        test_command="npm test",
        install_command="npm install",
        lint_command="npx eslint .",
        symbol_regexes=[
            r"^\s*(?:export\s+)?(?:default\s+)?function\s+([a-zA-Z_$][a-zA-Z0-9_$]*)",
            r"^\s*(?:export\s+)?class\s+([a-zA-Z_$][a-zA-Z0-9_$]*)",
            r"^\s*(?:export\s+)?(?:const|let|var)\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=",
            r"^\s*(?:export\s+)?interface\s+([a-zA-Z_$][a-zA-Z0-9_$]*)",
            r"^\s*(?:export\s+)?type\s+([a-zA-Z_$][a-zA-Z0-9_$]*)\s*=",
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
        # Check package manager preference
        runner = "npm test"
        if (repo_dir / "pnpm-lock.yaml").exists():
            runner = "pnpm test"
        elif (repo_dir / "yarn.lock").exists():
            runner = "yarn test"

        if target_file:
            return f"{runner} -- {target_file}"
        return f"{runner} -- --watchAll=false"

    def get_install_command(self, repo_dir: Path) -> str:
        if (repo_dir / "pnpm-lock.yaml").exists():
            return "pnpm install"
        if (repo_dir / "yarn.lock").exists():
            return "yarn install"
        return "npm install"
