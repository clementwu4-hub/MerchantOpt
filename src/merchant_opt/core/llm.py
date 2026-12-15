"""Unified model-agnostic LLM client helpers (retry, KV cache telemetry & reasoning_content)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any


@dataclass
class TokenUsageStats:
    """Tracks cumulative LLM call volume and KV Prefix Cache efficiency."""

    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0

    def record_response(self, resp: Any) -> dict[str, int] | None:
        self.llm_calls += 1
        usage = getattr(resp, "usage", None)
        if not usage:
            return None
        inp = int(getattr(usage, "prompt_tokens", 0) or 0)
        out = int(getattr(usage, "completion_tokens", 0) or 0)
        tot = int(getattr(usage, "total_tokens", inp + out) or (inp + out))
        details = getattr(usage, "prompt_tokens_details", None)
        cached = int(getattr(details, "cached_tokens", 0) or 0) if details else 0

        self.input_tokens += inp
        self.output_tokens += out
        self.total_tokens += tot
        self.cached_tokens += cached
        return {
            "input": max(0, inp - cached),
            "output": out,
            "cache_read": cached,
            "total": inp + out,
        }

    @property
    def cache_hit_pct(self) -> float:
        if self.total_tokens <= 0:
            return 0.0
        return round((self.cached_tokens / self.total_tokens) * 100.0, 1)


def build_assistant_message(
    content: str,
    *,
    tool_calls: list[dict[str, Any]] | None = None,
    reasoning_content: str | None = None,
) -> dict[str, Any]:
    """Construct an OpenAI-compatible assistant message preserving reasoning_content when present."""
    msg: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
    if reasoning_content is not None:
        msg["reasoning_content"] = reasoning_content
    return msg


def call_chat_completion_with_retry(
    client: Any,
    *,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    temperature: float | None = 0.2,
    retry_delays: tuple[int, ...] = (0, 2, 5, 15, 30),
) -> Any:
    """Invoke OpenAI-compatible chat completions with backoff and reasoning-model safety.

    Automatically omits `temperature` for reasoning models (e.g., `deepseek-reasoner`, `o1`, `o3`)
    and stops immediately on HTTP 400 / BadRequest schema errors instead of burning retries.
    """
    last_err: Exception | None = None
    is_reasoning = any(k in model.lower() for k in ("reasoner", "o1-", "o3-", "r1"))

    for delay in retry_delays:
        if delay:
            time.sleep(delay)
        try:
            req_kwargs: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "tools": tools,
            }
            if temperature is not None and not is_reasoning:
                req_kwargs["temperature"] = temperature
            return client.chat.completions.create(**req_kwargs)
        except Exception as exc:
            last_err = exc
            if "400" in str(exc) or "BadRequest" in type(exc).__name__:
                break

    raise RuntimeError(f"LLM failed after retries: {last_err}")
