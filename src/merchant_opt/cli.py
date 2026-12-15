"""Unified CLI entrypoint for MerchantOpt (`merchant-opt info | test | dashboard`)."""

from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

from merchant_opt import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="merchant-opt",
        description="MerchantOpt: Model-Agnostic Commercial Agent Optimization Harness CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="Display version, installed adapters, and benchmark readiness")
    sub.add_parser("test", help="Run the full offline unit test suite")
    sub.add_parser("dashboard", help="Rebuild reports/merchantopt_dashboard.html from saved JSON reports")

    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[2]

    if args.command == "info":
        mb_ready = (root / "benchmarks" / "merchantbench").exists()
        vb_ready = (root / "benchmarks" / "vending_bench").exists()
        print(f"MerchantOpt v{__version__}")
        print(f"  Adapters  : MerchantBenchAdapter, VendingBenchAdapter")
        print(f"  Core Layer: core.llm, core.compaction")
        print(f"  MerchantBench cloned : {mb_ready}")
        print(f"  Vending-Bench cloned : {vb_ready}")
        return 0

    if args.command == "test":
        tests_dir = root / "tests"
        suite = unittest.defaultTestLoader.discover(str(tests_dir), pattern="test_*.py")
        res = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if res.wasSuccessful() else 1

    if args.command == "dashboard":
        scripts_dir = root / "scripts"
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        from build_merchantopt_dashboard import build_dashboard  # type: ignore

        out = build_dashboard()
        print(f"Dashboard rebuilt at: {out}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
