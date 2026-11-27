"""Checkpoint / resume support for long-running agent tasks.

Serialises ``AgentState`` to disk after every node so that a crashed or
killed run can be resumed from the last good checkpoint rather than
starting from scratch.

Usage
-----
```python
from src.orchestrator.checkpoint import CheckpointManager

mgr = CheckpointManager("/tmp/agent_runs/run-abc123")
mgr.save(state)          # call after every graph node
state = mgr.load()       # call at startup to resume
mgr.delete()             # call after a successful PR
```
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

# Fields that cannot be JSON-serialised are skipped and re-hydrated on load.
_SKIP_FIELDS = frozenset({"_llm_client", "_docker_client", "_embed_model"})


def _serialise(obj: Any) -> Any:
    """Recursively convert Pydantic models / dataclasses → plain dicts."""
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, dict):
        return {k: _serialise(v) for k, v in obj.items() if k not in _SKIP_FIELDS}
    if isinstance(obj, list):
        return [_serialise(i) for i in obj]
    if hasattr(obj, "model_dump"):          # Pydantic v2
        return _serialise(obj.model_dump())
    if hasattr(obj, "dict"):               # Pydantic v1
        return _serialise(obj.dict())
    if hasattr(obj, "__dataclass_fields__"):
        import dataclasses
        return _serialise(dataclasses.asdict(obj))
    return str(obj)                         # fallback


class CheckpointManager:
    """Manages checkpoint files for a single agent run."""

    def __init__(self, run_dir: str | Path) -> None:
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._checkpoint_file = self.run_dir / "checkpoint.json"
        self._meta_file = self.run_dir / "checkpoint_meta.json"

    # ── public API ─────────────────────────────────────────────────────────────

    def save(self, state: dict[str, Any], node_name: str = "unknown") -> None:
        """Persist the current state to disk."""
        payload = {
            "node": node_name,
            "saved_at": time.time(),
            "state": _serialise(state),
        }
        tmp = self._checkpoint_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        tmp.replace(self._checkpoint_file)   # atomic rename

        meta = {
            "run_id": state.get("run_id", "unknown"),
            "node": node_name,
            "saved_at": payload["saved_at"],
            "current_step": state.get("current_step", 0),
            "total_steps": len(state.get("plan", [])),
        }
        self._meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        log.debug("checkpoint.saved", node=node_name, file=str(self._checkpoint_file))

    def load(self) -> dict[str, Any] | None:
        """Load the last checkpoint, or return ``None`` if none exists."""
        if not self._checkpoint_file.exists():
            return None
        try:
            payload = json.loads(self._checkpoint_file.read_text(encoding="utf-8"))
            log.info(
                "checkpoint.loaded",
                node=payload.get("node"),
                saved_at=payload.get("saved_at"),
            )
            return payload["state"]
        except Exception as exc:
            log.error("checkpoint.load_failed", error=str(exc))
            return None

    def exists(self) -> bool:
        return self._checkpoint_file.exists()

    def delete(self) -> None:
        """Remove all checkpoint files for this run (call after PR is opened)."""
        for f in (self._checkpoint_file, self._meta_file):
            f.unlink(missing_ok=True)
        log.info("checkpoint.deleted", run_dir=str(self.run_dir))

    def meta(self) -> dict[str, Any]:
        """Return lightweight metadata without loading the full state."""
        if not self._meta_file.exists():
            return {}
        return json.loads(self._meta_file.read_text(encoding="utf-8"))

    # ── context manager ────────────────────────────────────────────────────────

    def __enter__(self) -> "CheckpointManager":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        pass   # clean-up handled by caller


# ---------------------------------------------------------------------------
# Decorator: auto-checkpoint after every LangGraph node
# ---------------------------------------------------------------------------

def auto_checkpoint(node_fn, run_dir: str | Path):
    """Wrap a LangGraph node function so it saves a checkpoint on success."""

    def wrapper(state: dict[str, Any]) -> dict[str, Any]:
        new_state = node_fn(state)
        try:
            mgr = CheckpointManager(run_dir)
            mgr.save(new_state, node_name=node_fn.__name__)
        except Exception as exc:
            log.warning("auto_checkpoint.save_failed", error=str(exc))
        return new_state

    wrapper.__name__ = node_fn.__name__
    return wrapper


# ---------------------------------------------------------------------------
# CLI helper: list all resumable runs
# ---------------------------------------------------------------------------

def list_resumable_runs(base_dir: str | Path = "/tmp/agent_runs") -> list[dict[str, Any]]:
    """Return metadata for every run that has an active checkpoint."""
    runs: list[dict[str, Any]] = []
    base = Path(base_dir)
    if not base.exists():
        return runs
    for run_dir in sorted(base.iterdir()):
        mgr = CheckpointManager(run_dir)
        if mgr.exists():
            meta = mgr.meta()
            meta["run_dir"] = str(run_dir)
            runs.append(meta)
    return runs
