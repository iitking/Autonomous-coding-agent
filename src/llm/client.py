"""LLM client wrapper using LiteLLM for provider abstraction."""
from __future__ import annotations

import time
from typing import Any

from src.utils.logging import get_logger

logger = get_logger(__name__)

# Cost per 1M tokens (input / output)
MODEL_COSTS: dict[str, tuple[float, float]] = {
    "claude-3-5-sonnet-20241022": (3.0, 15.0),
    "claude-3-haiku-20240307": (0.25, 1.25),
    "gpt-4o": (2.5, 10.0),
    "gpt-4o-mini": (0.15, 0.6),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    costs = MODEL_COSTS.get(model, (3.0, 15.0))
    return (input_tokens * costs[0] + output_tokens * costs[1]) / 1_000_000


class LLMResponse(dict):
    """Structured LLM response dictionary that also behaves like a string."""

    @property
    def content(self) -> str:
        return self.get("content", "")

    def __str__(self) -> str:
        return self.content

    def startswith(self, prefix: str) -> bool:
        return self.content.startswith(prefix)

    def splitlines(self, keepends: bool = False) -> list[str]:
        return self.content.splitlines(keepends)

    def strip(self, chars: str | None = None) -> str:
        return self.content.strip(chars)


class LLMClient:
    """LiteLLM wrapper with retries, token tracking, and cost estimation."""

    def __init__(
        self,
        model: str = "claude-3-5-sonnet-20241022",
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.total_input_tokens: int = 0
        self.total_output_tokens: int = 0
        self.total_cost_usd: float = 0.0

    def complete(
        self,
        messages: list[dict[str, Any]] | None = None,
        tools: list[dict[str, Any]] | None = None,
        system: str | None = None,
        user: str | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Call LLM and return structured response dict."""
        import litellm

        t0 = time.perf_counter()

        all_messages: list[dict[str, Any]] = []
        if system:
            all_messages.append({"role": "system", "content": system})
        if messages:
            all_messages.extend(messages)
        elif user:
            all_messages.append({"role": "user", "content": user})

        call_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": all_messages,
            "temperature": kwargs.pop("temperature", self.temperature),
            "max_tokens": kwargs.pop("max_tokens", self.max_tokens),
            **kwargs,
        }
        if tools:
            call_kwargs["tools"] = tools

        response = litellm.completion(**call_kwargs)
        elapsed = time.perf_counter() - t0

        input_tokens = response.usage.prompt_tokens if hasattr(response, "usage") and response.usage else 0
        output_tokens = response.usage.completion_tokens if hasattr(response, "usage") and response.usage else 0
        cost = estimate_cost(self.model, input_tokens, output_tokens)

        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        self.total_cost_usd += cost

        choice = response.choices[0]
        content = choice.message.content or ""
        tool_calls = []
        if hasattr(choice.message, "tool_calls") and choice.message.tool_calls:
            tool_calls = [
                {"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments}
                for tc in choice.message.tool_calls
            ]

        logger.info(
            "llm_call",
            model=self.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=round(cost, 6),
            elapsed_s=round(elapsed, 2),
        )

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost,
            model=self.model,
            elapsed_s=elapsed,
        )

    @property
    def usage_summary(self) -> dict[str, Any]:
        return {
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_cost_usd": round(self.total_cost_usd, 4),
        }


def get_llm_client(model: str | None = None, fast: bool = False) -> LLMClient:
    """Factory for LLMClient — reads model from settings if not provided."""
    try:
        from src.config import settings
        if model is None:
            model = settings.fast_llm_model if fast else settings.default_llm_model
        return LLMClient(
            model=model,
            temperature=settings.llm_temperature,
            max_tokens=settings.max_tokens,
        )
    except Exception:
        return LLMClient(model=model or "claude-3-5-sonnet-20241022")
