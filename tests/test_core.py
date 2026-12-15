"""Unit tests for shared MerchantOpt core infrastructure (core.llm & core.compaction)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from merchant_opt.core import (
    TokenUsageStats,
    build_assistant_message,
    call_chat_completion_with_retry,
    compact_with_semantic_anchor,
    estimate_tokens,
)


class TestMerchantOptCore(unittest.TestCase):
    def test_semantic_compaction_strips_orphaned_tools_and_injects_anchor(self) -> None:
        history = [
            {"role": "user", "content": "x" * 600},
            {"role": "assistant", "content": "call", "tool_calls": [{"id": "c1"}]},
            {"role": "tool", "tool_call_id": "c1", "content": "y" * 300},
            {"role": "user", "content": "recent user msg"},
            {"role": "assistant", "content": "recent reply"},
        ]
        compacted, did = compact_with_semantic_anchor(
            history,
            trigger_tokens=100,
            keep_tokens=150,
            anchor_text="Balance=€1,500",
        )
        self.assertTrue(did)
        self.assertEqual(compacted[0]["role"], "user")
        self.assertIn("Balance=€1,500", compacted[0]["content"])
        # No orphaned tool message immediately after compaction anchor
        self.assertNotEqual(compacted[1]["role"], "tool")

    def test_build_assistant_message_preserves_reasoning_content(self) -> None:
        msg = build_assistant_message(
            "done",
            tool_calls=[{"id": "tc1", "type": "function", "function": {"name": "ping", "arguments": "{}"}}],
            reasoning_content="step-by-step thought",
        )
        self.assertEqual(msg["reasoning_content"], "step-by-step thought")
        self.assertEqual(len(msg["tool_calls"]), 1)

        plain = build_assistant_message("hello")
        self.assertNotIn("reasoning_content", plain)
        self.assertNotIn("tool_calls", plain)

    def test_token_usage_stats_cache_hit_pct(self) -> None:
        resp = SimpleNamespace(
            usage=SimpleNamespace(
                prompt_tokens=1000,
                completion_tokens=100,
                total_tokens=1100,
                prompt_tokens_details=SimpleNamespace(cached_tokens=950),
            )
        )
        stats = TokenUsageStats()
        rec = stats.record_response(resp)
        self.assertIsNotNone(rec)
        self.assertEqual(stats.llm_calls, 1)
        self.assertEqual(rec["input"], 50)
        self.assertEqual(rec["cache_read"], 950)
        self.assertAlmostEqual(stats.cache_hit_pct, round(950 / 1100 * 100.0, 1))
        self.assertGreater(estimate_tokens({"k": "v"}), 0)

    def test_call_chat_completion_omits_temperature_for_reasoning_models(self) -> None:
        captured: list[dict] = []

        class _FakeCompletions:
            def create(self, **kwargs):
                captured.append(kwargs)
                return SimpleNamespace(choices=[])

        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))
        call_chat_completion_with_retry(
            fake_client,
            model="deepseek-reasoner",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
            temperature=0.2,
            retry_delays=(0,),
        )
        call_chat_completion_with_retry(
            fake_client,
            model="deepseek-chat",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
            temperature=0.2,
            retry_delays=(0,),
        )
        self.assertNotIn("temperature", captured[0])
        self.assertEqual(captured[1]["temperature"], 0.2)


if __name__ == "__main__":
    unittest.main()
