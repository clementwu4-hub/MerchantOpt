# MerchantOpt v1.0.0 Release Notes & Launch Copy

> Copy-pasteable release announcements for GitHub Releases, X (Twitter) / Reddit, and 知乎 / 掘金 / 公众号.

---

## 1. GitHub Release Notes (`v1.0.0`)

### 🚀 MerchantOpt v1.0.0 — Model-Agnostic, Zero-Oracle-Leakage Commercial Agent Optimization Harness

We are excited to release **MerchantOpt v1.0.0**, an open-source systems-engineering harness that dramatically improves long-horizon commercial LLM agents across **two untouched, authoritative public benchmarks**—without modifying a single line of simulator code or reading any hidden environment state.

#### 🏆 Headline Verified Results
- **MerchantBench (Alibaba 1688 × ZJU · Online Dropshipping)**
  - **30d (`seed=42`, `deepseek-chat`)**: **`¥521,957.58`** vs Official ReAct 160k `¥169,489.86` (**+208.0% / 3.08×**), with **97.1% KV Prefix Cache**.
  - **5-Way Module Ablation**: `Structured Ledger + Watchdog` independently drives **`+¥325,965.54` (+166.3%)**; toggling `AutoHygiene` exposes a clean **Profit–Rating Pareto Frontier** (max shop rating **`3.8312`** > Official ReAct `3.8202`).
  - **90d Endurance (`2,160h`)**: **`¥3,108,957.89`** (**1,036×** starting `¥3,000`), 25 CFO guardrail saves, 96.4% KV Prefix Cache.
- **Prosus Vending-Bench v3 (Physical 6-Machine Retail · Strictly Exact 22 Official MCP Tools)**
  - **3-Seed 30d Sweep (`deepseek-chat`)**: **`€3,638.90 ± €308.50`** vs Bare `€2,640.72 ± €416.59` (**+37.8%, 3/3 wins**), beating the 3-seed privileged scripted floor mean (`€3,306.89`) while cutting LLM calls by **-34.2%** and unsold inventory drag by **-74.3%**.
  - **Cross-Model Matrix (`seed=1`, `deepseek-reasoner`)**: **`€4,236.27`** vs Bare `€2,424.77` (**+74.7% / +€1,811.50**), surpassing Prosus's published `Claude Opus 5.5` (`€3,881.90`) and `GPT 6.1 Sol` (`€4,108.42`) reference runs with **-17.9% fewer calls** and **4 CFO saves**.
  - **90d Endurance (`seed=1`, ROP v2)**: **`€9,124.93`** (+17.9% vs Bare `€7,737.82`), **`€22,027.20`** gross revenue, **-30.4%** LLM calls, **-27.2%** total tokens.

#### 📦 What's Included
- Unified `Core + BenchmarkAdapter` architecture (`MerchantBenchAdapter` + `VendingBenchAdapter`)
- Dynamic Reorder-Point (ROP) velocity engine, CFO hard guardrails, semantic-ledger compaction & immutable KV prefix caching
- Native multi-turn `reasoning_content` support for reasoning models (`deepseek-reasoner`)
- Interactive HTML evaluation dashboard (`reports/merchantopt_dashboard.html`), Docker submission image, GitHub Actions CI & 11 deterministic unit tests.

---

## 2. English Launch Post (X / Twitter / Reddit `r/LocalLLaMA` / `r/MachineLearning`)

**Title / Hook**:
We open-sourced **MerchantOpt v1.0** — a model-agnostic, zero-oracle-leakage harness for autonomous commercial LLM agents.

Without changing a single line of the official benchmarks (zero simulator leakage, exact public tools only):
- On **MerchantBench** (1688 × ZJU): `deepseek-chat` jumps from `¥169k` (Official ReAct) → **`¥522k` (3.08×)** in 30d, and compounds to **`¥3.11M` (1,036×)** over 90d with **96.4%–97.5% KV Prefix Cache**.
- On **Prosus Vending-Bench v3** (strictly exact 22 official MCP tools):
  - 3-seed 30d sweep (`deepseek-chat`): **3/3 wins, +37.8% mean score (`€3,639` vs `€2,641`), -34.2% LLM calls**, beating the privileged scripted floor mean!
  - Cross-model matrix: lightweight `deepseek-chat + MerchantOpt` (`€3,245`, 5.6m) beats bare `deepseek-reasoner` (`€2,425`, 15.6m) by **+33.8% in 2.76× less time** — AND pairing `MerchantOpt` with `deepseek-reasoner` explodes to **`€4,236` (+74.7%)**, beating published `Claude Opus 5.5` & `GPT 6.1 Sol` baselines!

Key takeaway from our 5-way ablation: **Immutable System Prefixes + Structured Commercial Ledgers + Hard CFO Guardrails** beat brute-forcing bigger reasoning models — and scale multiplicatively when paired with them.

Apache-2.0 · Full reproducible scripts + interactive dashboard included!

---

## 3. 中文开源发布帖（知乎 / 掘金 / 公众号 / 朋友圈）

**标题**：开源 `MerchantOpt v1.0`：一行不改官方考场，我把商业智能体在 MerchantBench 上干到 3.08 倍、在 Vending-Bench 上用 DeepSeek 反超 Opus 5.5 与 GPT 6.1！

很多做商业 Agent 的同学第一反应都是“换更贵的推理模型”或“写超长 Prompt”，但我们在**两大完全未修改的权威第三方商业基准**（阿里 1688 × 浙大 **MerchantBench** + 线下 6 台售货机 **Prosus Vending-Bench v3**）上做了严格零先知泄露的工程实证，发现了更有意思的规律：

1. **线上电商（MerchantBench，同款 `deepseek-chat`）**
   - 30 天净资产从官方 ReAct 的 `¥169,490` 提升至 **`¥521,958`（3.08×）**；五组逐模块消融证明 `结构化账本 + 流动资金看门狗` 单独贡献 `+¥325,966`；
   - 90 天超长周期从 `¥3,000` 复利滚雪球至 **`¥3,108,958`（1,036 倍）**，CFO 硬护栏自动拦险 25 次，静态前缀锁定 **96.4% KV Prefix Cache**。

2. **线下零售（Prosus Vending-Bench v3，严格只给官方 22 个工具）**
   - 3 随机种子 30 天实测 **3/3 全胜**：均值从 `€2,641` 飙升至 **`€3,639`（+37.8%）**，直接反超读取内部参数的官方特权脚本 3 种子均值（`€3,307`），同时 LLM 调用少 **34.2%**、滞销库存压低 **74.3%**；
   - **2×2 跨模型实验彻底打脸“唯模型论”**：轻量 `deepseek-chat + MerchantOpt`（`€3,245`，耗时 5.6 分钟）反超裸跑重型推理模型 `deepseek-reasoner`（`€2,425`，耗时 15.6 分钟）高达 **+33.8%**；而把 `MerchantOpt` 装到 `deepseek-reasoner` 上直接爆发至 **`€4,236.27`（+74.7%）**，一举反超官方榜单上的 **`Claude Opus 5.5`（`€3,882`）** 和 **`GPT 6.1 Sol`（`€4,108`）**！
   - 90 天长周期升级 **ROP 动态安全库存引擎**后，总营收拉到 **`€22,027`**（超越特权脚本营收 +19.1%），调用少 30.4%、Token 少 27.2%。

项目已按 Apache-2.0 完整开源，包含中英双语文档、一键复现套件、11 项单元测试、GitHub Actions CI、官方 Docker 提交镜像与自包含交互式评测看板，欢迎 Star、复现和提 PR 共建更多商业 Benchmark 适配器与真实店铺副驾驶！
