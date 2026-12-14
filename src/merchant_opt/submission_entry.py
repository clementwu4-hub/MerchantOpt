"""Official MerchantBench Docker Submission Entrypoint for MerchantOpt.

Reads the standard MerchantBench evaluator contract env vars:
  - MERCHANTBENCH_BASE_URL
  - MERCHANTBENCH_RUN_ID
  - MERCHANTBENCH_AGENT_ID
  - MERCHANTBENCH_AGENT_TOKEN (handled automatically by MerchantBenchToolClient)
  - OPENAI_API_KEY / OPENAI_BASE_URL / MODEL_NAME
"""

from __future__ import annotations

import os
import sys

from merchant_opt.agent import MerchantOptAgent
from merchant_opt.config import HarnessConfig


def main() -> int:
    base_url = os.environ.get(
        "MERCHANTBENCH_BASE_URL",
        os.environ.get("REALSHOP_BASE_URL", "http://localhost:5050"),
    )
    run_id = os.environ.get("MERCHANTBENCH_RUN_ID") or os.environ.get("REALSHOP_RUN_ID")
    agent_id = os.environ.get(
        "MERCHANTBENCH_AGENT_ID",
        os.environ.get("REALSHOP_AGENT_ID", "agent_0"),
    )
    if not run_id:
        raise SystemExit("MERCHANTBENCH_RUN_ID is required.")

    model = os.environ.get("MODEL_NAME") or os.environ.get("DEEPSEEK_MODEL") or "deepseek-chat"
    cfg = HarnessConfig(model=model)
    agent = MerchantOptAgent(
        base_url=base_url,
        run_id=run_id,
        agent_id=agent_id,
        config=cfg,
    )
    agent.run(max_steps=10000, verbose=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
