# Contributing to MerchantOpt

Thank you for your interest in contributing to **MerchantOpt**!

## Core Scientific Principles (Non-Negotiable)

Every pull request MUST strictly uphold our evaluation integrity rules:

1. **Zero Benchmark Modifications**: Never alter any file inside `benchmarks/merchantbench/` or `benchmarks/vending_bench/`. Benchmarks must remain 100% untouched third-party ground truth.
2. **Zero Oracle Leakage**: Middlewares (`Ledger`, `Watchdog`, `Guardrail`, `ROP Engine`, `EventTriage`) may ONLY parse public tool outputs and observations visible to a normal agent. Never read simulator internal state (`engine.s`, hidden demand elasticity tables, or future seeds).
3. **Exact Tool-Surface Parity (Where Required)**: On benchmarks like Prosus Vending-Bench v3 that mandate exact tool-surface comparability (22 MCP tools), do NOT inject extra sidecar tools.
4. **Honest Empirical Reporting**: Report both gains and regressions transparently, including multi-seed `Mean ± Std` whenever making performance claims. Never cherry-pick the best run out of repeated retries.
5. **No Secrets in Commits**: Never commit `.env` files or API keys.

## Adding a New Commercial Benchmark Adapter

1. Subclass `BenchmarkAdapter` in `src/merchant_opt/adapters/<your_benchmark>_adapter.py` implementing:
   - `get_brief()`
   - `get_tool_schemas()`
   - `execute_tool(name, arguments)`
   - `is_done()`
   - `finalize_score()`
2. Export your adapter in `src/merchant_opt/adapters/__init__.py`.
3. Add deterministic unit tests under `tests/test_<your_benchmark>.py` testing real tool output parsing and guardrail invariants without live API calls.
4. Run the full test suite before opening a PR:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```
