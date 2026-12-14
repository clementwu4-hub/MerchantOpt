# Official MerchantBench-compatible submission container for MerchantOpt.
# Prerequisite: clone official MerchantBench into benchmarks/merchantbench first
#   (see benchmarks/README.md) so the public SDK is available locally.
# Build from repository root:
#   docker build -t merchant-opt:v1.0 .
FROM python:3.11-slim

WORKDIR /app

# Install minimal agent runtime dependencies
RUN pip install --no-cache-dir "requests>=2.31" "openai>=1.40" "python-dotenv>=1.0"

# Copy MerchantOpt harness and vendored official public MerchantBench SDK
COPY src/merchant_opt /app/src/merchant_opt
COPY benchmarks/merchantbench/agent/sdk /app/sdk

ENV PYTHONPATH=/app/src:/app
ENV PYTHONUNBUFFERED=1

# Credentials (OPENAI_API_KEY, OPENAI_BASE_URL, MODEL_NAME) and MerchantBench
# runtime env vars (MERCHANTBENCH_BASE_URL, MERCHANTBENCH_RUN_ID, etc.) are
# injected at container runtime by the evaluator harness — never baked into image.
ENTRYPOINT ["python", "-m", "merchant_opt.submission_entry"]
