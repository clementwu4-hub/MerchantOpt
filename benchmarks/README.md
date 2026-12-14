# Official Read-Only Commercial Benchmarks

`MerchantOpt` never modifies third-party benchmarks. Clone the official repositories into this directory before running live evaluations:

```bash
# 1. MerchantBench (Alibaba 1688 x Zhejiang University)
git clone --depth 1 https://github.com/KhanCold/merchantbench.git benchmarks/merchantbench

# 2. Prosus Vending-Bench v3
git clone --depth 1 https://github.com/ProsusAI/vending-bench.git benchmarks/vending_bench
```

Both directories are ignored by `.gitignore` so upstream benchmark commits remain completely decoupled from `MerchantOpt`.
