"""Dataset formatting and exporters for fine-tuning.

Supports:
- OpenAI Fine-Tuning JSONL (messages format)
- ShareGPT format (conversations)
- ChatML format for Hugging Face Transformers / Unsloth
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.training.collector import Trajectory


def format_openai_jsonl(trajectories: list[Trajectory], output_path: str | Path) -> int:
    """Format trajectories as OpenAI fine-tuning JSONL.

    Each line: {"messages": [{"role": "system", ...}, {"role": "user", ...}, {"role": "assistant", ...}]}
    Returns count of samples written.
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with out.open("w", encoding="utf-8") as f:
        for traj in trajectories:
            if not traj.resolved:
                continue

            system_msg = (
                "You are an expert autonomous software engineer. "
                "Analyze repository issues, navigate code, formulate plans, write diffs, and resolve bugs."
            )
            messages: list[dict[str, str]] = [{"role": "system", "content": system_msg}]

            # Initial user prompt with the issue description
            initial_prompt = (
                f"Repository: {traj.repo_url}\n"
                f"Issue: {traj.issue_title}\n\n"
                f"{traj.issue_body}"
            )
            messages.append({"role": "user", "content": initial_prompt})

            # Assistant turns
            for turn in traj.turns:
                if turn.prompt and turn.prompt != initial_prompt:
                    messages.append({"role": "user", "content": turn.prompt})
                messages.append({"role": "assistant", "content": turn.response})

            if len(messages) >= 3:
                f.write(json.dumps({"messages": messages}) + "\n")
                count += 1

    return count


def format_sharegpt_json(trajectories: list[Trajectory], output_path: str | Path) -> int:
    """Format trajectories in ShareGPT format for Axolotl / LLaMA-Factory / Unsloth."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    dataset: list[dict[str, Any]] = []

    for traj in trajectories:
        if not traj.resolved:
            continue

        conversations: list[dict[str, str]] = []
        initial_prompt = (
            f"Repository: {traj.repo_url}\n"
            f"Issue: {traj.issue_title}\n\n"
            f"{traj.issue_body}"
        )
        conversations.append({"from": "human", "value": initial_prompt})

        for turn in traj.turns:
            if turn.prompt and turn.prompt != initial_prompt:
                conversations.append({"from": "human", "value": turn.prompt})
            conversations.append({"from": "gpt", "value": turn.response})

        if len(conversations) >= 2:
            dataset.append({
                "id": traj.run_id,
                "conversations": conversations,
            })

    out.write_text(json.dumps(dataset, indent=2), encoding="utf-8")
    return len(dataset)
