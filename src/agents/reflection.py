"""Self-Reflection agent (Reflexion pattern).

After a failed attempt the agent writes a structured "lesson learned" note.
That note is prepended to the next attempt's context, steering the LLM away
from the same mistake.

Reference: Shinn et al. (2023) — *Reflexion: Language Agents with Verbal
Reinforcement Learning* — https://arxiv.org/abs/2303.11366
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Lesson:
    """One lesson learned from a failed attempt."""

    attempt: int
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    failure_summary: str = ""
    root_cause: str = ""
    what_to_avoid: str = ""
    suggested_approach: str = ""

    def to_prompt_text(self) -> str:
        """Format as a block suitable for injection into a system prompt."""
        return (
            f"### Lesson from Attempt {self.attempt} ({self.timestamp[:10]})\n"
            f"**Failure**: {self.failure_summary}\n"
            f"**Root cause**: {self.root_cause}\n"
            f"**Avoid**: {self.what_to_avoid}\n"
            f"**Better approach**: {self.suggested_approach}\n"
        )


# ---------------------------------------------------------------------------
# Reflection agent
# ---------------------------------------------------------------------------

_REFLECT_SYSTEM = """\
You are a self-reflection engine for an autonomous coding agent.
You will receive:
1. The original task description.
2. The code diff that was attempted.
3. The test failure output.

Your job is to produce a SHORT structured reflection with these exact fields:
FAILURE_SUMMARY: <one sentence>
ROOT_CAUSE: <one sentence>
WHAT_TO_AVOID: <one sentence>
BETTER_APPROACH: <one sentence>

Be specific and actionable. Do NOT repeat the full error — just the insight.
"""

_REFLECT_USER_TEMPLATE = """\
## Task
{task_description}

## Attempted diff
```diff
{diff}
```

## Test failure output
```
{test_output}
```

Write the structured reflection now.
"""


def _parse_reflection(text: str) -> dict[str, str]:
    """Parse the LLM's reflection output into a dict."""
    result: dict[str, str] = {
        "failure_summary": "",
        "root_cause": "",
        "what_to_avoid": "",
        "better_approach": "",
    }
    key_map = {
        "FAILURE_SUMMARY": "failure_summary",
        "ROOT_CAUSE": "root_cause",
        "WHAT_TO_AVOID": "what_to_avoid",
        "BETTER_APPROACH": "better_approach",
    }
    for line in text.splitlines():
        for prefix, key in key_map.items():
            if line.startswith(f"{prefix}:"):
                result[key] = line[len(prefix) + 1:].strip()
    return result


def reflect(state: dict[str, Any]) -> dict[str, Any]:
    """LangGraph node: generate a Lesson from the most recent failure.

    Reads ``state["test_result"]`` and ``state["patches"]``.
    Writes ``state["lessons"]`` (list of Lesson) and
    ``state["reflection_context"]`` (formatted prompt injection string).
    """
    from src.llm.client import get_llm_client

    test_result = state.get("test_result")
    patches = state.get("patches", [])
    task = state.get("task")
    retry_count = state.get("retry_count", 0)

    if test_result is None or test_result.passed:
        # Nothing to reflect on
        return state

    # Build diff text from patches
    diff_text = "\n".join(
        getattr(p, "unified_diff", getattr(p, "content", str(p)))
        for p in patches
    ) or "(no diff recorded)"

    task_desc = ""
    if task is not None:
        task_desc = f"{getattr(task, 'title', '')} — {getattr(task, 'body', '')}"

    user_msg = _REFLECT_USER_TEMPLATE.format(
        task_description=task_desc[:2000],
        diff=diff_text[:3000],
        test_output=(test_result.output or "")[:2000],
    )

    llm = get_llm_client()
    try:
        response = llm.complete(
            system=_REFLECT_SYSTEM,
            user=user_msg,
            temperature=0.3,
            max_tokens=512,
        )
        parsed = _parse_reflection(response)
    except Exception as exc:
        log.warning("reflection.llm_failed", error=str(exc))
        parsed = {
            "failure_summary": "Tests failed — see output",
            "root_cause": "Unknown",
            "what_to_avoid": "Same approach",
            "better_approach": "Re-read requirements carefully",
        }

    lesson = Lesson(
        attempt=retry_count,
        failure_summary=parsed["failure_summary"],
        root_cause=parsed["root_cause"],
        what_to_avoid=parsed["what_to_avoid"],
        suggested_approach=parsed["better_approach"],
    )

    lessons: list[Lesson] = list(state.get("lessons", []))
    lessons.append(lesson)

    # Build a compact multi-lesson context block (last 3 max)
    recent = lessons[-3:]
    reflection_context = (
        "## Self-Reflection: Lessons from Previous Attempts\n\n"
        + "\n\n".join(l.to_prompt_text() for l in recent)
    )

    log.info(
        "reflection.done",
        attempt=retry_count,
        summary=lesson.failure_summary[:80],
    )

    new_state = dict(state)
    new_state["lessons"] = lessons
    new_state["reflection_context"] = reflection_context
    return new_state
