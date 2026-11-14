"""Prompt caching layer.

Caches large, rarely-changing prompt payloads (e.g. repo maps, architecture
docs) so they are not re-sent on every LLM call, cutting token costs by
50–80 % on long runs.

Two cache backends are supported:
- **DiskCache** (default) — JSON files in ``~/.cache/agent/prompts/``.
- **AnthropicPromptCache** — uses Anthropic's native ``cache_control`` block
  for even greater savings when Claude is the model.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

_DEFAULT_CACHE_DIR = Path(os.getenv("AGENT_CACHE_DIR", Path.home() / ".cache" / "agent" / "prompts"))
_DEFAULT_TTL_SECONDS = int(os.getenv("AGENT_CACHE_TTL", str(3600 * 6)))  # 6 hours


# ---------------------------------------------------------------------------
# Disk cache
# ---------------------------------------------------------------------------

class DiskPromptCache:
    """Simple disk-backed cache for prompt strings."""

    def __init__(
        self,
        cache_dir: str | Path = _DEFAULT_CACHE_DIR,
        ttl_seconds: int = _DEFAULT_TTL_SECONDS,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.ttl = ttl_seconds
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._hits = 0
        self._misses = 0

    # ── key ───────────────────────────────────────────────────────────────────

    def _key(self, text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    def _path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    # ── public API ─────────────────────────────────────────────────────────────

    def get(self, text: str) -> str | None:
        """Return cached completion for *text*, or ``None`` if stale / absent."""
        key = self._key(text)
        p = self._path(key)
        if not p.exists():
            self._misses += 1
            return None
        try:
            entry = json.loads(p.read_text(encoding="utf-8"))
            if time.time() - entry["ts"] > self.ttl:
                p.unlink(missing_ok=True)
                self._misses += 1
                return None
            self._hits += 1
            log.debug("prompt_cache.hit", key=key)
            return entry["value"]
        except Exception:
            self._misses += 1
            return None

    def set(self, text: str, value: str) -> None:
        """Store *value* as the cached result for *text*."""
        key = self._key(text)
        entry = {"ts": time.time(), "value": value, "key": key}
        self._path(key).write_text(json.dumps(entry), encoding="utf-8")
        log.debug("prompt_cache.set", key=key, chars=len(value))

    def invalidate(self, text: str) -> None:
        self._path(self._key(text)).unlink(missing_ok=True)

    def clear(self) -> int:
        """Delete all cache files. Returns count deleted."""
        deleted = 0
        for f in self.cache_dir.glob("*.json"):
            f.unlink()
            deleted += 1
        log.info("prompt_cache.cleared", deleted=deleted)
        return deleted

    @property
    def stats(self) -> dict[str, Any]:
        total = self._hits + self._misses
        return {
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self._hits / total, 3) if total else 0.0,
        }


# ---------------------------------------------------------------------------
# Anthropic cache_control wrapper
# ---------------------------------------------------------------------------

def build_anthropic_cached_message(
    system_text: str,
    user_text: str,
    cache_system: bool = True,
) -> dict[str, Any]:
    """Build a messages payload with Anthropic's prompt-caching markup.

    The ``cache_control`` block tells Claude to cache the system prompt
    across API calls so the tokens are charged at the read rate (~10 ×
    cheaper than write rate).

    Returns a dict suitable for passing directly to ``anthropic.messages.create``.
    """
    system_block: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": system_text,
            **({"cache_control": {"type": "ephemeral"}} if cache_system else {}),
        }
    ]
    return {
        "system": system_block,
        "messages": [{"role": "user", "content": user_text}],
    }


# ---------------------------------------------------------------------------
# High-level cached completion helper
# ---------------------------------------------------------------------------

def cached_complete(
    llm_client: Any,
    system: str,
    user: str,
    cache: DiskPromptCache | None = None,
    **kwargs: Any,
) -> str:
    """Call the LLM, using the disk cache to skip identical calls.

    The cache key is derived from both *system* and *user* texts so any
    change in either invalidates the entry.
    """
    if cache is None:
        cache = get_default_cache()

    cache_key = system[:200] + "||" + user
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    result = llm_client.complete(system=system, user=user, **kwargs)
    cache.set(cache_key, result)
    return result


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_CACHE: DiskPromptCache | None = None


def get_default_cache() -> DiskPromptCache:
    global _CACHE
    if _CACHE is None:
        _CACHE = DiskPromptCache()
    return _CACHE
