"""Episodic memory — stores past task → fix → outcome for retrieval."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

logger = get_logger(__name__)


class EpisodicMemory:
    """
    Simple file-based episodic memory store.

    In production this would be replaced with a vector DB (Qdrant/Chroma)
    for semantic similarity search over past task outcomes.
    """

    def __init__(self, store_path: str = ".agent_memory/episodes.jsonl") -> None:
        self.store_path = Path(store_path)
        self.store_path.parent.mkdir(parents=True, exist_ok=True)

    def save(self, run_id: str, task: str, outcome: str, patch_summary: str) -> None:
        """Save a completed task outcome to episodic memory."""
        episode = {
            "run_id": run_id,
            "task": task,
            "outcome": outcome,
            "patch_summary": patch_summary,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self.store_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(episode) + "\n")
        logger.info("memory_saved", run_id=run_id, outcome=outcome)

    def retrieve_similar(self, task: str, max_results: int = 3) -> list[dict[str, Any]]:
        """
        Retrieve similar past episodes (keyword overlap scoring for now).

        TODO: Replace with vector similarity search using sentence-transformers + Qdrant.
        """
        if not self.store_path.exists():
            return []

        episodes: list[dict[str, Any]] = []
        with self.store_path.open(encoding="utf-8") as f:
            for line in f:
                try:
                    episodes.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        task_words = set(task.lower().split())
        scored: list[tuple[int, dict[str, Any]]] = []
        for ep in episodes:
            ep_words = set(ep.get("task", "").lower().split())
            overlap = len(task_words & ep_words)
            if overlap > 0:
                scored.append((overlap, ep))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [ep for _, ep in scored[:max_results]]
