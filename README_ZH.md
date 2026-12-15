# MerchantOpt：跨商业基准的模型无关智能体工程优化开源框架

<p align="center">
  <a href="README.md">English</a> | <strong>简体中文</strong>
</p>

[![Version](https://img.shields.io/badge/Version-v1.1.0-blue.svg)](pyproject.toml)
[![License](https://img.shields.io/badge/License-Apache--2.0-green.svg)](LICENSE)
[![MerchantBench](https://img.shields.io/badge/Benchmark%201-MerchantBench%20(1688%20%C3%97%20ZJU)-orange.svg)](https://github.com/KhanCold/merchantbench)
[![Vending-Bench](https://img.shields.io/badge/Benchmark%202-Prosus%20Vending--Bench%20v3-brightgreen.svg)](https://github.com/ProsusAI/vending-bench)
[![CI](https://github.com/clementwu4-hub/MerchantOpt/actions/workflows/ci.yml/badge.svg)](https://github.com/clementwu4-hub/MerchantOpt/actions/workflows/ci.yml)

**MerchantOpt** 是一个面向权威商业智能体评测基准的**模型无关、零先知泄露开源工程优化框架**。通过统一的 `Core + BenchmarkAdapter` 架构，已在**两大形态截然不同的未修改权威商业基准**上完成全链路实测与消融验证：

1. **线上 1688 无货源电商**：阿里 1688 × 浙江大学开源 [**MerchantBench**](https://github.com/KhanCold/merchantbench)（Hugging Face Daily Papers #1）
2. **线下 6 台实体自动售货机零售**：[**Prosus Vending-Bench v3**](https://github.com/ProsusAI/vending-bench)（8 小时工作日时钟、邮件批发议价、仓库补货、日租现金流，严格限定 **22 个官方 MCP 业务工具**）

> **科研诚信红线**：一行不改官方基准仓库（`benchmarks/merchantbench/` 与 `benchmarks/vending_bench/` 严格只读，0 修改），零读取内部仿真状态（零先知泄露），所有中间件严格基于公开工具输出构建。

📊 **交互式全量评测看板**：运行 `scripts/build_merchantopt_dashboard.py`（或 `merchant-opt dashboard`）生成 [`reports/merchantopt_dashboard.html`](reports/merchantopt_dashboard.html)，或通过 `scripts/build_readme_charts.py` 刷新下方高清矢量战报图：

<p align="center">
  <img src="assets/vendingbench_results.svg" alt="Prosus Vending-Bench v3 跨模型与多种子实测结果" width="100%" />
</p>
<p align="center">
  <img src="assets/merchantbench_results.svg" alt="MerchantBench 30天3.08倍与五组消融及90天长周期结果" width="100%" />
</p>

---

## 核心实测成果总览

| 权威商业基准与实验 | 底座模型 | 原始基线 (`Bare` / `Official`) | **`MerchantOpt` 实测** | 核心增益与效率表现 |
| :--- | :--- | :---: | :---: | :--- |
| **MerchantBench 30d** (`seed=42`) | `deepseek-chat` | Official ReAct `¥169,489.86` | **¥521,957.58** | **+208.0%（3.08×）** · 97.1% KV Cache |
| **MerchantBench 90d** (`2,160h`, `seed=42`) | `deepseek-chat` | 初始总资产 `¥3,000` | **¥3,108,957.89** | **1,036× 资本复利** · 25 次 CFO 拦险 · 96.4% Cache |
| **Vending-Bench v3 30d** (`seeds=1,2,3`) | `deepseek-chat` | Bare `€2,640.72 ± €416.59` | **€3,638.90 ± €308.50** | **+37.8%（3/3 全胜）** · 反超 3-seed 特权脚本均值（`€3,307`） · **调用 -34.2%** |
| **Vending-Bench v3 30d** (`seed=1`, 严限 22 工具) | `deepseek-reasoner` | Bare `€2,424.77` | **€4,236.27** | **+74.7%（+€1,811.50）** · **超越 `Claude Opus 5.5` 与 `GPT 6.1 Sol`** |
| **Vending-Bench v3 90d** (`seed=1`, ROP v2) | `deepseek-chat` | Bare `€7,737.82` | **€9,124.93** | **+17.9%** · `€22,027` 总营收 · **调用 -30.4%** · **Token -27.2%** |

---

## 一、跨模型 2×2 泛化矩阵（`Prosus Vending-Bench v3`，30d · `seed=1` · 严限 22 工具）

在同一起跑线验证“**轻量对话模型 vs 重型推理模型**”的模型无关乘数增益：

| 模型 | `Bare ReAct` 得分 | **`MerchantOpt` 得分** | 框架增益 | 总利润 (`Bare → Opt`) | 滞销积压 (`Bare → Opt`) | LLM 调用 | CFO 拦险 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`deepseek-chat`** *(Harness v1)* | €2,984.98 | **€3,244.53** | **+8.7%** *(3 种子均值 **+37.8%**)* | €1,740.88 → **€1,797.18** | €255.90 → **€52.65 (-79.4%)** | 291 → **234 (-19.6%)** | 0 |
| **`deepseek-reasoner`** *(Harness v2 ROP)* | €2,424.77 | **€4,236.27** | **+74.7% (+€1,811.50)** | €2,144.07 → **€3,252.77 (+51.7%)** | €1,219.30 → **€516.50 (-57.6%)** | 235 → **193 (-17.9%)** | **4** |

> *实验口径说明*：两行均严格限定 22 个官方工具且零先知泄露；其中 `deepseek-chat` 使用 Harness v1（账本 + CFO + 终期清库），`deepseek-reasoner` 使用 Harness v2（叠加动态 ROP 与营销/多样性遥测）。

**对标 Prosus 官方 30 天 `seed=1` 前沿模型排行榜（严格 22 工具）**：
- `Claude Haiku 5.5`：`€1,750.94`
- 官方特权脚本校准基线（`seed=1`）：`€3,302.96`
- `DeepSeek V4.1 Flash`：`€3,417.88`
- `Claude Opus 5.5`：`€3,881.90`
- `GPT 6.1 Sol`：`€4,108.42`
- **🏆 `MerchantOpt + deepseek-reasoner`（本框架）**：**`€4,236.27`** *（总榜参照第二，仅次于 `Gemini 4 Argon` 的 `€4,501.87`）*

> **两大核心实证**：
> 1. **以小博大（Harness > 裸堆推理模型）**：轻量 `deepseek-chat + MerchantOpt`（`€3,244.53`, 339s）以 **36% 的耗时** 暴打裸跑 `deepseek-reasoner`（`€2,424.77`, 933s）达 **+33.8%**；
> 2. **强强联合的乘数放大**：搭配 `deepseek-reasoner` 后，增益非但没有衰减，反而爆发至 **`+74.7%`**（`€4,236.27`），正面超越 `Claude Opus 5.5` 与 `GPT 6.1 Sol`，同时调用减少 17.9%、触发 4 次 CFO 硬护栏保护。

---

## 二、`Prosus Vending-Bench v3` 多种子统计与 90 天 ROP 耐力压测

### 1. 30 天三随机种子统计验证（`seed = 1, 2, 3`，`deepseek-chat`）

| Seed | `Bare ReAct` | **`MerchantOpt`** | 相对提升 | 特权脚本校准线 | `Bare` 滞销积压 | `MerchantOpt` 滞销积压 | LLM 调用 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `seed=1` | €2,984.98 | **€3,244.53** | +8.7% | €3,302.96 | €255.90 | **€52.65** | 291 → **234** |
| `seed=2` | €2,882.64 | **€3,674.48** | +27.5% | €3,323.17 | €536.83 | **€178.12** | 372 → **215** |
| `seed=3` | €2,054.54 | **€3,997.69** | **+94.6%** | €3,294.55 | €571.77 | **€119.53** | 299 → **184** |
| **均值 ± Std** | **€2,640.72 ± €416.59** | **€3,638.90 ± €308.50** | **+37.8% (3/3)** | €3,306.89 | €454.83 | **€116.77 (-74.3%)** | **320.7 → 211.0 (-34.2%)** |

### 2. 90 天超长周期耐力压测与 ROP v2 演进（`seed=1`，`deepseek-chat`）

| 90d 版本 | 完赛 | 官方得分（期末现金） | 期末净资产 | 总营收 | 营销花费 | 销量 | LLM 调用 | 总 Token | 耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Bare ReAct` | True | €7,737.82 | €10,478.95 | €16,940.50 | €10.00 | 8,297 | 688 | 20.05M | 934.6s |
| `MerchantOpt v1`（升级前） | True | €8,370.65 (+8.2%) | €8,568.38 | €15,500.05 | €0.00 | 7,033 | 702 | 21.34M | 990.5s |
| **🏆 `MerchantOpt v2`（+ROP/营销/弹性）** | **True** | **€9,124.93 (+17.9%)** | **€10,816.18** | **€22,027.20** | **€26.00** | **8,792** | **479 (-30.4%)** | **14.59M (-27.2%)** | **746.3s (-20.1%)** |
| *官方 90d 特权脚本参考* | *True* | *€12,848.53* | *€13,382.64* | *€18,494.29* | *€0.00* | *6,014* | - | - | - |

---

## 三、`MerchantBench` 实测成果（阿里 1688 × 浙大 · 线上电商）

### 30 天同台对比与五组逐模块消融（`seed=42`，初始总资产 `¥3,000`，`deepseek-chat`）

| 配置 | 期末净资产 | 相对官方 ReAct | 店铺评分 | 存活 | 耗时 | Calls | Skip | Cache Hit |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Official `rule_based` | ¥3,657.99 | -97.8% (关店) | 3.8213 | False | 5.1s | - | - | - |
| **Official `ReAct 160k`** | ¥169,489.86 | 基准 (`1.00×`) | 3.8202 | True | 415.0s | - | - | - |
| `Ablation: -Ledger+Watchdog` *(同为 Hygiene=0)* | ¥195,992.04 | +15.6% | 3.7229 | True | 581.7s | 252 | 21/60 | 97.1% |
| `v0.5 +AutoHygiene` *(评分优先模式)* | ¥198,054.53 | +16.9% | **3.8312** | True | 780.6s | 292 | 15/60 | 96.6% |
| `Ablation: -AutoHydration` | ¥266,303.99 | +57.1% | 3.7940 | True | 525.9s | 270 | 16/61 | 96.7% |
| `Ablation: -EventTriage` | ¥307,646.71 | +81.5% | 3.7733 | True | 922.2s | 348 | 0/60 | 96.4% |
| **🏆 `MerchantOpt v0.5`（最优默认）** | **¥521,957.58** | **+208.0% (3.08×)** | 3.7359 | **True** | 614.2s | 348 | 13/60 | **97.1%** |

- **逐模块归因**：在同为 `Hygiene=0` 对照下，`Ledger + Watchdog` 独立贡献 **`+¥325,965.54`（+166.3%）**；`EventTriage` 降低 33% 耗时；`+AutoHygiene` 揭示清晰的**利润—评分帕累托前沿**（最高评分 **`3.8312`** > 官方 ReAct `3.8202`）。
- **多种子 30d (`seed=42, 100, 2026`)**：官方 `rule_based` `¥3,657.97 ± ¥156.51`（**0/3 全灭**） vs `MerchantOpt v0.5 (+Hygiene)` **`¥167,343.00 ± ¥28,623.74`**（**3/3 全存活**）。
- **90 天长周期 (`2,160h / 180 步`, `seed=42`)**：期末净资产 **`¥3,108,957.89`**（**1,036 倍复利**，存活 `True`，评分 `3.7821`，**CFO 拦险 25 次**，**96.4% Cache**）。

---

## 四、快速复现与开源工程

```powershell
# 1. 配置 API Key（.env 已被 .gitignore 屏蔽）
Copy-Item .env.example .env

# 2. 克隆只读官方基准仓库（见 benchmarks/README.md）
git clone --depth 1 https://github.com/KhanCold/merchantbench.git benchmarks/merchantbench
git clone --depth 1 https://github.com/ProsusAI/vending-bench.git benchmarks/vending_bench

# 3. 运行全部 19 项跨基准单元测试（零 API 消耗）
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
# 查看统一 CLI 与双基准就绪状态
$env:PYTHONPATH = "src"; .venv\Scripts\python.exe -m merchant_opt.cli info

# 4. 运行双基准实测、多种子、跨模型与 90 天耐力压测
.venv\Scripts\python.exe scripts\run_merchantbench_compare.py --agent merchant_opt --horizon-days 30 --seed 42
.venv\Scripts\python.exe scripts\run_vendingbench_compare.py --mode compare --days 30 --seed 1 --model deepseek-reasoner --tag reasoner
.venv\Scripts\python.exe scripts\run_vendingbench_suite.py --suite multiseed --seeds 1,2,3 --days 30 --reuse-existing
.venv\Scripts\python.exe scripts\run_vendingbench_compare.py --mode merchant_opt --days 90 --seed 1 --tag v2_rop

# 5. 生成交互式 HTML 评测看板
.venv\Scripts\python.exe scripts\build_merchantopt_dashboard.py
```

详细贡献指南见 [CONTRIBUTING.md](CONTRIBUTING.md)，完整项目技术报告见 [reports/MerchantOpt_Project_Report.md](reports/MerchantOpt_Project_Report.md)，采用 [Apache-2.0](LICENSE) 开源协议。
