#!/usr/bin/env bash
set -uo pipefail
RUN=$1; T=$RUN/tools/run_arm.sh; D=$RUN/raw/heldout-managed; L=$RUN/raw/long-managed
B=outputs/guided-experiments-10000/icu-110-candidate/best.pt
cd /home/ideapad/Documents/CNNP/PROJECT
jobs_list=()
for s in 97101 97102; do
  jobs_list+=("$T $L heuristic-s$s $s 600 heuristic priority-adaptive --server-arp-prefill")
  jobs_list+=("CHECKPOINT=$B $T $L mahdrl-best-s$s $s 600 mahdrl priority-adaptive --server-arp-prefill")
done
for s in 97001 97002 97003 97004 97005 97006 97007 97008 97009 97010; do
  jobs_list+=("$T $D heuristic-s$s $s 60 heuristic priority-adaptive --server-arp-prefill")
  jobs_list+=("CHECKPOINT=$B $T $D mahdrl-best-s$s $s 60 mahdrl priority-adaptive --server-arp-prefill")
done
printf '%s\n' "${jobs_list[@]}" | xargs -P 4 -I{} bash -c '{} || echo "FAILED: {}"'
echo CAMPAIGN-DONE
