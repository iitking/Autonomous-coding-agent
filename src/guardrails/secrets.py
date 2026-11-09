"""Mask secrets from logs and outputs."""
from __future__ import annotations

import re

SECRET_PATTERNS: list[tuple[str, str]] = [
    (r"sk-ant-[a-zA-Z0-9_\-]{20,}", "sk-ant-***REDACTED***"),
    (r"sk-[a-zA-Z0-9_\-]{20,}", "sk-***REDACTED***"),
    (r"ghp_[a-zA-Z0-9]{20,}", "ghp_***REDACTED***"),
    (r"github_pat_[a-zA-Z0-9_]{50,}", "github_pat_***REDACTED***"),
    (r"xox[baprs]-[0-9A-Za-z\-]{10,60}", "[SLACK_TOKEN_***REDACTED***]"),
    (r"AKIA[0-9A-Z]{16}", "[AWS_KEY_***REDACTED***]"),
    (r"password\s*=\s*['\"][^'\"]+['\"]", "password='***'"),
    (r"api_key\s*=\s*['\"][^'\"]+['\"]", "api_key='***'"),
    (r"secret\s*=\s*['\"][^'\"]+['\"]", "secret='***'"),
]


def mask_secrets(text: str) -> str:
    """Replace known secret patterns with redacted placeholders."""
    if not text:
        return text
    for pattern, replacement in SECRET_PATTERNS:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text
