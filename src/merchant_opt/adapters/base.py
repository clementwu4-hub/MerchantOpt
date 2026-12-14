"""Abstract BenchmarkAdapter contract enabling MerchantOpt across diverse commercial benchmarks."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BenchmarkAdapter(ABC):
    """Unified interface between MerchantOpt optimization harnesses and any commercial benchmark."""

    benchmark_name: str = "unknown"

    @abstractmethod
    def get_brief(self) -> str:
        """Return the official task instruction/system brief issued by the benchmark."""

    @abstractmethod
    def get_tool_schemas(self) -> list[dict[str, Any]]:
        """Return OpenAI-compatible function-calling schemas for the benchmark's public tools."""

    @abstractmethod
    def execute_tool(self, name: str, arguments: dict[str, Any]) -> str:
        """Execute one public benchmark tool and return its raw string output."""

    @abstractmethod
    def is_done(self) -> bool:
        """Return True when the simulation horizon has completed or terminated."""

    @abstractmethod
    def finalize_score(self) -> dict[str, Any]:
        """Seal the episode and return the official benchmark score dictionary."""
