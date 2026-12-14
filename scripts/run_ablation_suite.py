"""Publication-grade Multi-Seed, Module Ablation, and Long-Horizon Suite Runner for MerchantOpt.

Runs directly against the UNMODIFIED official MerchantBench simulator and official eval/scoring.py,
persisting incremental JSON + Markdown reports after every completed run.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import statistics
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
MB_ROOT = ROOT / "benchmarks" / "merchantbench"
for p in (ROOT / "src", ROOT / "scripts", MB_ROOT / "env", MB_ROOT / "agent", MB_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

load_dotenv(ROOT / ".env", override=False)

from web.app import create_app  # type: ignore

from merchant_opt.config import HarnessConfig
from run_merchantbench_compare import _free_port, _run_single_eval  # type: ignore


def _render_suite_markdown(suite: str, horizon_days: int, results: list[dict[str, Any]]) -> str:
    lines = [
        f"# MerchantOpt Official MerchantBench Evaluation ({suite.upper()} | {horizon_days}d)",
        "",
        "| Run Label | Seed | Final Net Assets | Net Profit | Shop Rating | Alive | Time (s) | Calls | Skip | Hygiene | Cache Hit % |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in results:
        sc = r["official_score"]
        ex = r.get("extra_stats") or {}
        calls = ex.get("llm_calls", "-")
        skip = (
            f"{ex.get('triage_skipped_ticks', 0)}/{ex.get('total_ticks', 0)}"
            if "total_ticks" in ex
            else "-"
        )
        hyg = ex.get("hygiene_actions", "-")
        tot_tok = ex.get("total_tokens", 0) or 0
        cached_tok = ex.get("cached_tokens", 0) or 0
        cache_pct = f"{(cached_tok / tot_tok * 100):.1f}%" if tot_tok > 0 else "-"
        lines.append(
            f"| {r['label']} | {r['seed']} | **¥{sc['final_net_assets']:,.2f}** | "
            f"{sc['net_profit']} | {sc['shop_rating_mean']} | {sc['is_alive']} | "
            f"{r['elapsed_sec']} | {calls} | {skip} | {hyg} | {cache_pct} |"
        )

    # Group summary (mean ± std across seeds) if multiple runs share the same label
    by_label: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        by_label.setdefault(r["label"], []).append(r)

    if any(len(v) >= 2 for v in by_label.values()):
        lines.extend([
            "",
            "## Multi-Seed Statistical Summary (Mean ± Std)",
            "",
            "| Agent | Seeds (n) | Mean Final Net Assets | Mean Shop Rating | Survival Rate | Mean Time (s) |",
            "| :--- | :---: | :---: | :---: | :---: | :---: |",
        ])
        for label, group in by_label.items():
            assets = [g["official_score"]["final_net_assets"] for g in group]
            ratings = [g["official_score"]["shop_rating_mean"] for g in group if g["official_score"]["shop_rating_mean"] is not None]
            times = [g["elapsed_sec"] for g in group]
            alive_n = sum(1 for g in group if g["official_score"]["is_alive"])
            mean_a = statistics.mean(assets)
            std_a = statistics.pstdev(assets) if len(assets) > 1 else 0.0
            mean_r = statistics.mean(ratings) if ratings else 0.0
            mean_t = statistics.mean(times)
            lines.append(
                f"| {label} | {len(group)} | **¥{mean_a:,.2f} ± ¥{std_a:,.2f}** | "
                f"{mean_r:.4f} | {alive_n}/{len(group)} | {mean_t:.1f}s |"
            )

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MerchantOpt Official Benchmark Suites")
    parser.add_argument(
        "--suite",
        choices=["multiseed", "ablation", "long_horizon"],
        required=True,
    )
    parser.add_argument("--horizon-days", type=int, default=30)
    parser.add_argument("--seeds", default="42,100,2026")
    parser.add_argument("--model", default=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"))
    parser.add_argument("--include-official-react", action="store_true", help="Also run Official ReAct 160k for direct comparison")
    parser.add_argument("--out", default="reports/merchantbench_suites")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"suite_{args.suite}_{args.horizon_days}d"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"

    tmp_dir = tempfile.mkdtemp(prefix="mb_suite_")
    app = create_app(
        db_path=os.path.join(tmp_dir, "suite.db"),
        runs_root=os.path.join(tmp_dir, "runs"),
    )
    port = _free_port()
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{port}"

    plan: list[tuple[str, str, int, HarnessConfig]] = []
    if args.suite == "multiseed":
        for sd in seeds:
            plan.append(("Official rule_based", "rule_based", sd, HarnessConfig(model=args.model)))
            if args.include_official_react:
                plan.append((f"Official ReAct 160k ({args.model})", "official_react", sd, HarnessConfig(model=args.model)))
            plan.append((f"MerchantOpt v0.5 ({args.model})", "merchant_opt", sd, HarnessConfig(model=args.model)))
    elif args.suite == "ablation":
        sd = seeds[0]
        plan = [
            ("MerchantOpt v0.5 (Full)", "merchant_opt", sd, HarnessConfig(model=args.model)),
            ("Ablation: -AutoHygiene", "merchant_opt", sd, HarnessConfig(model=args.model, enable_auto_hygiene=False)),
            ("Ablation: -AutoHydration", "merchant_opt", sd, HarnessConfig(model=args.model, enable_auto_hydration=False)),
            ("Ablation: -EventTriage", "merchant_opt", sd, HarnessConfig(model=args.model, enable_event_triage=False)),
            ("Ablation: -Ledger+Watchdog", "merchant_opt", sd, HarnessConfig(model=args.model, enable_ledger=False, enable_watchdog=False)),
        ]
    elif args.suite == "long_horizon":
        sd = seeds[0]
        plan.append(("Official rule_based", "rule_based", sd, HarnessConfig(model=args.model)))
        if args.include_official_react:
            plan.append((f"Official ReAct 160k ({args.model})", "official_react", sd, HarnessConfig(model=args.model)))
        plan.append((f"MerchantOpt v0.5 ({args.model})", "merchant_opt", sd, HarnessConfig(model=args.model)))

    results: list[dict[str, Any]] = []
    try:
        for label, kind, sd, cfg in plan:
            res = _run_single_eval(
                base_url=base_url,
                label=label,
                agent_kind=kind,
                horizon_days=args.horizon_days,
                seed=sd,
                model=args.model,
                harness_cfg=cfg,
                verbose=not args.quiet,
            )
            results.append(res)
            # Persist incrementally after every run
            json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
            md_path.write_text(_render_suite_markdown(args.suite, args.horizon_days, results), encoding="utf-8")
    finally:
        server.shutdown()
        app.registry.shutdown()

    print("\n" + _render_suite_markdown(args.suite, args.horizon_days, results))
    print(f"Suite reports saved to:\n  - {md_path}\n  - {json_path}")


if __name__ == "__main__":
    main()
