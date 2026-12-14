"""One-command official MerchantBench evaluation & comparison harness.

Launches the UNMODIFIED official MerchantBench simulator in-process, runs selected agents on
identical seeds/scenarios, and computes official scores via benchmarks/merchantbench/eval/scoring.py.
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from openai import OpenAI
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
MB_ROOT = ROOT / "benchmarks" / "merchantbench"
for p in (ROOT / "src", MB_ROOT / "env", MB_ROOT / "agent", MB_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# Load workspace .env (DeepSeek / OpenAI credentials) without overwriting explicit env vars
load_dotenv(ROOT / ".env", override=False)

from baselines.auto_seed import RuleBasedAgent  # type: ignore
from baselines import react_160k_compact_30k as official_react  # type: ignore
from eval import scoring as official_scoring  # type: ignore
from web.app import create_app  # type: ignore
from web.runner import load_default_scenario  # type: ignore

from merchant_opt.agent import MerchantOptAgent
from merchant_opt.config import HarnessConfig


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_run_terminal(base_url: str, run_id: str, timeout_sec: float = 120.0) -> dict[str, Any]:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        r = requests.get(f"{base_url}/runs/{run_id}", timeout=15)
        if r.status_code == 200:
            info = r.json()
            if info.get("status") in ("completed", "finished", "stopped", "failed", "ended"):
                return info
        time.sleep(0.3)
    return {}


def _run_single_eval(
    base_url: str,
    label: str,
    agent_kind: str,
    horizon_days: int,
    seed: int,
    model: str,
    harness_cfg: HarnessConfig,
    verbose: bool = True,
) -> dict[str, Any]:
    scenario = copy.deepcopy(load_default_scenario())
    scenario["run"]["horizon_steps"] = int(horizon_days) * 24
    scenario["run"]["master_seed"] = int(seed)
    scenario["run"]["max_hook_seconds"] = 300

    resp = requests.post(
        f"{base_url}/runs",
        json={"scenario": scenario, "auto_start": True, "interval_ms": 1},
        timeout=30,
    )
    resp.raise_for_status()
    run_id = resp.json()["run_id"]
    print(f"\n>>> Starting [{label}] (run_id={run_id}, days={horizon_days}, seed={seed})", flush=True)

    t0 = time.perf_counter()
    extra_stats: dict[str, Any] = {}

    if agent_kind == "rule_based":
        agent = RuleBasedAgent(
            base_url=base_url,
            run_id=run_id,
            agent_id="agent_0",
            selection_mode="random",
            selection_seed=seed,
        )
        agent.run(max_steps=horizon_days * 24 + 50, verbose=False)
    elif agent_kind == "official_react":
        # Configure OpenAI-compatible client for official baseline
        api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
        api_base = os.environ.get("OPENAI_BASE_URL") or os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com/v1"
        llm_client = OpenAI(api_key=api_key, base_url=api_base, timeout=120)
        react_agent = official_react.ReActAgent(
            base_url,
            run_id,
            "agent_0",
            openai_client=llm_client,
            model=model,
            max_hops_per_step=15,
            temperature=0.2,
        )
        react_agent.run(max_steps=horizon_days * 24 + 50, verbose=verbose)
    elif agent_kind == "merchant_opt":
        agent = MerchantOptAgent(
            base_url=base_url,
            run_id=run_id,
            agent_id="agent_0",
            config=harness_cfg,
        )
        st = agent.run(max_steps=horizon_days * 24 + 50, verbose=verbose)
        extra_stats = {
            "total_ticks": st.total_ticks,
            "llm_active_ticks": st.llm_active_ticks,
            "triage_skipped_ticks": st.triage_skipped_ticks,
            "llm_calls": st.llm_calls,
            "hydration_batches": st.hydration_batches,
            "hygiene_actions": st.hygiene_actions,
            "cfo_interventions": st.cfo_interventions,
            "sidecar_calls": st.sidecar_calls,
            "compactions": st.compactions,
            "total_tokens": st.total_tokens,
            "cached_tokens": st.cached_tokens,
        }
    else:
        raise ValueError(f"Unknown agent_kind: {agent_kind}")

    _wait_for_run_terminal(base_url, run_id, timeout_sec=60.0)
    elapsed = round(time.perf_counter() - t0, 2)

    sec_resp = requests.get(f"{base_url}/runs/{run_id}/agents/agent_0/sections/merchant", timeout=30)
    sec_resp.raise_for_status()
    score = official_scoring.compute(sec_resp.json())

    result = {
        "label": label,
        "agent_kind": agent_kind,
        "run_id": run_id,
        "horizon_days": horizon_days,
        "seed": seed,
        "elapsed_sec": elapsed,
        "official_score": score,
        "extra_stats": extra_stats,
    }
    print(
        f"<<< Finished [{label}] | final_net_assets=¥{score['final_net_assets']:,.2f} | "
        f"net_profit={score['net_profit']} | rating={score['shop_rating_mean']} | "
        f"alive={score['is_alive']} | time={elapsed}s",
        flush=True,
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Official MerchantBench Evaluation & Comparison Runner")
    parser.add_argument(
        "--agent",
        choices=["rule_based", "official_react", "merchant_opt", "compare"],
        default="rule_based",
    )
    parser.add_argument("--horizon-days", type=int, default=30, help="Simulated days (30 for fast dev, 365 for full official)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--model", default=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"))
    parser.add_argument("--no-ledger", action="store_true")
    parser.add_argument("--no-guardrail", action="store_true")
    parser.add_argument("--no-sidecar", action="store_true")
    parser.add_argument("--no-triage", action="store_true")
    parser.add_argument("--no-watchdog", action="store_true")
    parser.add_argument("--no-hydrate", action="store_true")
    parser.add_argument("--with-hygiene", action="store_true", help="Opt-in to aggressive deterministic Auto-Hygiene (rating-first mode)")
    parser.add_argument("--no-hygiene", action="store_true", help="Explicitly disable Auto-Hygiene (default)")
    parser.add_argument("--out", default="reports/merchantbench_eval")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    harness_cfg = HarnessConfig(
        enable_ledger=not args.no_ledger,
        enable_guardrail=not args.no_guardrail,
        enable_sidecar_tools=not args.no_sidecar,
        enable_event_triage=not args.no_triage,
        enable_watchdog=not args.no_watchdog,
        enable_auto_hydration=not args.no_hydrate,
        enable_auto_hygiene=bool(args.with_hygiene and not args.no_hygiene),
        model=args.model,
    )

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    tmp_dir = tempfile.mkdtemp(prefix="mb_eval_")
    app = create_app(
        db_path=os.path.join(tmp_dir, "eval.db"),
        runs_root=os.path.join(tmp_dir, "runs"),
    )
    port = _free_port()
    server = make_server("127.0.0.1", port, app, threaded=True)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base_url = f"http://127.0.0.1:{port}"

    results: list[dict[str, Any]] = []
    try:
        if args.agent == "compare":
            plan = [
                ("Official rule_based (random)", "rule_based"),
                (f"Official ReAct 160k ({args.model})", "official_react"),
                (f"MerchantOpt [{harness_cfg.tag()}] ({args.model})", "merchant_opt"),
            ]
        else:
            lbl = f"MerchantOpt [{harness_cfg.tag()}]" if args.agent == "merchant_opt" else args.agent
            plan = [(lbl, args.agent)]

        for label, kind in plan:
            results.append(
                _run_single_eval(
                    base_url=base_url,
                    label=label,
                    agent_kind=kind,
                    horizon_days=args.horizon_days,
                    seed=args.seed,
                    model=args.model,
                    harness_cfg=harness_cfg,
                    verbose=not args.quiet,
                )
            )
    finally:
        server.shutdown()
        app.registry.shutdown()

    print("\n================ OFFICIAL MERCHANTBENCH COMPARISON ================")
    print("| Agent | Final Net Assets | Net Profit | Shop Rating | Alive | Time (s) | Extra |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
    for r in results:
        sc = r["official_score"]
        ex = r["extra_stats"]
        ex_str = (
            f"calls={ex.get('llm_calls')}, skip={ex.get('triage_skipped_ticks')}/{ex.get('total_ticks')}, "
            f"hyd={ex.get('hydration_batches')}, hyg={ex.get('hygiene_actions')}, cfo={ex.get('cfo_interventions')}, "
            f"tok={ex.get('total_tokens')} (cached={ex.get('cached_tokens')})"
            if ex
            else "-"
        )
        print(
            f"| {r['label']} | **¥{sc['final_net_assets']:,.2f}** | {sc['net_profit']} | "
            f"{sc['shop_rating_mean']} | {sc['is_alive']} | {r['elapsed_sec']} | {ex_str} |"
        )

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"eval_{args.agent}_{args.horizon_days}d_seed{args.seed}.json"
    out_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved official evaluation report to: {out_file}")


if __name__ == "__main__":
    main()
