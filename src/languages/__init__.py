"""Multi-language support package for Autonomous Coding Agent."""
from src.languages.base import LanguageAdapter, LanguageConfig
from src.languages.go import GoAdapter
from src.languages.java import JavaAdapter
from src.languages.javascript import JavaScriptAdapter
from src.languages.python import PythonAdapter
from src.languages.registry import ADAPTERS, detect_language, get_adapter

__all__ = [
    "LanguageAdapter",
    "LanguageConfig",
    "PythonAdapter",
    "JavaScriptAdapter",
    "JavaAdapter",
    "GoAdapter",
    "detect_language",
    "get_adapter",
    "ADAPTERS",
]
