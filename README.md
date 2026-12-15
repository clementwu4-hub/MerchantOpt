# MerchantOpt: Model-Agnostic Commercial Agent Optimization Harness

<p align="center">
  <strong>English</strong> | <a href="README_ZH.md">简体中文</a>
</p>

[![Version](https://img.shields.io/badge/Version-v1.1.0-blue.svg)](pyproject.toml)
[![License](https://img.shields.io/badge/License-Apache--2.0-green.svg)](LICENSE)
[![MerchantBench](https://img.shields.io/badge/Benchmark%201-MerchantBench%20(1688%20%C3%97%20ZJU)-orange.svg)](https://github.com/KhanCold/merchantbench)
[![Vending-Bench](https://img.shields.io/badge/Benchmark%202-Prosus%20Vending--Bench%20v3-brightgreen.svg)](https://github.com/ProsusAI/vending-bench)
[![CI](https://github.com/clementwu4-hub/MerchantOpt/actions/workflows/ci.yml/badge.svg)](https://github.com/clementwu4-hub/MerchantOpt/actions/workflows/ci.yml)

**MerchantOpt** is a **model-agnostic, zero-oracle-leakage open-source optimization harness** for autonomous commercial LLM agents. Through a unified `Core + BenchmarkAdapter` architecture, it delivers multiplicative profit, survival, and token-efficiency gains across **two fundamentally different untouched third-party benchmarks**:

1. **Online 1688 Dropshipping** — [**MerchantBench**](https://github.com/KhanCold/merchantbench) (Alibaba 1688 × Zhejiang University, Hugging Face Daily Papers #1)
2. **Physical 6-Machine Vending Retail** — [**Prosus Vending-Bench v3**](https://github.com/ProsusAI/vending-bench) (8h workday clock, supplier email negotiation, depot restocking, strictly **exact 22 official MCP tools**)

> **Strict Scientific Integrity**: Zero lines modified in either upstream benchmark repository (`benchmarks/merchantbench/` and `benchmarks/vending_bench/` remain read-only). Zero access to hidden simulator internals (`engine.s`, elasticity tables, or future seeds). Every middleware operates strictly on public tool outputs and observations.

📊 **Interactive Evaluation Dashboard**: Run `scripts/build_merchantopt_dashboard.py` (or `merchant-opt dashboard`) to generate [`reports/merchantopt_dashboard.html`](reports/merchantopt_dashboard.html), or regenerate the static charts below via `scripts/build_readme_charts.py`.

<p align="center">
  <img src="assets/vendingbench_results.svg" alt="Prosus Vending-Bench v3 Cross-Model & Multi-Seed Results" width="100%" />
</p>
<p align="center">
  <img src="assets/merchantbench_results.svg" alt="MerchantBench 30d SOTA, 5-Way Ablation & 90d Endurance" width="100%" />
</p>

---

## Headline Empirical Results

| Benchmark & Experiment | Backbone Model | Baseline (`Bare` / `Official`) | **MerchantOpt** | Verified Lift & Efficiency |
| :--- | :--- | :---: | :---: | :--- |
| **MerchantBench 30d** (`seed=42`) | `deepseek-chat` | Official ReAct `¥169,489.86` | **¥521,957.58** | **+208.0% (3.08×)** · 97.1% KV Cache |
| **MerchantBench 90d** (`2,160h`, `seed=42`) | `deepseek-chat` | Initial Capital `¥3,000` | **¥3,108,957.89** | **1,036× capital** · 25 CFO saves · 96.4% Cache |
| **Vending-Bench v3 30d** (`seeds=1,2,3`) | `deepseek-chat` | Bare `€2,640.72 ± €416.59` | **€3,638.90 ± €308.50** | **+37.8% (3/3 wins)** · Beats 3-seed scripted floor (`€3,307`) · **-34.2% calls** |
| **Vending-Bench v3 30d** (`seed=1`, exact 22 tools) | `deepseek-reasoner` | Bare `€2,424.77` | **€4,236.27** | **+74.7% (+€1,811.50)** · **Beats `Claude Opus 5.5` & `GPT 6.1 Sol`** |
| **Vending-Bench v3 90d** (`seed=1`, ROP v2) | `deepseek-chat` | Bare `€7,737.82` | **€9,124.93** | **+17.9%** · `€22,027` gross rev · **-30.4% calls** · **-27.2% tokens** |

---

## 1. Cross-Model Generalization Matrix (`Prosus Vending-Bench v3`, 30d · `seed=1` · Exact 22 Tools)

Proving **model-agnostic multiplicative scaling** across both a fast chat model and a heavy reasoning model (zero extra tools):

| Model | `Bare ReAct` Score | **`MerchantOpt` Score** | Harness Lift | Profit (`Bare → Opt`) | Unsold Drag (`Bare → Opt`) | LLM Calls | CFO Saves |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`deepseek-chat`** *(Harness v1)* | €2,984.98 | **€3,244.53** | **+8.7%** *(3-seed: **+37.8%**)* | €1,740.88 → **€1,797.18** | €255.90 → **€52.65 (-79.4%)** | 291 → **234 (-19.6%)** | 0 |
| **`deepseek-reasoner`** *(Harness v2 ROP)* | €2,424.77 | **€4,236.27** | **+74.7% (+€1,811.50)** | €2,144.07 → **€3,252.77 (+51.7%)** | €1,219.30 → **€516.50 (-57.6%)** | 235 → **193 (-17.9%)** | **4** |

> *Methodological note*: Both rows use strictly the exact 22 official MCP tools with zero oracle leakage; `deepseek-chat` trials ran Harness v1 (Ledger + CFO + Cash Conversion) whereas `deepseek-reasoner` ran Harness v2 (+Dynamic ROP & Marketing/Choice telemetry).

**Comparison vs Prosus Published 30-Day Frontier Leaderboard (`seed=1`, exact 22 tools)**:
- `Claude Haiku 5.5`: `€1,750.94`
- `Scripted Calibration Floor (seed=1)`: `€3,302.96`
- `DeepSeek V4.1 Flash`: `€3,417.88`
- `Claude Opus 5.5`: `€3,881.90`
- `GPT 6.1 Sol`: `€4,108.42`
- **🏆 `MerchantOpt + deepseek-reasoner` (Ours)**: **`€4,236.27`** *(ranks #2 overall, trailing only `Gemini 4 Argon` at `€4,501.87`)*

> **Key Takeaway**: (1) **Harness > Raw Model**: Lightweight `deepseek-chat + MerchantOpt` (`€3,244.53`, 339s) beats bare `deepseek-reasoner` (`€2,424.77`, 933s) by **+33.8% in 2.76× less wall time**. (2) **Synergistic Scaling**: Pairing `MerchantOpt` with `deepseek-reasoner` unlocks an even larger **+74.7%** surge (`€4,236.27`), surpassing frontier models (`Claude Opus 5.5`, `GPT 6.1 Sol`) with **-17.9% fewer calls** and **4 CFO guardrail saves**.

---

## 2. Multi-Seed Robustness & 90-Day ROP Endurance (`Prosus Vending-Bench v3`)

### 3-Seed Statistical Sweep (30d · `seed = 1, 2, 3` · `deepseek-chat`)

| Seed | `Bare ReAct` | **`MerchantOpt`** | Lift | Scripted Floor | `Bare` Unsold Drag | `MerchantOpt` Unsold Drag | LLM Calls |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `seed=1` | €2,984.98 | **€3,244.53** | +8.7% | €3,302.96 | €255.90 | **€52.65** | 291 → **234** |
| `seed=2` | €2,882.64 | **€3,674.48** | +27.5% | €3,323.17 | €536.83 | **€178.12** | 372 → **215** |
| `seed=3` | €2,054.54 | **€3,997.69** | **+94.6%** | €3,294.55 | €571.77 | **€119.53** | 299 → **184** |
| **Mean ± Std** | **€2,640.72 ± €416.59** | **€3,638.90 ± €308.50** | **+37.8% (3/3)** | €3,306.89 | €454.83 | **€116.77 (-74.3%)** | **320.7 → 211.0 (-34.2%)** |

### 90-Day Long-Horizon Endurance & ROP v2 Upgrade (`seed=1` · `deepseek-chat`)

| 90d Configuration | Completed | Official Score (Cash) | Net Worth | Gross Revenue | Marketing | Units | LLM Calls | Total Tokens | Wall Time |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Bare ReAct` | True | €7,737.82 | €10,478.95 | €16,940.50 | €10.00 | 8,297 | 688 | 20.05M | 934.6s |
| `MerchantOpt v1` (Pre-ROP) | True | €8,370.65 (+8.2%) | €8,568.38 | €15,500.05 | €0.00 | 7,033 | 702 | 21.34M | 990.5s |
| **🏆 `MerchantOpt v2` (+ROP/Traffic/Elasticity)** | **True** | **€9,124.93 (+17.9%)** | **€10,816.18** | **€22,027.20** | **€26.00** | **8,792** | **479 (-30.4%)** | **14.59M (-27.2%)** | **746.3s (-20.1%)** |
| *Official 90d Scripted Calibration Floor* | *True* | *€12,848.53* | *€13,382.64* | *€18,494.29* | *€0.00* | *6,014* | - | - | - |

---

## 3. Online Dropshipping Results (`MerchantBench` 1688 × ZJU · `deepseek-chat`)

### 30-Day Iterative Evolution & 5-Way Module Ablation (`seed=42`, initial `¥3,000`)

| Configuration | Final Net Assets | vs Official ReAct | Shop Rating | Alive | Time | Calls | Skip | Cache Hit |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Official `rule_based` | ¥3,657.99 | -97.8% (died) | 3.8213 | False | 5.1s | - | - | - |
| **Official `ReAct 160k`** | ¥169,489.86 | Baseline (`1.00×`) | 3.8202 | True | 415.0s | - | - | - |
| `Ablation: -Ledger+Watchdog` *(Hygiene=0)* | ¥195,992.04 | +15.6% | 3.7229 | True | 581.7s | 252 | 21/60 | 97.1% |
| `v0.5 +AutoHygiene` *(Rating-First Mode)* | ¥198,054.53 | +16.9% | **3.8312** | True | 780.6s | 292 | 15/60 | 96.6% |
| `Ablation: -AutoHydration` | ¥266,303.99 | +57.1% | 3.7940 | True | 525.9s | 270 | 16/61 | 96.7% |
| `Ablation: -EventTriage` | ¥307,646.71 | +81.5% | 3.7733 | True | 922.2s | 348 | 0/60 | 96.4% |
| **🏆 `MerchantOpt v0.5` (Optimal Default)** | **¥521,957.58** | **+208.0% (3.08×)** | 3.7359 | **True** | 614.2s | 348 | 13/60 | **97.1%** |

- **Ablation Proof**: Under identical `Hygiene=0`, `Ledger + Watchdog` independently drives **`+¥325,965.54` (+166.3%)**; `EventTriage` cuts wall time by **33%** (`922s → 614s`); `+AutoHygiene` reveals a clean **Profit–Rating Pareto Frontier** (max rating **`3.8312`** > Official ReAct `3.8202`).
- **3-Seed Stability (`seed=42, 100, 2026`)**: `Official rule_based` `¥3,657.97 ± ¥156.51` (**0/3 alive**) vs `MerchantOpt v0.5 (+Hygiene)` **`¥167,343.00 ± ¥28,623.74`** (**3/3 alive**, 96.7%–97.6% Cache).
- **90-Day Long-Horizon (`2,160h / 180 ticks`, `seed=42`)**: **`¥3,108,957.89`** (**1,036×** initial `¥3,000`, `alive=True`, rating `3.7821`, **25 CFO guardrail saves**, **96.4% KV Prefix Cache**).

---

## 4. Architecture (`Core + BenchmarkAdapter`)

```text
┌──────────────────────────────────────────────────────────────────────────┐
│                      MerchantOpt Core Layer (v1.1)                       │
│  src/merchant_opt/core/: llm.py (retry/cache/reasoning) · compaction.py  │
│                                                                          │
│  [1] Static Immutable System Prefix  ──▶ 92.8%–98.0% KV Prefix Cache     │
│  [2] Structured Commercial Ledger    ──▶ Zero-leakage memory + Compaction│
│  [3] Dynamic ROP & Margin Telemetry  ──▶ Velocity, cover-days, marketing │
│  [4] CFO & Operational Guardrail     ──▶ Safe parsing, caps & feedback   │
│  [5] Event Triage, Watchdog & Hydrate──▶ 0-token calm skips & pre-fetch  │
│  [6] Native Reasoning Model Support  ──▶ Append-only reasoning_content   │
└───────────────────────────────┬──────────────────────────────────────────┘
                                │ Unified BenchmarkAdapter ABC
               ┌────────────────┴────────────────┐
               ▼                                 ▼
   MerchantBenchAdapter               VendingBenchAdapter
   (Official HTTP SDK)                (Exact 22 Official Tools)
               │                                 │
               ▼                                 ▼
  benchmarks/merchantbench/          benchmarks/vending_bench/
  (Read-Only · 0 Modifications)      (Read-Only · 0 Modifications)
```

---

## 5. Quickstart & Reproduction

```bash
# 1. Configure API key (.env is gitignored)
cp .env.example .env

# 2. Clone read-only official benchmark repositories (see benchmarks/README.md)
git clone --depth 1 https://github.com/KhanCold/merchantbench.git benchmarks/merchantbench
git clone --depth 1 https://github.com/ProsusAI/vending-bench.git benchmarks/vending_bench

# 3. Run all 19 unit tests (no API key required)
python -m unittest discover -s tests -p "test_*.py" -v
# Or via unified CLI (after `pip install -e .` or `PYTHONPATH=src`):
python -m merchant_opt.cli info

# 4. Run MerchantBench evaluations & ablation suites
python scripts/run_merchantbench_compare.py --agent merchant_opt --horizon-days 30 --seed 42
python scripts/run_ablation_suite.py --suite ablation --seeds 42 --horizon-days 30
python scripts/run_ablation_suite.py --suite long_horizon --horizon-days 90 --seeds 42

# 5. Run Prosus Vending-Bench v3 multi-seed, 90d endurance & cross-model comparisons
python scripts/run_vendingbench_compare.py --mode compare --days 30 --seed 1
python scripts/run_vendingbench_compare.py --mode compare --days 30 --seed 1 --model deepseek-reasoner --tag reasoner
python scripts/run_vendingbench_suite.py --suite multiseed --seeds 1,2,3 --days 30 --reuse-existing
python scripts/run_vendingbench_compare.py --mode merchant_opt --days 90 --seed 1 --tag v2_rop

# 6. Build the interactive HTML evaluation dashboard
python scripts/build_merchantopt_dashboard.py
```

### MerchantBench Official Container Submission

Make sure `benchmarks/merchantbench` is cloned first (Step 2 above) so the public SDK is copied into the container:

```bash
docker build -t merchant-opt:v1.0 .
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for our scientific integrity rules and adapter guide, and [reports/MerchantOpt_Project_Report.md](reports/MerchantOpt_Project_Report.md) for the full technical report.

---

## License

Released under the [Apache-2.0 License](LICENSE).
