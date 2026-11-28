"""Evaluation metrics for benchmarking the autonomous coding agent."""
from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class RunMetrics:
    """Metrics captured from a single agent run."""

    task_id: str
    """Unique identifier of the benchmark task."""

    resolved: bool
    """Whether the agent produced a correct solution (passed all tests)."""

    total_tokens: int = 0
    """Total LLM tokens consumed across all agents in this run."""

    total_cost_usd: float = 0.0
    """Estimated USD cost of the run."""

    wall_time_seconds: float = 0.0
    """End-to-end wall-clock time for the run."""

    llm_calls: int = 0
    """Number of individual LLM API calls made."""

    tool_calls: int = 0
    """Number of tool invocations (file edits, shell commands, …)."""

    retry_count: int = 0
    """How many test/debug retry loops occurred."""

    plan_steps: int = 0
    """Number of steps in the generated plan."""

    test_coverage: float | None = None
    """Final test coverage percentage, if captured."""

    pr_url: str | None = None
    """URL of the opened Pull Request, if any."""

    error: str | None = None
    """Error message if the run failed fatally."""

    metadata: dict[str, Any] = field(default_factory=dict)
    """Arbitrary extra metadata (model name, task tags, …)."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "resolved": self.resolved,
            "total_tokens": self.total_tokens,
            "total_cost_usd": self.total_cost_usd,
            "wall_time_seconds": self.wall_time_seconds,
            "llm_calls": self.llm_calls,
            "tool_calls": self.tool_calls,
            "retry_count": self.retry_count,
            "plan_steps": self.plan_steps,
            "test_coverage": self.test_coverage,
            "pr_url": self.pr_url,
            "error": self.error,
            "metadata": self.metadata,
        }


@dataclass
class BenchmarkResults:
    """Aggregated results across many runs."""

    benchmark_name: str
    model: str
    runs: list[RunMetrics] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # ── mutations ──────────────────────────────────────────────────────────────

    def add_run(self, run: RunMetrics) -> None:
        """Add a completed run to the results."""
        self.runs.append(run)

    # ── computed properties ────────────────────────────────────────────────────

    @property
    def resolve_rate(self) -> float:
        """Fraction of tasks resolved (0.0 – 1.0). Returns 0 if no runs."""
        if not self.runs:
            return 0.0
        return sum(1 for r in self.runs if r.resolved) / len(self.runs)

    @property
    def mean_tokens(self) -> float:
        """Mean total tokens across runs."""
        if not self.runs:
            return 0.0
        return statistics.mean(r.total_tokens for r in self.runs)

    @property
    def mean_cost_usd(self) -> float:
        """Mean USD cost across runs."""
        if not self.runs:
            return 0.0
        return statistics.mean(r.total_cost_usd for r in self.runs)

    @property
    def mean_wall_time(self) -> float:
        """Mean wall-clock time (seconds) across runs."""
        if not self.runs:
            return 0.0
        return statistics.mean(r.wall_time_seconds for r in self.runs)

    @property
    def total_cost_usd(self) -> float:
        """Sum of USD cost across all runs."""
        return sum(r.total_cost_usd for r in self.runs)

    # ── serialisation ──────────────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        return {
            "benchmark_name": self.benchmark_name,
            "model": self.model,
            "created_at": self.created_at,
            "summary": {
                "total_runs": len(self.runs),
                "resolved": sum(1 for r in self.runs if r.resolved),
                "resolve_rate": round(self.resolve_rate, 4),
                "mean_tokens": round(self.mean_tokens, 1),
                "mean_cost_usd": round(self.mean_cost_usd, 6),
                "total_cost_usd": round(self.total_cost_usd, 4),
                "mean_wall_time_seconds": round(self.mean_wall_time, 2),
            },
            "runs": [r.to_dict() for r in self.runs],
        }

    def save(self, path: str | Path) -> Path:
        """Save results as JSON.  Returns the path written."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return out

    @classmethod
    def load(cls, path: str | Path) -> "BenchmarkResults":
        """Load results from a JSON file previously written by :meth:`save`."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        obj = cls(benchmark_name=data["benchmark_name"], model=data["model"])
        obj.created_at = data.get("created_at", obj.created_at)
        for rd in data.get("runs", []):
            obj.runs.append(
                RunMetrics(
                    task_id=rd["task_id"],
                    resolved=rd["resolved"],
                    total_tokens=rd.get("total_tokens", 0),
                    total_cost_usd=rd.get("total_cost_usd", 0.0),
                    wall_time_seconds=rd.get("wall_time_seconds", 0.0),
                    llm_calls=rd.get("llm_calls", 0),
                    tool_calls=rd.get("tool_calls", 0),
                    retry_count=rd.get("retry_count", 0),
                    plan_steps=rd.get("plan_steps", 0),
                    test_coverage=rd.get("test_coverage"),
                    pr_url=rd.get("pr_url"),
                    error=rd.get("error"),
                    metadata=rd.get("metadata", {}),
                )
            )
        return obj

    # ── display ────────────────────────────────────────────────────────────────

    def print_summary(self) -> None:
        """Print a human-readable benchmark summary to stdout."""
        d = self.to_dict()["summary"]
        sep = "─" * 50
        print(sep)
        print(f"  Benchmark : {self.benchmark_name}")
        print(f"  Model     : {self.model}")
        print(f"  Runs      : {d['total_runs']}  (resolved {d['resolved']})")
        print(f"  Resolve % : {d['resolve_rate'] * 100:.1f}%")
        print(f"  Avg tokens: {d['mean_tokens']:,.0f}")
        print(f"  Avg cost  : ${d['mean_cost_usd']:.4f}")
        print(f"  Total cost: ${d['total_cost_usd']:.4f}")
        print(f"  Avg time  : {d['mean_wall_time_seconds']:.1f}s")
        print(sep)
        for run in self.runs:
            status = "✅" if run.resolved else "❌"
            print(
                f"  {status} {run.task_id:<30} "
                f"tokens={run.total_tokens:>6}  "
                f"cost=${run.total_cost_usd:.4f}  "
                f"time={run.wall_time_seconds:.1f}s"
            )
        print(sep)
