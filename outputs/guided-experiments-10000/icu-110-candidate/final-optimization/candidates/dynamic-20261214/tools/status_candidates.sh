#!/usr/bin/env bash
source "$(dirname -- "${BASH_SOURCE[0]}")/candidates.sh"
for name in "${NAMES[@]}"; do
  f=$D/training/$name/metrics.jsonl
  last=$( [[ -s $f ]] && tail -n1 "$f" | "$ROOT/.venv/bin/python" -c 'import json,sys;m=json.loads(sys.stdin.read());print(m["update"],round(m["episode_reward"],3),round(m["weighted_aoi_s"]*1e3,1),round(m["pdr"],4),round(m["entropy"],3),round(m["clip_fraction"],3),round(m["peak_rss_mib"]),round(m["cpu_percent"]))' || echo "0 - - - - - - -")
  tmux has-session -t "=dyn-$name" 2>/dev/null && state=running || state=stopped
  echo "$name $state update/reward/wAoI_ms/PDR/entropy/clip/RSS_MiB/CPU%: $last"
done
