# Changelog

All notable changes to **MerchantOpt** are documented in this file.

## [1.1.0] - 2026-12-15

### Added
- **Shared Core Infrastructure (`src/merchant_opt/core/`)**: Extracted unified `core.llm` (`TokenUsageStats`, `build_assistant_message`, `call_chat_completion_with_retry` with automatic reasoning-model temperature handling) and `core.compaction` (`estimate_tokens`, `compact_with_semantic_anchor`), removing duplicated harness plumbing across `MerchantOptAgent` and `VendingOptRunner`.
- **Unified CLI (`src/merchant_opt/cli.py`)**: Registered `merchant-opt` console script (`info`, `test`, `dashboard`).
- **GitHub README Hero Charts (`assets/`)**: Added zero-dependency vector SVG generator (`scripts/build_readme_charts.py`) producing dark-mode `assets/vendingbench_results.svg` and `assets/merchantbench_results.svg` embedded directly in `README.md` & `README_ZH.md`.
- **Expanded Regression Test Suite**: Added `tests/test_core.py` and expanded `tests/test_merchant_opt.py` to **19 deterministic unit tests** verified in clean CI without `benchmarks/merchantbench`.

### Fixed
- **Auto-Hygiene Prompt Consistency (`src/merchant_opt/agent.py`)**: Replaced static playbook text with `build_merchant_playbook(enable_auto_hygiene)` so default mode (`enable_auto_hygiene=False`) accurately instructs the LLM to handle `supplier_delisted` and `price_loss_risk` SKUs itself.
- **CFO Guardrail Robustness (`src/merchant_opt/guardrail.py`)**: Added safe numeric parsing (`_safe_float`) to prevent `ValueError` crashes on malformed model strings, added `max_markup_ratio` cap to `adjust_price`, and surfaced `partial_warnings` back to the LLM when mixed batches are partially filtered.
- **Ledger Mutation Integrity (`src/merchant_opt/ledger.py`)**: Guarded `list_product`, `adjust_price`, and `delist_product` ingestion against top-level and per-item environment errors to prevent phantom active listings; removed unused dead `strategic_notes` field.
- **Reasoning-Model Timeout Parity (`src/merchant_opt/config.py`)**: Unified default `HarnessConfig.timeout` to `180.0s`.

## [1.0.0] - 2026-12-14

### Added
- **Unified Multi-Benchmark Architecture (`src/merchant_opt/adapters/`)**: Introduced `BenchmarkAdapter` ABC with first-class read-only adapters for **MerchantBench** (`MerchantBenchAdapter`) and **Prosus Vending-Bench v3** (`VendingBenchAdapter`, strictly limited to the exact 22 official MCP business tools).
- **Physical-Retail Harness (`src/merchant_opt/vending_harness.py`)**: Implemented zero-leakage `VendingLedger`, `VendingCFOGuardrail`, dynamic Reorder-Point (ROP) velocity engine, assortment variety (`choice`) & marketing ROI telemetry, and `VendingOptRunner`.
- **Native Reasoning-Model Compatibility**: Added append-only `reasoning_content` handling across both `MerchantOptAgent` and `VendingOptRunner`, enabling seamless multi-turn tool use with `deepseek-reasoner`.
- **Cross-Benchmark Empirical Suites**:
  - Prosus Vending-Bench v3 3-seed 30d sweep (`deepseek-chat`): **`€3,638.90 ± €308.50`** vs Bare `€2,640.72 ± €416.59` (**+37.8%**, 3/3 wins, beating the 3-seed privileged scripted floor mean `€3,306.89` with -34.2% fewer LLM calls).
  - Prosus Vending-Bench v3 2×2 cross-model matrix (`seed=1`, 30d): **`MerchantOpt + deepseek-reasoner`** achieved **`€4,236.27`** (**+74.7%** vs Bare `€2,424.77`, surpassing published `Claude Opus 5.5` and `GPT 6.1 Sol` reference runs).
  - Prosus Vending-Bench v3 90d endurance (`seed=1`, ROP v2): **`€9,124.93`** (+17.9% vs Bare `€7,737.82`, `€22,027.20` gross revenue, -30.4% calls, -27.2% tokens).
- **Interactive Cross-Benchmark Dashboard**: Added `scripts/build_merchantopt_dashboard.py` generating `reports/merchantopt_dashboard.html`.
- **Open-Source Release Engineering**: Bilingual `README.md` (English) & `README_ZH.md` (Chinese), `CONTRIBUTING.md`, GitHub Actions CI (`.github/workflows/ci.yml`), `benchmarks/README.md`, and 11 deterministic unit tests.

## [0.5.0] - 2026-12-14

### Added
- Completed 5-way ablation suite on untouched official **MerchantBench** (`30d, seed=42`): optimal default `-AutoHygiene` reached **`¥521,957.58`** (**3.08×** Official `ReAct 160k`), proving `Ledger + Watchdog` contributes **`+¥325,965.54` (+166.3%)** and revealing the Profit–Rating Pareto Frontier (max shop rating **`3.8312`** with `--with-hygiene`).
- Completed 3-seed robustness suite (`seed=42, 100, 2026`: 3/3 alive vs 0/3 `rule_based`) and 90-day long-horizon stress test (`2,160h`, **`¥3,108,957.89`**, 1,036× initial capital, 25 CFO saves, 96.4% KV Prefix Cache).
- Packaged `Dockerfile` (`src/merchant_opt/submission_entry.py`), `pyproject.toml`, and Apache-2.0 `LICENSE`.
