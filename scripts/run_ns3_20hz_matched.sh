#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
out=outputs/final-research/icu-research/ns3-topology-matrix-20hz
mkdir -p "$out"
nice -n 15 .venv/bin/python scripts/ns3_topology_matrix.py \
  --interval 0.05 --duration 8 --output "$out" --seeds 1201 1202 1203 \
  > "$out/multichannel.log" 2>&1
for topology in historical-100-bed icu-110-bed; do
  if [[ $topology == historical-100-bed ]]; then
    config=outputs/final-research/icu-research/ns3-topology-matrix-payload128/historical-100-bed.config.json
  else
    config=configs/hospital_v2.json
  fi
  for seed in 1201 1202 1203; do
    nice -n 15 .venv/bin/python -m wardrl.hospital.ns3_validate \
      --scenario C --mode combined --channels 0 --seed "$seed" \
      --duration 8 --interval 0.05 --config "$config" \
      > "$out/$topology-single-seed$seed.json"
  done
done
