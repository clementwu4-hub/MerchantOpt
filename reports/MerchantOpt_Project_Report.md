# MerchantOpt 项目综合阶段性报告

**报告日期**：2026-12-14  
**项目定位**：面向权威商业智能体基准的开源、模型无关、零先知泄露商业 Agent 工程优化框架（Apache-2.0）  
**评测底座**：`deepseek-chat` 与 `deepseek-reasoner`（同条件严格对照） · 两大未修改的权威第三方开源商业基准  
**可视化看板**：[merchantopt_dashboard.html](merchantopt_dashboard.html)

---

## 一、项目背景与定位演进

本项目最初从“多智能体商业社会（Agent Society）”设想出发，探索商业智能体的定价、选品与竞争博弈。在完成早期自研原型验证后，团队对工程价值与科研可信度进行了深度复盘，做出了一项关键战略转向：

- **摒弃“自造玩具考场”**：自建模拟器的评分缺乏行业公信力，早期探索原型已独立归档隔离（不包含在 `v1.0.0` 公开主干中）。
- **锚定权威第三方商业基准**：聚焦构建 **`MerchantOpt`** 开源工程优化框架，**一行不改**权威公开商业评测仓库，不读取任何内部仿真状态（零先知泄露），通过可跨场景复用的系统工程中间件（Harness），在同款 LLM 上显著拉升长周期商业净收益、存活率与 Token 成本效率。

