"""Tests for file, shell, search, and git tools."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.tools.file_tools import (
    create_file,
    edit_file,
    get_file_tree,
    list_dir,
    read_file,
    search_in_file,
)
from src.tools.search_tools import search_code


class BaseWorkspaceTestCase(unittest.TestCase):
    """Base test case providing a temporary workspace with sample files."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.temp_dir.name)
        self.workspace = str(self.tmp_path)

        (self.tmp_path / "src").mkdir()
        (self.tmp_path / "tests").mkdir()
        (self.tmp_path / "src" / "main.py").write_text(
            "def hello(name: str) -> str:\n    return f'Hello, {name}!'\n",
            encoding="utf-8",
        )
        (self.tmp_path / "tests" / "test_main.py").write_text(
            "from src.main import hello\n\n"
            "def test_hello():\n"
            "    assert hello('world') == 'Hello, world!'\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()


class TestListDir(BaseWorkspaceTestCase):
    def test_list_root(self) -> None:
        result = list_dir(".", self.workspace)
        self.assertIn("dirs", result)
        self.assertIn("src", result["dirs"])
        self.assertIn("tests", result["dirs"])

    def test_list_src(self) -> None:
        result = list_dir("src", self.workspace)
        names = [f["name"] for f in result["files"]]
        self.assertIn("main.py", names)

    def test_nonexistent(self) -> None:
        result = list_dir("does_not_exist", self.workspace)
        self.assertIn("error", result)

    def test_path_escape_blocked(self) -> None:
        with self.assertRaises(PermissionError):
            list_dir("../../etc", self.workspace)


class TestReadFile(BaseWorkspaceTestCase):
    def test_read_full(self) -> None:
        result = read_file("src/main.py", self.workspace)
        self.assertIn("content", result)
        self.assertIn("hello", result["content"])
        self.assertFalse(result["truncated"])

    def test_read_line_range(self) -> None:
        result = read_file("src/main.py", self.workspace, start_line=1, end_line=1)
        self.assertIn("def hello", result["content"])
        self.assertNotIn("return", result["content"])

    def test_read_nonexistent(self) -> None:
        result = read_file("not_a_file.py", self.workspace)
        self.assertIn("error", result)

    def test_truncation(self) -> None:
        big = "x = 1\n" * 10_000
        Path(self.workspace, "big.py").write_text(big, encoding="utf-8")
        result = read_file("big.py", self.workspace, max_chars=100)
        self.assertTrue(result["truncated"])


class TestCreateAndEditFile(BaseWorkspaceTestCase):
    def test_create_new_file(self) -> None:
        result = create_file("src/new_module.py", "x = 1\n", self.workspace)
        self.assertTrue(result.get("success"))
        self.assertTrue(Path(self.workspace, "src", "new_module.py").exists())

    def test_create_duplicate_fails(self) -> None:
        result = create_file("src/main.py", "content", self.workspace)
        self.assertIn("error", result)

    def test_create_nested_dirs(self) -> None:
        result = create_file("a/b/c/deep.py", "pass\n", self.workspace)
        self.assertTrue(result.get("success"))

    def test_edit_file_success(self) -> None:
        result = edit_file(
            "src/main.py",
            "def hello(name: str) -> str:",
            "def greet(name: str) -> str:",
            self.workspace,
        )
        self.assertTrue(result.get("success"))
        content = Path(self.workspace, "src", "main.py").read_text(encoding="utf-8")
        self.assertIn("def greet", content)
        self.assertNotIn("def hello", content)

    def test_edit_nonexistent_target(self) -> None:
        result = edit_file("src/main.py", "NONEXISTENT_TEXT_XYZ_123", "new", self.workspace)
        self.assertIn("error", result)

    def test_edit_file_not_found(self) -> None:
        result = edit_file("missing.py", "old", "new", self.workspace)
        self.assertIn("error", result)


class TestSearchCode(BaseWorkspaceTestCase):
    def test_search_finds_match(self) -> None:
        result = search_code("def hello", self.workspace)
        self.assertGreater(len(result["matches"]), 0)
        self.assertTrue(any("hello" in m["content"] for m in result["matches"]))

    def test_search_no_match(self) -> None:
        result = search_code("ZXCVBNM_UNIQUE_XYZ_999", self.workspace)
        self.assertEqual(result["matches"], [])

    def test_search_case_insensitive(self) -> None:
        result = search_code("DEF HELLO", self.workspace)
        self.assertGreater(len(result["matches"]), 0)


class TestGetFileTree(BaseWorkspaceTestCase):
    def test_tree_contains_files(self) -> None:
        tree = get_file_tree(self.workspace)
        self.assertIn("src", tree)
        self.assertIn("main.py", tree)

    def test_tree_respects_depth(self) -> None:
        tree = get_file_tree(self.workspace, max_depth=1)
        self.assertIn("src", tree)


class TestSearchInFile(BaseWorkspaceTestCase):
    def test_search_finds_line(self) -> None:
        result = search_in_file("src/main.py", "hello", self.workspace)
        self.assertGreater(len(result["matches"]), 0)
        self.assertEqual(result["matches"][0]["line"], 1)

    def test_search_no_match_in_file(self) -> None:
        result = search_in_file("src/main.py", "ZXCVBNM_NOPE", self.workspace)
        self.assertEqual(result["matches"], [])

    def test_search_missing_file(self) -> None:
        result = search_in_file("missing.py", "x", self.workspace)
        self.assertIn("error", result)


if __name__ == "__main__":
    unittest.main()
