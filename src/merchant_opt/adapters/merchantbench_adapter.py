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

    def __init__(
        self,
        base_url: str,
        run_id: str,
        agent_id: str = "agent_0",
        agent_token: str | None = None,
        *,
        client: Any | None = None,
    ) -> None:
        if client is not None:
            self._client = client
        else:
            if _MB_AGENT_DIR.exists() and str(_MB_AGENT_DIR) not in sys.path:
                sys.path.insert(0, str(_MB_AGENT_DIR))
            try:
                from sdk.merchantbench_tool_client import MerchantBenchToolClient  # type: ignore
            except ImportError as exc:
                raise ImportError(
                    "MerchantBench SDK not found. Clone official MerchantBench into "
                    "`benchmarks/merchantbench` (see benchmarks/README.md) before using MerchantBenchAdapter."
                ) from exc
            self._client = MerchantBenchToolClient(
                base_url,
                run_id,
                agent_id,
                agent_token=agent_token,
            )
        self._done = False
        self._call_seq = 0
        self._last_obs: dict[str, Any] = {}

    @property
    def raw_client(self) -> Any:
        return self._client

    def get_brief(self) -> str:
        obs = self._client.observation()
        self._last_obs = obs if isinstance(obs, dict) else {}
        return str(self._last_obs.get("brief") or "")

    def get_tool_schemas(self) -> list[dict[str, Any]]:
        return list(self._client.tools() or [])

    def execute_tool(self, name: str, arguments: dict[str, Any]) -> str:
        self._call_seq += 1
        assistant_msg = {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": f"mb_call_{self._call_seq}",
                    "type": "function",
                    "function": {
                        "name": name,
                        "arguments": json.dumps(arguments or {}, ensure_ascii=False),
                    },
                }
            ],
        }
        res = self._client.act(assistant_msg)
        if isinstance(res, dict) and (res.get("done") or res.get("run_done")):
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
