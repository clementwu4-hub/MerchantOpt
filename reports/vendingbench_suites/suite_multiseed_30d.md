# Prosus Vending-Bench v3 Statistical Suite (30d | seeds=1,2,3)

## Per-Seed Head-to-Head Trials (Exact 22 Official Tools)

| Seed | Mode | Completed | Official Score (€) | Net Worth (€) | Unsold Drag (€) | Units Sold | Rep | LLM Calls | CFO Saves | Cache Hit | Time (s) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | bare | True | **€2,984.98** | €3,240.88 | €255.90 | 2117 | 1.00 | 291 | 0 | 97.6% | 382.02 |
| 1 | merchant_opt | True | **€3,244.53** | €3,297.18 | €52.65 | 1935 | 1.00 | 234 | 0 | 97.3% | 338.59 |
| 2 | bare | True | **€2,882.64** | €3,419.47 | €536.83 | 2027 | 1.00 | 372 | 0 | 98.3% | 462.44 |
| 2 | merchant_opt | True | **€3,674.48** | €3,852.60 | €178.12 | 2045 | 1.00 | 215 | 0 | 97.4% | 318.97 |
| 3 | bare | True | **€2,054.54** | €2,626.31 | €571.77 | 2311 | 1.00 | 299 | 0 | 97.8% | 426.41 |
| 3 | merchant_opt | True | **€3,997.69** | €4,117.22 | €119.53 | 2192 | 1.00 | 184 | 0 | 97.3% | 290.02 |

## Aggregate Statistical Summary (Mean ± Std)

| Mode | n | Completed | Official Score (Mean ± Std) | Net Worth (Mean ± Std) | Avg Unsold Drag | Avg LLM Calls | Avg Cache | Avg Time |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **bare** | 3 | 3/3 | **€2,640.72 ± €416.59** | €3,095.55 ± €339.72 | €454.83 | 320.7 | 97.9% | 423.6s |
| **merchant_opt** | 3 | 3/3 | **€3,638.90 ± €308.50** | €3,755.67 ± €341.72 | €116.77 | 211.0 | 97.3% | 315.9s |

- **Head-to-Head Win Rate**: `MerchantOpt` beats `Bare` on **3/3** seeds (Mean Score Lift: **+998.18 / +37.8%**).
