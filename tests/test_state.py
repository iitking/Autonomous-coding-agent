"""Tests for AgentState and related models."""
from __future__ import annotations

import unittest

from src.orchestrator.state import (
    AgentState,
    Budget,
    Patch,
    PlanStep,
    TaskSpec,
    TaskType,
    TestResult,
)


class TestBudget(unittest.TestCase):
    def test_initial_state(self) -> None:
        b = Budget()
        self.assertEqual(b.tokens_remaining, 500_000)
        self.assertEqual(b.cost_remaining, 5.0)
        self.assertFalse(b.is_exhausted)

    def test_tokens_remaining_calculation(self) -> None:
        b = Budget(max_tokens=1000, used_tokens=300)
        self.assertEqual(b.tokens_remaining, 700)

    def test_exhausted_by_tokens(self) -> None:
        b = Budget(max_tokens=100, used_tokens=100)
        self.assertTrue(b.is_exhausted)

    def test_exhausted_by_tokens_overflow(self) -> None:
        b = Budget(max_tokens=100, used_tokens=200)
        self.assertEqual(b.tokens_remaining, 0)
        self.assertTrue(b.is_exhausted)

    def test_exhausted_by_cost(self) -> None:
        b = Budget(max_cost_usd=1.0, used_cost_usd=1.5)
        self.assertTrue(b.is_exhausted)

    def test_not_exhausted(self) -> None:
        b = Budget(max_tokens=1000, used_tokens=500, max_cost_usd=5.0, used_cost_usd=1.0)
        self.assertFalse(b.is_exhausted)


class TestAgentState(unittest.TestCase):
    def test_create_minimal(self) -> None:
        state = AgentState(task="Fix the bug in auth.py")
        self.assertEqual(state.task, "Fix the bug in auth.py")
        self.assertEqual(state.status, "running")
        self.assertEqual(state.retry_count, 0)
        self.assertEqual(state.plan, [])
        self.assertTrue(bool(state.run_id))

    def test_current_plan_step_empty(self) -> None:
        state = AgentState(task="test")
        self.assertIsNone(state.current_plan_step())

    def test_current_plan_step_first(self) -> None:
        state = AgentState(
            task="test",
            plan=[
                PlanStep(id=1, description="Step 1"),
                PlanStep(id=2, description="Step 2"),
            ],
            current_step=0,
        )
        step = state.current_plan_step()
        self.assertIsNotNone(step)
        self.assertEqual(step.id, 1)
        self.assertEqual(step.description, "Step 1")

    def test_current_plan_step_second(self) -> None:
        state = AgentState(
            task="test",
            plan=[PlanStep(id=1, description="s1"), PlanStep(id=2, description="s2")],
            current_step=1,
        )
        step = state.current_plan_step()
        self.assertIsNotNone(step)
        self.assertEqual(step.id, 2)

    def test_current_plan_step_out_of_bounds(self) -> None:
        state = AgentState(
            task="test",
            plan=[PlanStep(id=1, description="s1")],
            current_step=5,
        )
        self.assertIsNone(state.current_plan_step())

    def test_add_error(self) -> None:
        state = AgentState(task="test")
        state.add_error("Something went wrong")
        self.assertEqual(len(state.error_history), 1)
        self.assertEqual(state.retry_count, 1)
        state.add_error("Another error")
        self.assertEqual(len(state.error_history), 2)
        self.assertEqual(state.retry_count, 2)

    def test_last_test_result_empty(self) -> None:
        state = AgentState(task="test")
        self.assertIsNone(state.last_test_result())

    def test_last_test_result(self) -> None:
        state = AgentState(task="test")
        r1 = TestResult(step_id=1, passed=True)
        r2 = TestResult(step_id=2, passed=False)
        state.test_results = [r1, r2]
        self.assertEqual(state.last_test_result(), r2)

    def test_last_patch_empty(self) -> None:
        state = AgentState(task="test")
        self.assertIsNone(state.last_patch())

    def test_last_patch(self) -> None:
        state = AgentState(task="test")
        p1 = Patch(step_id=1, file_path="a.py", diff="diff1")
        p2 = Patch(step_id=2, file_path="b.py", diff="diff2")
        state.patches = [p1, p2]
        self.assertEqual(state.last_patch(), p2)


class TestTaskSpec(unittest.TestCase):
    def test_create_bugfix(self) -> None:
        spec = TaskSpec(
            goal="Fix login bug",
            acceptance_criteria=["Login works with valid credentials"],
            task_type=TaskType.BUGFIX,
        )
        self.assertEqual(spec.task_type, TaskType.BUGFIX)
        self.assertEqual(len(spec.acceptance_criteria), 1)

    def test_default_task_type(self) -> None:
        spec = TaskSpec(goal="Do something")
        self.assertEqual(spec.task_type, TaskType.UNKNOWN)

    def test_all_task_types(self) -> None:
        for t in TaskType:
            spec = TaskSpec(goal="test", task_type=t)
            self.assertEqual(spec.task_type, t)


class TestPlanStep(unittest.TestCase):
    def test_default_status(self) -> None:
        step = PlanStep(id=1, description="Do it")
        self.assertEqual(step.status, "pending")
        self.assertEqual(step.files_to_touch, [])
        self.assertEqual(step.verification, "")

    def test_with_files(self) -> None:
        step = PlanStep(id=2, description="Edit files", files_to_touch=["a.py", "b.py"])
        self.assertEqual(len(step.files_to_touch), 2)


if __name__ == "__main__":
    unittest.main()
