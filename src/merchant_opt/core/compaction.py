"""Prefix-cache-friendly Semantic-Ledger History Compaction."""

from __future__ import annotations

import json
from typing import Any


def estimate_tokens(obj: Any) -> int:
    """Fast dependency-free token estimator (~3 chars/token conservative bound for mixed EN/ZH JSON)."""
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return max(1, len(s) // 3)


def compact_with_semantic_anchor(
    history: list[dict[str, Any]],
    *,
    trigger_tokens: int,
    keep_tokens: int,
    anchor_text: str | None = None,
    anchor_header: str = "[MERCHANT-OPT SEMANTIC COMPACTION CHECKPOINT]",
) -> tuple[list[dict[str, Any]], bool]:
    """Compact conversation history only when estimated tokens exceed `trigger_tokens`.

    Preserves the most recent `keep_tokens` tail, strips any orphaned leading `tool` messages
    so OpenAI-compatible APIs never raise 400 errors, and optionally prepends a structured
    commercial ledger anchor as a `user` turn (keeping the static `system` prompt 100% immutable).
    """
    total = sum(estimate_tokens(m) for m in history)
    if total <= trigger_tokens:
        return history, False

    kept_rev: list[dict[str, Any]] = []
    acc = 0
    for msg in reversed(history):
        c = estimate_tokens(msg)
        if kept_rev and acc + c > keep_tokens:
            break
        kept_rev.append(msg)
        acc += c

    tail = list(reversed(kept_rev))
    while tail and tail[0].get("role") == "tool":
        tail.pop(0)

    if anchor_text:
        anchor = {
            "role": "user",
            "content": f"{anchor_header}\n{anchor_text}",
        }
        return [anchor, *tail], True

    return tail, True
