# Candidate definitions shared by start/resume/stop/status scripts (sourced).
# New justification versus dynamic-20261214: (1) Python handovers now cost a measured 0.25 s link
# interruption (calibrated on ns-3 validation seeds); (2) 128-step episodes (6.4 s) span the 2 s minimum
# residence, so a handover decision and its consequence fall in the same episode.
ROOT=/home/ideapad/Documents/CNNP/PROJECT
D=$ROOT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261215
PREV=$ROOT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214/training/fresh-lr3e-4-ent01/latest.pt
COMMON=(--profile balanced --horizon 128 --config "$D/config/hospital_v2_dynamic_ho_50j_rxfloor.json" --ns3-compatible-actions
        --adaptive-workload --dynamic-phase-max-s 600 --updates "${UPDATES:-300}" --seed 42201 --retain 4)
declare -A ARGS=(
  [fresh-h128-lr3e-4-ent01]="--joint-control --packet-options 3 --experiment curriculum --learning-rate 3e-4 --entropy-coef 0.01"
  [warm-sel-h128-lr1e-4-ent01]="--warm-start-checkpoint $PREV --learning-rate 1e-4 --entropy-coef 0.01"
)
NAMES=(fresh-h128-lr3e-4-ent01 warm-sel-h128-lr1e-4-ent01)
