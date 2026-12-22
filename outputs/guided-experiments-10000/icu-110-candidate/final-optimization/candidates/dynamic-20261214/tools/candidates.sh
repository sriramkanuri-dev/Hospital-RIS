# Candidate definitions shared by start/resume/stop/status scripts (sourced).
ROOT=/home/ideapad/Documents/CNNP/PROJECT
D=$ROOT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214
SRC=$ROOT/outputs/guided-experiments-10000/icu-110-candidate/best.pt
COMMON=(--profile balanced --config "$D/config/hospital_v2_dynamic_50j_rxfloor.json" --ns3-compatible-actions
        --adaptive-workload --dynamic-phase-max-s 600 --updates "${UPDATES:-300}" --seed 42101 --retain 4)
declare -A ARGS=(
  [warm-lr1e-4]="--warm-start-checkpoint $SRC --learning-rate 1e-4 --entropy-coef 0.005"
  [warm-lr3e-4]="--warm-start-checkpoint $SRC --learning-rate 3e-4 --entropy-coef 0.005"
  [warm-lr3e-4-ent02]="--warm-start-checkpoint $SRC --learning-rate 3e-4 --entropy-coef 0.02"
  [fresh-lr3e-4-ent01]="--joint-control --packet-options 3 --experiment curriculum --learning-rate 3e-4 --entropy-coef 0.01"
)
NAMES=(warm-lr1e-4 warm-lr3e-4 warm-lr3e-4-ent02 fresh-lr3e-4-ent01)
