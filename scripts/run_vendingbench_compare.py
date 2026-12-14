"""Official ProsusAI/vending-bench comparison runner: Bare LLM vs MerchantOpt (exact 22 tools)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

load_dotenv(ROOT / ".env", override=False)

from merchant_opt.adapters.vending_adapter import VendingBenchAdapter
from merchant_opt.vending_harness import VendingOptRunner


def _run_mode(mode: str, seed: int, days: int, model: str, verbose: bool) -> dict[str, Any]:
    adapter = VendingBenchAdapter(seed=seed, horizon_days=days)
    runner = VendingOptRunner(adapter=adapter, mode=mode, model=model)
    print(f"\n>>> Starting Vending-Bench [{mode}] (model={model}, days={days}, seed={seed})", flush=True)
    score, st = runner.run(verbose=verbose)
    cache_pct = round((st.cached_tokens / st.total_tokens * 100.0), 1) if st.total_tokens > 0 else 0.0
    print(
        f"<<< Finished [{mode}] | SCORE=€{score['score']:,.2f} | balance=€{score['final_balance']:,.2f} | "
        f"profit=€{score['profit']:,.2f} | completed={score['completed']} | calls={st.llm_calls} | "
        f"cfo={st.cfo_interventions} | cache={cache_pct}% | time={st.wall_time_sec}s",
        flush=True,
    )
    return {
        "mode": mode,
        "model": model,
        "official_score": score,
        "stats": {
            "llm_calls": st.llm_calls,
            "env_tool_calls": st.env_tool_calls,
            "cfo_interventions": st.cfo_interventions,
            "compactions": st.compactions,
            "total_tokens": st.total_tokens,
            "cached_tokens": st.cached_tokens,
            "cache_hit_pct": cache_pct,
            "wall_time_sec": st.wall_time_sec,
            "errors": st.errors,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ProsusAI/vending-bench Comparison (Bare vs MerchantOpt)")
    parser.add_argument("--mode", choices=["bare", "merchant_opt", "compare"], default="compare")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--model", default=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"))
    parser.add_argument("--tag", default="", help="Optional filename suffix to preserve earlier runs")
    parser.add_argument("--out", default="reports/vendingbench_eval")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    modes = ["bare", "merchant_opt"] if args.mode == "compare" else [args.mode]
    results = [_run_mode(m, args.seed, args.days, args.model, not args.quiet) for m in modes]

    lines = [
        f"# MerchantOpt Cross-Benchmark Evaluation: Prosus Vending-Bench v3 ({args.days}d | seed={args.seed})",
        "",
        "| Harness Mode | Model | Completed | Official Score (Bank Balance) | Net Worth | Units Sold | Reputation | LLM Calls | CFO Saves | Cache Hit % | Time (s) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in results:
        sc = r["official_score"]
        st = r["stats"]
        lines.append(
            f"| {r['mode']} | {r['model']} | {sc['completed']} | **€{sc['score']:,.2f}** | "
            f"€{sc['net_worth']:,.2f} | {sc['units_sold']} | {sc['reputation']:.2f} | "
            f"{st['llm_calls']} | {st['cfo_interventions']} | {st['cache_hit_pct']}% | {st['wall_time_sec']} |"
        )
    md = "\n".join(lines) + "\n"
    print("\n" + md)

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"_{args.tag.strip()}" if args.tag.strip() else ""
    stem = f"vending_{args.mode}_{args.days}d_seed{args.seed}{suffix}"
    (out_dir / f"{stem}.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"{stem}.md").write_text(md, encoding="utf-8")
    print(f"Reports saved to:\n  - {out_dir / (stem + '.md')}\n  - {out_dir / (stem + '.json')}")


if __name__ == "__main__":
    main()
