#!/usr/bin/env bash
# Reproduction of the final-correction campaign (run from anywhere). CPU-only; no training.
set -euo pipefail
# WARNING: the campaign tools write into $RUN/raw/... and would replace the recorded outputs.
# To reproduce without touching the evidence, copy the run directory first and set RUN to the copy.
cd /home/ideapad/Documents/CNNP/PROJECT
RUN="outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T175539+0530-final-correction"
"NS-3 Simulation/scripts/build_ns3.sh"                                   # -> build/hospital-ns3 (SHA-256 4b4708b4...)
PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m pytest -q "NS-3 Simulation/tests"
scripts/run-tests.sh -q --deselect tests/test_policy.py::test_trainer_one_update_cpu \
  --deselect tests/test_hospital.py::test_checkpoint_resume_reproduces_episode_boundary \
  --deselect tests/test_train.py::test_run_profile_returns_required_schema \
  --deselect tests/test_train.py::test_run_profile_checkpoint_loadable   # weight-mutating tests excluded
# Controlled RIS ablation (example: heuristic forced to code 6; same seed as the diagnostics)
"$RUN/tools/run_arm.sh" /tmp/ris-ablation heur-code6 95602 30 heuristic priority-adaptive --ris-policy fixed-code --ris-code 6
# Event-level adaptive parity probe
.venv/bin/python "$RUN/tools/verify_adaptive_parity.py" "NS-3 Simulation/build/hospital-ns3" /tmp/adaptive-parity.json 6
# Final-configuration held-out + 600 s runs (predefined protocol), then statistics
"$RUN/tools/managed_campaign.sh" "$RUN"            # writes raw/heldout-managed, raw/long-managed
.venv/bin/python "$RUN/tools/analyze_heldout.py" "$RUN/raw/heldout-managed" /tmp/heldout-managed.json
# Six-arm comparison (corrected binary, dynamic ARP)
"$RUN/tools/heldout_campaign_corrected.sh" "$RUN"
# Energy and RF audits, figures, browser tests
.venv/bin/python "$RUN/tools/energy_budget_audit.py" "$RUN/raw/long-managed/heuristic-s97101.json" /tmp/budget.json
.venv/bin/python "$RUN/tools/rf_neutrality_audit.py" "$RUN" "$RUN/raw/feasibility-seed95602/heur-config.json"
.venv/bin/python "$RUN/tools/plots.py" "$RUN"
"$RUN/tools/browser_campaign.sh"
