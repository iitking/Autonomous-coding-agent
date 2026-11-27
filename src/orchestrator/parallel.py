"""Parallel Best-of-N agent: run N solutions concurrently, pick the best.

Strategy
--------
1. Spawn *n_candidates* concurrent ``code_step`` coroutines, each with a
   slightly different temperature / system prompt variant.
2. Apply all patches to **independent** copies of the working directory.
3. Run the test suite in each copy (via DockerSandbox or subprocess).
4. Score each candidate: ``test_pass_rate * 0.6 + reviewer_score * 0.4``.
5. Return the winning patches and test result.
"""
from __future__ import annotations

import asyncio
import copy
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.orchestrator.state import AgentState, Patch, TestResult
from src.utils.logging import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Candidate:
    """One parallel candidate solution."""

    index: int
    patches: list[Patch]
    test_result: TestResult | None = None
    reviewer_score: float = 0.0
    work_dir: str = ""

    @property
    def score(self) -> float:
        """Combined score: 60 % test pass-rate + 40 % reviewer rating."""
        test_score = 0.0
        if self.test_result is not None:
            test_score = 1.0 if self.test_result.passed else 0.0
            if self.test_result.coverage is not None:
                test_score = (test_score + self.test_result.coverage / 100.0) / 2.0
        return test_score * 0.6 + (self.reviewer_score / 10.0) * 0.4


# ---------------------------------------------------------------------------
# Core runner
# ---------------------------------------------------------------------------

async def _run_candidate(
    index: int,
    state: dict[str, Any],
    work_dir: str,
    temperature: float,
) -> Candidate:
    """Generate and test one candidate solution (async)."""
    from src.agents.coder import code_step
    from src.agents.reviewer import review
    from src.agents.tester import run_tests
    from src.tools.file_tools import apply_patch

    candidate_state = copy.deepcopy(state)
    candidate_state["_work_dir"] = work_dir
    candidate_state["_llm_temperature"] = temperature

    log.info("parallel_candidate.start", index=index, temperature=temperature)

    # 1. Generate code patches
    candidate_state = code_step(candidate_state)
    patches: list[Patch] = candidate_state.get("patches", [])

    # 2. Apply patches in the isolated work dir
    for patch in patches:
        try:
            apply_patch(patch, base_dir=work_dir)
        except Exception as exc:
            log.warning("parallel_candidate.patch_failed", index=index, error=str(exc))

    # 3. Run tests
    candidate_state = run_tests(candidate_state)
    test_result: TestResult | None = candidate_state.get("test_result")

    # 4. Quick review for scoring
    reviewer_score = 0.0
    try:
        candidate_state = review(candidate_state)
        report = candidate_state.get("review_report")
        if report is not None:
            reviewer_score = float(report.score)
    except Exception:
        reviewer_score = 5.0  # neutral default

    candidate = Candidate(
        index=index,
        patches=patches,
        test_result=test_result,
        reviewer_score=reviewer_score,
        work_dir=work_dir,
    )
    log.info(
        "parallel_candidate.done",
        index=index,
        score=round(candidate.score, 3),
        passed=test_result.passed if test_result else None,
    )
    return candidate


async def run_best_of_n(
    state: dict[str, Any],
    n_candidates: int = 3,
    base_dir: str | None = None,
) -> dict[str, Any]:
    """Run *n_candidates* solutions in parallel and merge the best into *state*.

    Parameters
    ----------
    state:
        Current agent state dict.
    n_candidates:
        How many parallel candidates to generate (default 3).
    base_dir:
        Root directory of the cloned repo.  If ``None``, uses
        ``state["_work_dir"]`` or a fresh tempdir.

    Returns
    -------
    Updated state dict with the winning candidate's patches and test_result.
    """
    if base_dir is None:
        base_dir = state.get("_work_dir", ".")

    # Create N isolated copies of the working directory
    temp_roots: list[str] = []
    for i in range(n_candidates):
        tmp = tempfile.mkdtemp(prefix=f"agent_candidate_{i}_")
        shutil.copytree(base_dir, tmp, dirs_exist_ok=True)
        temp_roots.append(tmp)

    temperatures = [0.2 + i * 0.3 for i in range(n_candidates)]  # e.g. 0.2, 0.5, 0.8

    try:
        tasks = [
            _run_candidate(i, state, temp_roots[i], temperatures[i])
            for i in range(n_candidates)
        ]
        candidates: list[Candidate] = await asyncio.gather(*tasks, return_exceptions=False)

        # Pick the best
        best = max(candidates, key=lambda c: c.score)
        log.info(
            "parallel.best_selected",
            index=best.index,
            score=round(best.score, 3),
            reviewer_score=best.reviewer_score,
        )

        # Copy winning patches back into the main work dir
        if best.work_dir and best.work_dir != base_dir:
            shutil.copytree(best.work_dir, base_dir, dirs_exist_ok=True)

        new_state = dict(state)
        new_state["patches"] = best.patches
        new_state["test_result"] = best.test_result
        new_state["_best_of_n_scores"] = [
            {"index": c.index, "score": round(c.score, 3)} for c in candidates
        ]
        return new_state

    finally:
        for d in temp_roots:
            shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------------------
# Synchronous wrapper (for use inside LangGraph nodes)
# ---------------------------------------------------------------------------

def best_of_n_node(state: dict[str, Any]) -> dict[str, Any]:
    """LangGraph-compatible synchronous node that runs Best-of-N."""
    n = state.get("_best_of_n_count", 3)
    return asyncio.run(run_best_of_n(state, n_candidates=n))
