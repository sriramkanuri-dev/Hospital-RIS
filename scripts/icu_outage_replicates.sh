#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
for seed in 702 703; do
  output="outputs/final-research/icu-research/outage-6h-32j-seed${seed}"
  nice -n 19 .venv/bin/python scripts/icu_outage_study.py \
    --hours 6 --capacity-j 32 --seed "$seed" --output "$output" \
    > "${output}.log" 2>&1
done
