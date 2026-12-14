# MerchantOpt Official MerchantBench Evaluation (ABLATION | 30d)

| Run Label | Seed | Final Net Assets | Net Profit | Shop Rating | Alive | Time (s) | Calls | Skip | Hygiene | Cache Hit % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| MerchantOpt v0.5 (Full) | 42 | **¥198,054.53** | 195054.53 | 3.8312 | True | 780.64 | 292 | 15/60 | 59 | 96.6% |
| Ablation: -AutoHygiene | 42 | **¥521,957.58** | 518957.58 | 3.7359 | True | 614.15 | 348 | 13/60 | 0 | 97.1% |
| Ablation: -AutoHydration | 42 | **¥266,303.99** | 263303.99 | 3.794 | True | 525.9 | 270 | 16/61 | 54 | 96.7% |
| Ablation: -EventTriage | 42 | **¥307,646.71** | 304646.71 | 3.7733 | True | 922.22 | 348 | 0/60 | 54 | 96.4% |
| Ablation: -Ledger+Watchdog | 42 | **¥195,992.04** | 192992.04 | 3.7229 | True | 581.7 | 252 | 21/60 | 0 | 97.1% |
