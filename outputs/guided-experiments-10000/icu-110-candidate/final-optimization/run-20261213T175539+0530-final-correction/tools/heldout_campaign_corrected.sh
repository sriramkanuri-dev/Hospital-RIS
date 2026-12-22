#!/usr/bin/env bash
# Held-out matched comparison defined in statistics/PROTOCOL.json. 3 runs in parallel (3 ns-3 children each).
set -uo pipefail
RUN=$1; T=$RUN/tools/run_arm.sh; D=$RUN/raw/heldout-corrected
B=outputs/guided-experiments-10000/icu-110-candidate/best.pt; L=outputs/guided-experiments-10000/icu-110-candidate/latest.pt
jobs_list=()
for s in 97001 97002 97003 97004 97005 97006 97007 97008 97009 97010; do
  jobs_list+=("CHECKPOINT=$B $T $D mahdrl-best-s$s $s 60 mahdrl priority-adaptive")
  jobs_list+=("CHECKPOINT=$L $T $D mahdrl-latest-s$s $s 60 mahdrl priority-adaptive")
  jobs_list+=("$T $D heuristic-s$s $s 60 heuristic priority-adaptive")
  jobs_list+=("$T $D geometry-s$s $s 60 fixed priority-adaptive")
  jobs_list+=("$T $D fixed-phase-s$s $s 60 fixed priority-adaptive --ris-policy fixed-code --ris-code 0")
  jobs_list+=("CHECKPOINT=$B $T $D hybrid-shield-s$s $s 60 mahdrl priority-adaptive --ris-policy geometry-minimax")
done
cd /home/ideapad/Documents/CNNP/PROJECT
printf '%s\n' "${jobs_list[@]}" | xargs -P 3 -I{} bash -c '{} || echo "FAILED: {}"'
echo CAMPAIGN-DONE
