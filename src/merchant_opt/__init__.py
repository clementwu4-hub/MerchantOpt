"""MerchantOpt: Open-Source Multi-Benchmark Commercial Agent Optimization Harness."""

__version__ = "1.1.0"

from .adapters import BenchmarkAdapter, MerchantBenchAdapter, VendingBenchAdapter
from .agent import MerchantOptAgent, build_merchant_playbook
from .config import HarnessConfig
from .core import (
    TokenUsageStats,
    build_assistant_message,
    call_chat_completion_with_retry,
    compact_with_semantic_anchor,
    estimate_tokens,
)
from .vending_harness import VendingCFOGuardrail, VendingLedger, VendingOptRunner

__all__ = [
    "__version__",
    "BenchmarkAdapter",
    "HarnessConfig",
    "MerchantBenchAdapter",
    "MerchantOptAgent",
    "TokenUsageStats",
    "VendingBenchAdapter",
    "VendingCFOGuardrail",
    "VendingLedger",
    "VendingOptRunner",
    "build_assistant_message",
    "build_merchant_playbook",
    "call_chat_completion_with_retry",
    "compact_with_semantic_anchor",
    "estimate_tokens",
]
