"""Read-only official MerchantBench (1688 x ZJU) Adapter implementing BenchmarkAdapter."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from merchant_opt.adapters.base import BenchmarkAdapter

_MB_AGENT_DIR = Path(__file__).resolve().parents[3] / "benchmarks" / "merchantbench" / "agent"


class MerchantBenchAdapter(BenchmarkAdapter):
    """Unified BenchmarkAdapter wrapper over official MerchantBenchToolClient HTTP SDK."""

    benchmark_name = "merchantbench"

    def __init__(self, base_url: str, run_id: str, agent_id: str, agent_token: str) -> None:
        if _MB_AGENT_DIR.exists() and str(_MB_AGENT_DIR) not in sys.path:
            sys.path.insert(0, str(_MB_AGENT_DIR))
        from sdk.merchantbench_tool_client import MerchantBenchToolClient  # type: ignore

        self._client = MerchantBenchToolClient(base_url, run_id, agent_id, agent_token)
        self._done = False
        self._last_obs: dict[str, Any] = {}

    @property
    def raw_client(self) -> Any:
        return self._client

    def get_brief(self) -> str:
        obs = self._client.get_observation()
        self._last_obs = obs
        return str(obs.get("brief") or "")

    def get_tool_schemas(self) -> list[dict[str, Any]]:
        return list(self._client.get_tools() or [])

    def execute_tool(self, name: str, arguments: dict[str, Any]) -> str:
        res = self._client.call_tool(name, arguments or {})
        if name == "end_of_step" and isinstance(res, dict) and res.get("done"):
            self._done = True
        return json.dumps(res, ensure_ascii=False)

    def is_done(self) -> bool:
        return self._done

    def finalize_score(self) -> dict[str, Any]:
        return {
            "benchmark": self.benchmark_name,
            "done": self._done,
            "last_tick": self._last_obs.get("tick"),
        }
