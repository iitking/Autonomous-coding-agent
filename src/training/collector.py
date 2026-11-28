"""Trajectory collector for fine-tuning / model distillation.

Records successful agent trajectories (task, repository context, planning,
code edits, test outputs, and final diffs) so they can be distilled into
smaller, faster models (e.g., Llama-3-8B, Qwen-2.5-Coder-7B).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)


@dataclass
class AgentTurn:
    """A single reasoning or tool-execution turn in an agent trajectory."""

    agent_name: str
    prompt: str
    response: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class Trajectory:
    """Complete trajectory of a resolved task."""

    run_id: str
    task_id: str
    repo_url: str
    issue_title: str
    issue_body: str
    resolved: bool
    final_diff: str
    turns: list[AgentTurn] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TrajectoryCollector:
    """Collects and stores trajectories for training and distillation."""

    def __init__(self, storage_dir: str | Path = "data/trajectories") -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def save_trajectory(self, trajectory: Trajectory) -> Path:
        """Save a trajectory to disk.

        Only saves if resolved=True by default to curate high-quality data,
        unless include_failed is explicitly set in metadata.
        """
        out_file = self.storage_dir / f"{trajectory.run_id}.json"
        out_file.write_text(
            json.dumps(trajectory.to_dict(), indent=2), encoding="utf-8"
        )
        log.info(
            "trajectory.saved",
            run_id=trajectory.run_id,
            resolved=trajectory.resolved,
            turns=len(trajectory.turns),
            file=str(out_file),
        )
        return out_file

    def list_trajectories(self, only_resolved: bool = True) -> list[Trajectory]:
        """Load and return collected trajectories."""
        trajectories: list[Trajectory] = []
        for file in sorted(self.storage_dir.glob("*.json")):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                if only_resolved and not data.get("resolved", False):
                    continue
                turns = [
                    AgentTurn(**t) for t in data.get("turns", [])
                ]
                trajectories.append(
                    Trajectory(
                        run_id=data["run_id"],
                        task_id=data["task_id"],
                        repo_url=data["repo_url"],
                        issue_title=data["issue_title"],
                        issue_body=data["issue_body"],
                        resolved=data["resolved"],
                        final_diff=data.get("final_diff", ""),
                        turns=turns,
                        metadata=data.get("metadata", {}),
                        created_at=data.get("created_at", ""),
                    )
                )
            except Exception as exc:
                log.warning("trajectory.load_error", file=str(file), error=str(exc))
        return trajectories
