"""Token counting utilities."""
from __future__ import annotations


def count_tokens(text: str, model: str = "cl100k_base") -> int:
    """Count tokens in text using tiktoken."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding(model)
        return len(enc.encode(text))
    except Exception:
        return len(text) // 4


def truncate_to_tokens(text: str, max_tokens: int, model: str = "cl100k_base") -> str:
    """Truncate text to fit within max_tokens."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding(model)
        tokens = enc.encode(text)
        if len(tokens) <= max_tokens:
            return text
        return enc.decode(tokens[:max_tokens])
    except Exception:
        return text[: max_tokens * 4]
