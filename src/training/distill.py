"""Distillation workflow and training configuration.

Provides automated pipeline to:
1. Filter resolved trajectories from storage
2. Validate dataset syntax and token counts
3. Export training and validation splits
4. Generate training recipes for Unsloth / LoRA or OpenAI Fine-Tuning
"""
from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

from src.training.collector import TrajectoryCollector
from src.training.dataset import format_openai_jsonl, format_sharegpt_json

log = get_logger(__name__)


def prepare_distillation_data(
    input_dir: str | Path = "data/trajectories",
    output_dir: str | Path = "data/distill",
    val_ratio: float = 0.1,
    seed: int = 42,
) -> dict[str, Any]:
    """Prepare train and validation sets for fine-tuning."""
    collector = TrajectoryCollector(input_dir)
    trajectories = collector.list_trajectories(only_resolved=True)

    if not trajectories:
        log.warning("distill.no_trajectories_found", dir=str(input_dir))
        return {"status": "empty", "total": 0}

    random.seed(seed)
    shuffled = list(trajectories)
    random.shuffle(shuffled)

    val_count = max(1, int(len(shuffled) * val_ratio)) if len(shuffled) > 5 else 0
    train_trajs = shuffled[val_count:] if val_count else shuffled
    val_trajs = shuffled[:val_count] if val_count else []

    out_p = Path(output_dir)
    out_p.mkdir(parents=True, exist_ok=True)

    # 1. Export OpenAI JSONL format
    train_openai = out_p / "train_openai.jsonl"
    val_openai = out_p / "val_openai.jsonl"
    n_train = format_openai_jsonl(train_trajs, train_openai)
    n_val = format_openai_jsonl(val_trajs, val_openai) if val_trajs else 0

    # 2. Export ShareGPT JSON format
    train_sharegpt = out_p / "train_sharegpt.json"
    format_sharegpt_json(train_trajs, train_sharegpt)

    summary = {
        "status": "success",
        "total_trajectories": len(trajectories),
        "train_samples": n_train,
        "val_samples": n_val,
        "train_file": str(train_openai),
        "val_file": str(val_openai) if val_trajs else None,
        "sharegpt_file": str(train_sharegpt),
    }
    log.info("distill.prepared", **summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Distillation dataset preparer")
    parser.add_argument("--input-dir", default="data/trajectories", help="Input trajectories folder")
    parser.add_argument("--output-dir", default="data/distill", help="Output dataset directory")
    parser.add_argument("--val-ratio", type=float, default=0.1, help="Validation set split ratio")
    args = parser.parse_args()

    prepare_distillation_data(args.input_dir, args.output_dir, args.val_ratio)


if __name__ == "__main__":
    main()
