"""Java language adapter."""
from __future__ import annotations

from pathlib import Path

from src.languages.base import LanguageAdapter, LanguageConfig

_SKIP_DIRS = {".git", "target", "build", ".gradle"}


class JavaAdapter(LanguageAdapter):
    """Adapter for Java projects (Maven and Gradle)."""

    config = LanguageConfig(
        name="java",
        extensions=[".java"],
        config_files=["pom.xml", "build.gradle", "build.gradle.kts", "mvnw", "gradlew"],
        test_command="mvn test",
        install_command="mvn compile",
        lint_command="mvn checkstyle:check",
        symbol_regexes=[
            r"^\s*(?:public|protected|private)?\s*(?:static\s+)?(?:class|interface|enum)\s+([a-zA-Z_][a-zA-Z0-9_]*)",
            r"^\s*(?:public|protected|private)?\s*(?:static\s+)?[\w<>\[\]]+\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(",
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
        if (repo_dir / "gradlew").exists():
            base = "./gradlew test"
        elif (repo_dir / "build.gradle").exists() or (repo_dir / "build.gradle.kts").exists():
            base = "gradle test"
        elif (repo_dir / "mvnw").exists():
            base = "./mvnw test"
        else:
            base = "mvn test"

        if target_file:
            class_name = Path(target_file).stem
            return f"{base} -Dtest={class_name}"
        return base

    def get_install_command(self, repo_dir: Path) -> str:
        if (repo_dir / "gradlew").exists():
            return "./gradlew build -x test"
        if (repo_dir / "mvnw").exists():
            return "./mvnw compile"
        if (repo_dir / "pom.xml").exists():
            return "mvn compile"
        return "gradle build -x test"