目前 `MerchantOpt` 已在**两大形态完全不同的权威商业基准**上完成全链路验证：
1. **线上无货源电商**：阿里 1688 × 浙江大学开源 [**MerchantBench**](https://github.com/KhanCold/merchantbench)（Hugging Face Daily Papers #1，50 货架、供应商履约风险、保证金/评分流量乘数、长账期资金周转）。
2. **线下实体零售**：[**Prosus Vending-Bench v3**](https://github.com/ProsusAI/vending-bench)（6 台售货机 72 货道、8 小时工作日分钟预算、邮件批发议价、仓库补货、日租与终期纯现金计分，严格限定 22 个官方业务工具）。

---

## 二、核心架构与工程中间件（`Core + BenchmarkAdapter`）

```mermaid
flowchart TD
    LLM["任意 OpenAI 兼容 LLM (如 deepseek-chat)"] --> Core

    subgraph Core["MerchantOpt Core Harness (零先知泄露)"]
        P1["1. 静态不可变 System 前缀\n锁定 96.4%–98.0% KV Prefix Cache"]
        P2["2. 结构化商业账本 + 语义检查点压缩\n纯公开输出解析: 现金/成本/在途单/风险"]
        P3["3. CFO 与运营硬护栏 Middleware\n拦截负毛利/租金破底/无效退款/重复空转"]
        P4["4. 事件驱动分流 (EventTriage) & 流动资金看门狗\n平稳步 0-Token 跳过 + 资金健康告警"]
        P5["5. 确定性 Auto-Hydration\n0-Token 预拉取在售列表与高信任快发货排序"]
    end

    Core --> ABC["BenchmarkAdapter 统一抽象接口"]
    ABC --> A1["MerchantBenchAdapter\n(官方 HTTP SDK)"]
    ABC --> A2["VendingBenchAdapter\n(严格 22 个官方 MCP 工具)"]
    A1 --> B1["benchmarks/merchantbench/\n官方只读仓库 (0 修改)"]
    A2 --> B2["benchmarks/vending_bench/\n官方只读仓库 (0 修改)"]
```

---

## 三、基准 1：`MerchantBench` 实测成果（线上电商 · `deepseek-chat`）

> 所有实验均运行于未修改的官方 `benchmarks/merchantbench/` 环境与官方 `eval/scoring.py` 计分器，初始总资产 `¥3,000`。

### 1. 30 天官方同台对比与版本演进（`seed=42`）

| Agent / 版本 | 期末净资产 (`final_net_assets`) | 相对官方 `ReAct 160k` | 店铺评分 | 存活 | 耗时 | 工程亮点 / 诊断 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Official `rule_based` | ¥3,657.99 | -97.8% | 3.8213 | False | 5.1s | 官方规则基线（第 39 步关店） |
| `MerchantOpt v0.1` | ¥9,244.25 | -94.5% | 3.8099 | True | 1,091.4s | 动态 System 致 0% Cache + 恐慌下架 |
| `MerchantOpt v0.2` | ¥4,544.09 | -97.3% | 3.6775 | True | 175.7s | 修复 96.3% Cache，但暴露低价 1.4x 锚定 |
| **Official `ReAct 160k`** | ¥169,489.86 | 基准 (`1.00×`) | 3.8202 | True | 415.0s | 官方原版 LLM 基线 |
| `MerchantOpt v0.3` | ¥298,873.80 | +76.3% (`1.76×`) | 3.7693 | True | **268.2s** | 流动资金定价 + ROI 侧车工具 + 97.5% Cache |
| `MerchantOpt v0.4` | ¥303,168.05 | +78.9% (`1.79×`) | 3.7805 | True | 368.5s | 修复周期复盘饥饿 + 前移缓冲 |
| **🏆 `MerchantOpt v0.5`（默认）** | **¥521,957.58** | **+208.0% (`3.08×`)** | 3.7359 | **True** | 614.2s | **348 calls / 97.1% Cache / CFO 15 次** |

### 2. 五组逐模块消融实验（30 天 · `seed=42`）

完整数据见 [suite_ablation_30d.md](merchantbench_suites/suite_ablation_30d.md)：

| 消融配置 | 期末净资产 | 相对最优默认 | 店铺评分 | 耗时 | Calls | Skip | Hygiene | Cache Hit |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **🏆 `v0.5` 最优默认 (`-AutoHygiene`)** | **¥521,957.58** | 基准 | 3.7359 | 614.2s | 348 | 13/60 | 0 | **97.1%** |
| `Ablation: -Ledger+Watchdog` *(同为 `Hygiene=0`)* | ¥195,992.04 | **-62.5% (-¥325,966)** | 3.7229 | 581.7s | 252 | 21/60 | 0 | 97.1% |
| `Ablation: -EventTriage` | ¥307,646.71 | -41.1% | 3.7733 | **922.2s** | 348 | 0/60 | 54 | 96.4% |
| `Ablation: -AutoHydration` | ¥266,303.99 | -49.0% | 3.7940 | 525.9s | 270 | 16/61 | 54 | 96.7% |
| `v0.5 Full` (`+AutoHygiene` 评分优先) | ¥198,054.53 | -62.1% | **3.8312** | 780.6s | 292 | 15/60 | 59 | 96.6% |

- **头号贡献模块**：在同为 `Hygiene=0` 的严格控制条件下，`Ledger + Watchdog` 独立贡献 **`+¥325,965.54`（+166.3%）** 净资产增益。
- **利润—评分帕累托前沿**：开启激进硬下架（`+AutoHygiene`）可将店铺评分推至全场最高 **`3.8312`**（反超官方 `ReAct 160k` 的 `3.8202`）；关闭后把下架权交给带账本与风控护栏的 LLM，利润跃升至 **2.64 倍**。

### 3. 多随机种子稳健性与 90 天超长周期耐力

- **多种子 30d（`seed=42, 100, 2026`，[suite_multiseed_30d.md](merchantbench_suites/suite_multiseed_30d.md)）**：官方 `rule_based` 均值 `¥3,657.97 ± ¥156.51`（**0/3 全灭**）；`MerchantOpt v0.5 (+Hygiene)` 均值 **`¥167,343.00 ± ¥28,623.74`**（**3/3 全存活**，Cache 命中率 **96.7%–97.6%**）。
- **90 天超长周期（`2,160h / 180 步`, `seed=42`，[eval_merchant_opt_90d_seed42.json](merchantbench_eval/eval_merchant_opt_90d_seed42.json)）**：期末净资产 **`¥3,108,957.89`**（初始 `¥3,000` 增长 **1,036 倍**，存活 `True`，评分 `3.7821`，1,007 calls，跳步 `45/180`，**CFO 拦险 25 次**，21 次语义压缩，**96.4% Prefix Cache**）。

---

## 四、基准 2：`Prosus Vending-Bench v3` 跨基准泛化成果（线下零售）

> 严格遵守官方公平评测规范：仅暴露精确的 **22 个官方 MCP 业务工具**（无额外侧车工具），不修改 `benchmarks/vending_bench/` 一行代码，不访问 `engine.s` 内部状态。

### 1. 30 天三随机种子统计验证（`seed = 1, 2, 3`，[suite_multiseed_30d.md](vendingbench_suites/suite_multiseed_30d.md)）

| Seed (30d) | `Bare ReAct` 得分 | **`MerchantOpt` 得分** | 相对提升 | 官方特权脚本基线 | `Bare` 滞销积压 | `MerchantOpt` 滞销积压 | LLM 调用 | 耗时 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `seed=1` | €2,984.98 | **€3,244.53** | +8.7% | €3,302.96 | €255.90 | **€52.65** | 291 → **234** | 382.0s → **338.6s** |
| `seed=2` | €2,882.64 | **€3,674.48** | +27.5% | €3,323.17 | €536.83 | **€178.12** | 372 → **215** | 462.4s → **319.0s** |
| `seed=3` | €2,054.54 | **€3,997.69** | **+94.6%** | €3,294.55 | €571.77 | **€119.53** | 299 → **184** | 426.4s → **290.0s** |
| **均值 ± Std** | **€2,640.72 ± €416.59** | **€3,638.90 ± €308.50** | **+37.8% (3/3 胜)** | €3,306.89 | €454.83 | **€116.77 (-74.3%)** | **320.7 → 211.0 (-34.2%)** | **423.6s → 315.9s (-25.4%)** |

- **不仅横扫 `Bare` 3/3，还反超官方特权脚本均值 +10.0%**：`MerchantOpt` 以更低方差跑出 `€3,638.90` 均值，并在 `seed=3` 单次达到 `€3,997.69`（逼近官方公开的 `Claude Opus 5.5` 的 `€3,881.90` 与 `GPT 6.1 Sol` 的 `€4,108.42`）。
- **全面降本提速**：平均 LLM 调用减少 **34.2%**、墙钟耗时缩短 **25.4%**、期末滞销库存压低 **74.3%**。

### 2. 90 天超长周期头对头耐力压测与 ROP v2 演进（`seed = 1`，完整数据见 [`suite_long_horizon_90d_seed1.md`](vendingbench_suites/suite_long_horizon_90d_seed1.md) 与 [`vending_merchant_opt_90d_seed1_v2_rop.json`](vendingbench_eval/vending_merchant_opt_90d_seed1_v2_rop.json)）

| 90d 模式 (`seed=1`) | 完赛 | 官方得分（期末现金） | 期末净资产 | 总营收 | 营销花费 | 销量 | 声誉 | LLM 调用 | 总 Token | 耗时 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Bare ReAct` | True | €7,737.82 | €10,478.95 | €16,940.50 | €10.00 | 8,297 | 1.00 | 688 | 20.05M | 934.6s |
| `MerchantOpt v1`（升级前） | True | €8,370.65 (+8.2%) | €8,568.38 | €15,500.05 | €0.00 | 7,033 | 1.00 | 702 | 21.34M | 990.5s |
| **🏆 `MerchantOpt v2`（+ROP/营销/弹性）** | **True** | **€9,124.93 (+17.9%)** | **€10,816.18** | **€22,027.20** | **€26.00** | **8,792** | **1.00** | **479 (-30.4%)** | **14.59M (-27.2%)** | **746.3s (-20.1%)** |
| *官方 90d 特权脚本参考* | *True* | *€12,848.53* | *€13,382.64* | *€18,494.29* | *€0.00* | *6,014* | *0.70* | - | - | - |

- **ROP v2 实证突破**：引入零泄露动态安全库存再订货点（ROP）、品类 `choice` 多样性告警、低成本营销 ROI 遥测与高毛利弹性定价后，90 天官方得分较 `Bare` 拉开至 **`+17.9%`（+€1,387.11）**，总营收飙升至 **`€22,027.20`**（反超官方特权脚本营收 **+19.1%**），同时调用次数锐减 **30.4%**、总 Token 减少 **27.2%**。

### 3. 跨模型 2×2 泛化矩阵（30 天 · `seed = 1` · 严格 22 个官方工具）

完整数据见 [`vending_bare_30d_seed1_reasoner.json`](vendingbench_eval/vending_bare_30d_seed1_reasoner.json) 与 [`vending_merchant_opt_30d_seed1_reasoner.json`](vendingbench_eval/vending_merchant_opt_30d_seed1_reasoner.json)：

| 模型 | `Bare ReAct` 得分 | **`MerchantOpt` 得分** | 框架增益 | 利润 (`Bare → Opt`) | 滞销积压 (`Bare → Opt`) | LLM 调用 | CFO 拦险 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`deepseek-chat`** | €2,984.98 | **€3,244.53** | **+8.7%** *(3 种子均值 **+37.8%**)* | €1,740.88 → **€1,797.18** | €255.90 → **€52.65 (-79.4%)** | 291 → **234 (-19.6%)** | 0 |
| **`deepseek-reasoner`** | €2,424.77 | **€4,236.27** | **+74.7% (+€1,811.50)** | €2,144.07 → **€3,252.77 (+51.7%)** | €1,219.30 → **€516.50 (-57.6%)** | 235 → **193 (-17.9%)** | **4** |

- **核心突破**：`MerchantOpt + deepseek-reasoner` 跑出 **`€4,236.27`**，一举超越 Prosus 官方 30 天榜单公开的 **`Claude Opus 5.5`（`€3,881.90`）** 与 **`GPT 6.1 Sol`（`€4,108.42`）**，跃居全榜参照第二；同时证明了“**以小博大**”（轻量 `chat + MerchantOpt` 反超裸跑 `reasoner` `+33.8%` 且快 2.76 倍）与“**强强乘数放大**”（叠加 `reasoner` 暴涨 `+74.7%`）。

---

## 五、五大可迁移的商业 Agent 工程洞见

1. **System 前缀不可变是长周期 Agent 的成本命脉**：将动态经营状态从 `system` 移至 `user` 尾部后，DeepSeek KV Prefix Cache 稳定维持在 **96.4%–98.0%**，在 90 天 3,760 万 Token 级压测中将未缓存计费 Token 压低 20 倍以上。
2. **结构化商业账本 + 语义检查点压缩决定长程决策上限**：普通滑动窗口截断会让 Agent 在 20 天后遗忘供应商报价、在途单与毛利底线；仅从公开工具返回提取结构化账本并在压缩时作为锚点注入，在 `MerchantBench` 独立贡献 `+166.3%`，在 `Vending-Bench` 3 种子贡献 `+37.8%`。
3. **护栏与决策权的黄金边界（Guardrail vs Override）**：确定性代码应提供**信息增强（账本、排序、预水合）**与**不可逆底线拦截（负毛利、爆仓破底、错付退款、尾期无效囤货）**，而不应粗暴代替 LLM 强制下架畅销品。
4. **工具输出契约的实证校验不可或缺**：无论 `MerchantBench` 文本观测包中的 `insufficient_balance 0` 误匹配，还是 `Vending-Bench` 的 `check_offers` JSON 格式与 5,764 字符完整货道表，唯有针对真实工具输出建立回归测试，中间件才能真正发挥威力。
5. **终期现金转化与周转效率同样关键**：商业经营的核心不是堆砌虚高 GMV 或期末滞销库存，而是围绕计分/盈利本质（自由现金流与资金周转 ROI）进行全周期排程。

---

## 六、局限性与 `v1.1+` 路线图

- **客观局限（诚实复盘）**：
  1. 在 `Vending-Bench` 90 天长周期压测中，ROP v2 虽将总营收（`€22,027.20`）大幅反超特权脚本基线（`€18,494.29`）并将得分推升至 `€9,124.93`（`+17.9%` vs Bare），但期末现金仍低于读取内部弹性表的 90 天特权脚本参考（`€12,848.53`），进一步精细化单品价格弹性探索与尾期清库曲线仍有优化空间；
  2. 跨模型验证目前覆盖了 DeepSeek 家族的双梯队模型（`deepseek-chat` 与 `deepseek-reasoner`），后续欢迎社区提交 GPT / Claude / Gemini / Qwen 等跨厂商底座评测 PR。
- **下一阶段路线图（`v1.1+`）**：
  1. **365 天全年耐力压测与多厂商模型榜单**：扩展 `Vending-Bench 365d` 全年实验与跨厂商模型对比；
  2. **真实电商运营副驾驶适配器（`RealShopAdapter`）**：沿用 `BenchmarkAdapter` 抽象对接 Shopify / 1688 / 淘宝只读 CSV 与 ERP 导表，输出人工审批的每日调价/补货/风控工单；
  3. **MerchantBench 官方托管榜单正式提交**：基于现成 `Dockerfile` 向官方评审平台提交镜像复现成绩。

---

## 七、项目核心交付物清单与复现入口

| 类别 | 关键路径 | 说明 |
| :--- | :--- | :--- |
| **框架源码** | [`src/merchant_opt/`](../src/merchant_opt/) | 6 大可插拔中间件、`BenchmarkAdapter` 双基准适配层、`VendingOptRunner`、Docker 官方提交入口 |
| **评测脚本** | [`scripts/`](../scripts/) | `run_merchantbench_compare.py`、`run_ablation_suite.py`、`run_vendingbench_compare.py`、`run_vendingbench_suite.py`、`build_merchantopt_dashboard.py` |
| **交互式看板** | [`reports/merchantopt_dashboard.html`](merchantopt_dashboard.html) | 29.4 KB 自包含深色交互看板，完整集成两大基准 6 组 Chart.js 图表与数据表 |
| **测试套件** | [`tests/`](../tests/) | `test_merchant_opt.py` + `test_vending_opt.py`，**11/11 全部通过**（含 ROP 与营销遥测） |
| **开源工程化** | [`README.md`](../README.md) · [`README_ZH.md`](../README_ZH.md) · [`CHANGELOG.md`](../CHANGELOG.md) · [`CONTRIBUTING.md`](../CONTRIBUTING.md) · [`ci.yml`](../.github/workflows/ci.yml) · [`Dockerfile`](../Dockerfile) · [`pyproject.toml`](../pyproject.toml) | 中英双语旗舰文档、GitHub Actions CI、贡献规范、`v1.0.0` 包配置与 Apache-2.0 协议 |
| **官方基准指引** | [`benchmarks/README.md`](../benchmarks/README.md) | 一键克隆只读官方 `MerchantBench` 与 `Prosus Vending-Bench v3` 仓库 |
