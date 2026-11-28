"""Comprehensive unit tests for the 18. Advanced Features (Stretch Goals)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from evals.auto_eval import AutoEvaluator
from evals.metrics import BenchmarkResults, RunMetrics
from src.agents.reflection import Lesson, _parse_reflection
from src.agents.tdd_writer import _infer_test_path
from src.github_app.trigger import parse_trigger
from src.languages import detect_language, get_adapter
from src.llm.cache import DiskPromptCache
from src.llm.cost_router import CostRouter, ModelTier, TierConfig, estimate_tier
from src.mcp.tools import TOOL_REGISTRY, dispatch_tool
from src.orchestrator.checkpoint import CheckpointManager
from src.orchestrator.parallel import Candidate
from src.orchestrator.state import TaskSpec, TestResult
from src.orchestrator.tree_search import SearchNode
from src.training.collector import AgentTurn, Trajectory, TrajectoryCollector
from src.training.dataset import format_openai_jsonl, format_sharegpt_json


class TestAdvancedFeatures(unittest.TestCase):
    """Test suite covering all 13 advanced features."""

    # 1. Parallel Best-of-N
    def test_candidate_scoring(self) -> None:
        c1 = Candidate(
            index=0,
            patches=[],
            test_result=TestResult(passed=True, output="OK", coverage=100.0),
            reviewer_score=9.0,
        )
        c2 = Candidate(
            index=1,
            patches=[],
            test_result=TestResult(passed=False, output="Fail", coverage=20.0),
            reviewer_score=4.0,
        )
        self.assertGreater(c1.score, c2.score)
        self.assertGreaterEqual(c1.score, 0.9)

    # 2. Tree Search / MCTS
    def test_mcts_search_node(self) -> None:
        root = SearchNode(state={"step": 0})
        self.assertTrue(root.is_leaf())
        self.assertEqual(root.ucb1(), float("inf"))

        child1 = SearchNode(state={"step": 1}, parent=root)
        root.children.append(child1)
        root.visits = 10
        child1.visits = 5
        child1.total_score = 4.0

        self.assertFalse(root.is_leaf())
        self.assertAlmostEqual(child1.average_score, 0.8)
        self.assertGreater(child1.ucb1(), 0.8)

    # 3. Checkpointing & Resumption
    def test_checkpoint_save_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = CheckpointManager(tmpdir)
            self.assertFalse(mgr.exists())

            test_state = {"run_id": "test-123", "current_step": 2, "plan": [{"title": "Step 1"}]}
            mgr.save(test_state, node_name="coder")
            self.assertTrue(mgr.exists())

            loaded = mgr.load()
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["run_id"], "test-123")
            self.assertEqual(loaded["current_step"], 2)

            mgr.delete()
            self.assertFalse(mgr.exists())

    # 4. Self-Reflection
    def test_reflection_parsing_and_formatting(self) -> None:
        raw_text = (
            "FAILURE_SUMMARY: IndexError on empty list input\n"
            "ROOT_CAUSE: Missing bounds check in helper function\n"
            "WHAT_TO_AVOID: Direct indexing without len() guard\n"
            "BETTER_APPROACH: Add if not items: return default guard"
        )
        parsed = _parse_reflection(raw_text)
        self.assertEqual(parsed["failure_summary"], "IndexError on empty list input")
        self.assertEqual(parsed["root_cause"], "Missing bounds check in helper function")

        lesson = Lesson(
            attempt=1,
            failure_summary=parsed["failure_summary"],
            root_cause=parsed["root_cause"],
            what_to_avoid=parsed["what_to_avoid"],
            suggested_approach=parsed["better_approach"],
        )
        prompt_text = lesson.to_prompt_text()
        self.assertIn("Attempt 1", prompt_text)
        self.assertIn("IndexError", prompt_text)

    # 5. TDD Mode
    def test_tdd_test_path_inference(self) -> None:
        task = TaskSpec(
            issue_url="https://github.com/org/repo/issues/10",
            title="Add palindrome validator",
            body="Implement is_palindrome",
        )
        path = _infer_test_path(task, repo_map="")
        self.assertTrue(path.startswith("tests/test_add_palindrome_validator"))
        self.assertTrue(path.endswith("_tdd.py"))

    # 6. Cost Router
    def test_cost_router_tier_selection(self) -> None:
        config = TierConfig(
            cheap_primary="gpt-4o-mini",
            cheap_fallback="haiku",
            mid_primary="gpt-4o",
            mid_fallback="sonnet",
            strong_primary="o3-mini",
            strong_fallback="opus",
        )
        router = CostRouter(config)

        # Cheap task, small tokens
        m1 = router.select_model(task_type="bug_fix", prompt_tokens=1000, retry_count=0)
        self.assertEqual(m1, "gpt-4o-mini")

        # Huge prompt context -> STRONG
        m2 = router.select_model(task_type="bug_fix", prompt_tokens=25000, retry_count=0)
        self.assertEqual(m2, "o3-mini")

        # Security review -> STRONG
        m3 = router.select_model(agent_name="security", prompt_tokens=8000)
        self.assertEqual(m3, "o3-mini")

    # 7. Prompt Caching
    def test_disk_prompt_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = DiskPromptCache(cache_dir=tmpdir, ttl_seconds=60)
            self.assertIsNone(cache.get("static repo map"))

            cache.set("static repo map", "analyzed AST symbols")
            self.assertEqual(cache.get("static repo map"), "analyzed AST symbols")
            self.assertEqual(cache.stats["hits"], 1)

            cache.invalidate("static repo map")
            self.assertIsNone(cache.get("static repo map"))

    # 8. MCP Tools & Dispatcher
    def test_mcp_registry_and_dispatch(self) -> None:
        self.assertIn("read_file", TOOL_REGISTRY)
        self.assertIn("search_code", TOOL_REGISTRY)
        self.assertIn("run_command", TOOL_REGISTRY)

        tool = TOOL_REGISTRY["read_file"]
        schema = tool.to_mcp_schema()
        self.assertEqual(schema["name"], "read_file")
        self.assertIn("properties", schema["inputSchema"])

    # 9. GitHub App Trigger
    def test_github_app_trigger_parsing(self) -> None:
        payload = {
            "action": "created",
            "comment": {
                "body": "Hey @agent fix this bug please",
                "user": {"login": "octocat"},
            },
            "issue": {
                "html_url": "https://github.com/octocat/Hello-World/issues/1347",
                "number": 1347,
            },
            "repository": {
                "html_url": "https://github.com/octocat/Hello-World",
                "full_name": "octocat/Hello-World",
            },
        }
        trigger = parse_trigger(payload, event_type="issue_comment")
        self.assertIsNotNone(trigger)
        self.assertEqual(trigger["command"], "solve")
        self.assertEqual(trigger["commenter"], "octocat")
        self.assertEqual(trigger["issue_number"], 1347)

    # 10. Multi-Language Support
    def test_multi_language_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir)
            # Python project
            (p / "pyproject.toml").write_text("[project]\nname='app'")
            adapter = detect_language(p)
            self.assertEqual(adapter.config.name, "python")
            self.assertIn("pytest", adapter.get_test_command(p))

            # Lookup other adapters
            js = get_adapter("typescript")
            self.assertIsNotNone(js)
            self.assertEqual(js.config.name, "javascript")

            go = get_adapter("go")
            self.assertIsNotNone(go)
            self.assertEqual(go.config.name, "go")

    # 11. Fine-Tuning & Distillation
    def test_distillation_dataset_formatting(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            collector = TrajectoryCollector(tmpdir)
            traj = Trajectory(
                run_id="run-001",
                task_id="task-001",
                repo_url="https://github.com/org/repo",
                issue_title="Bug in math module",
                issue_body="Division by zero crash",
                resolved=True,
                final_diff="diff --git a/math.py b/math.py",
                turns=[
                    AgentTurn(agent_name="planner", prompt="Plan steps", response="1. Add guard"),
                    AgentTurn(agent_name="coder", prompt="Write code", response="if b == 0: return 0"),
                ],
            )
            collector.save_trajectory(traj)
            loaded = collector.list_trajectories(only_resolved=True)
            self.assertEqual(len(loaded), 1)

            openai_out = Path(tmpdir) / "openai.jsonl"
            count = format_openai_jsonl(loaded, openai_out)
            self.assertEqual(count, 1)
            self.assertTrue(openai_out.exists())

    # 12. Auto-Evaluation & Regression Detection
    def test_regression_detection(self) -> None:
        evaluator = AutoEvaluator(regression_threshold=0.10)
        baseline = BenchmarkResults(benchmark_name="nightly", model="gpt-4o")
        baseline.add_run(RunMetrics(task_id="t1", resolved=True, total_cost_usd=0.01))
        baseline.add_run(RunMetrics(task_id="t2", resolved=True, total_cost_usd=0.01))

        current = BenchmarkResults(benchmark_name="nightly", model="gpt-4o")
        current.add_run(RunMetrics(task_id="t1", resolved=True, total_cost_usd=0.01))
        current.add_run(RunMetrics(task_id="t2", resolved=False, total_cost_usd=0.01))

        alerts = evaluator.check_regressions(current, baseline)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].metric_name, "resolve_rate")
        self.assertIn("REGRESSION DETECTED", alerts[0].message)


if __name__ == "__main__":
    unittest.main()
