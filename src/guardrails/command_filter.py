"""Command safety filter — block dangerous shell patterns."""
from __future__ import annotations

import re

DENYLIST_PATTERNS: list[str] = [
    r"rm\s+(-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+|\s+-rf\s+|-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+|-[a-zA-Z]*r\s+|-[a-zA-Z]*R\s+)/",
    r"rm\s+--no-preserve-root",
    r":\s*\(\s*\)\s*\{.*\|.*&.*\}.*:",  # fork bomb
    r"(?:curl|wget)\s+.*\|\s*(?:ba)?sh",  # curl/wget piped to sh or bash
    r">/dev/sd[a-z]",
    r"mkfs\.",
    r"dd\s+if=.*of=/dev/",
    r"\bsudo\b",
    r"\bsu\s+-\b",
    r"chmod\s+(?:-[a-zA-Z]+\s+)?(777|a\+rwx|ugo\+rwx)",
    r"iptables\s+--flush",
    r"iptables\s+-F",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bhalt\b",
    r"\bpoweroff\b",
    r"\bkill\s+-9\s+1\b",
]


class CommandFilter:
    """Filter that checks commands against denylist."""

    def __init__(self) -> None:
        self._deny_re = [re.compile(p, re.IGNORECASE) for p in DENYLIST_PATTERNS]

    def check(self, cmd: str) -> str | None:
        """
        Check a command for safety.

        Returns:
            None if safe, otherwise a string describing why it was blocked.
        """
        cmd_stripped = cmd.strip()
        if not cmd_stripped:
            return None
        for pattern in self._deny_re:
            if pattern.search(cmd_stripped):
                return f"Matches blocked pattern: {pattern.pattern}"
        return None
