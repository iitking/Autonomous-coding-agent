"""Tests for orchestrator routing logic."""
from __future__ import annotations

import unittest

from src.orchestrator.router import route_after_test, route_after_review
from src.orchestrator.state import (
    AgentState,
    Budget,
    TaskSpec,
    PlanStep,
    TestResult,
    ReviewReport,
)


def _make_state(**kwargs) -> dict:
    """Build a minimal state dict for routing tests."""
    defaults = {
        "task": TaskSpec(
            issue_url="https://github.com/org/repo/issues/1",
            title="Test issue",
            body="Test body",
            repo_url="https://github.com/org/repo",
        ),
        "plan": [
            PlanStep(id=1, title="Step 1", description="Do step 1"),
            PlanStep(id=2, title="Step 2", description="Do step 2"),
        ],
        "current_step": 0,
        "retry_count": 0,
        "patches": [],
        "test_result": None,
        "review_report": None,
        "security_report": None,
        "pr_url": None,
        "error": None,
        "budget": Budget(),
    }
    defaults.update(kwargs)
    return defaults


class TestRouteAfterTest(unittest.TestCase):
    """Unit tests for route_after_test()."""

    def test_pass_advances_to_next_step(self) -> None:
        """Two steps, on step 0, test passed → pass_next_step."""
        state = _make_state(
            current_step=0,
            test_result=TestResult(passed=True, output="All tests pass", coverage=95.0),
        )
        route = route_after_test(state)
        self.assertEqual(route, "pass_next_step")

    def test_last_step_pass_goes_to_review(self) -> None:
        """Single-step plan on step 0, test passed → pass_done."""
        state = _make_state(
            plan=[PlanStep(id=1, title="Only step", description="Do it")],
            current_step=0,
            test_result=TestResult(passed=True, output="OK", coverage=100.0),
        )
        route = route_after_test(state)
        self.assertEqual(route, "pass_done")

    def test_fail_retry_goes_to_debug(self) -> None:
        """Test failed, retry_count=1 (below threshold) → fail_retry."""
        state = _make_state(
            retry_count=1,
            test_result=TestResult(passed=False, output="FAILED: assertion error"),
        )
        route = route_after_test(state)
        self.assertEqual(route, "fail_retry")

    def test_fail_escalate_after_max_retries(self) -> None:
        """Test failed, retry_count=3 (at/above threshold) → fail_escalate."""
        state = _make_state(
            retry_count=3,
            test_result=TestResult(passed=False, output="FAILED: timeout"),
        )
        route = route_after_test(state)
        self.assertEqual(route, "fail_escalate")

    def test_no_test_result_defaults_to_pass(self) -> None:
        """No test result (skipped) → proceed."""
        state = _make_state(test_result=None)
        route = route_after_test(state)
        self.assertIn(route, {"pass_next_step", "pass_done"})


class TestRouteAfterReview(unittest.TestCase):
    """Unit tests for route_after_review()."""

    def test_approved_high_score_goes_to_open_pr(self) -> None:
        """Review approved with score 9 → approved."""
        state = _make_state(
            review_report=ReviewReport(
                approved=True,
                score=9.0,
                comments=["LGTM"],
                suggested_changes=[],
            )
        )
        route = route_after_review(state)
        self.assertEqual(route, "approved")

    def test_not_approved_requests_changes(self) -> None:
        """Review not approved, score 6 → changes_needed."""
        state = _make_state(
            review_report=ReviewReport(
                approved=False,
                score=6.0,
                comments=["Missing docstrings"],
                suggested_changes=["Add docstrings to public functions"],
            )
        )
        route = route_after_review(state)
        self.assertEqual(route, "changes_needed")

    def test_no_review_report_requests_changes(self) -> None:
        """Missing review report (None) → conservative: changes_needed."""
        state = _make_state(review_report=None)
        route = route_after_review(state)
        self.assertEqual(route, "changes_needed")

    def test_approved_perfect_score(self) -> None:
        """Perfect score 10 → approved."""
        state = _make_state(
            review_report=ReviewReport(
                approved=True,
                score=10.0,
                comments=["Perfect"],
                suggested_changes=[],
            )
        )
        route = route_after_review(state)
        self.assertEqual(route, "approved")


if __name__ == "__main__":
    unittest.main()
