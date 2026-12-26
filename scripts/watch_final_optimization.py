#!/usr/bin/env python3
"""Send ntfy progress for the detached final-optimization workflow."""
import json,time
from pathlib import Path
from wardrl.hospital.notify import enqueue,flush

ROOT=Path("outputs/final-research/optimization-20261211")
STATE=ROOT/"notification-state.json"
STEPS=21_600/.25

def notify(key,message):
 try:
  enqueue("optimization-watch:"+key,message);flush()
 except Exception: pass

def main():
 state=json.loads(STATE.read_text()) if STATE.exists() else {"stage":"","milestone":0}
 while True:
  path=ROOT/"stages.tsv"
  if path.exists():
   rows=path.read_text().splitlines()
   stage=rows[-1].split("\t",1)[1] if rows else ""
   if stage and stage!=state.get("stage"):
    if state.get("stage"):
     notify("optimization-stage-done",f"Optimization stage completed: {state['stage']}")
    state.update(stage=stage,milestone=0);STATE.write_text(json.dumps(state))
   if stage=="six-hour-32j-seed704":
    pp=ROOT/"outage-6h-32j-seed704/progress.json"
    if pp.exists():
     d=json.loads(pp.read_text());pct=int(100*d["progress"]["steps_completed"]/STEPS)
     boundary=(pct//10)*10
     while boundary>state.get("milestone",0) and boundary<=90:
      notify(f"optimization-battery-{boundary}",
       f"Fresh 32 J sensor-backup revalidation seed 704 reached {boundary}%; "
       f"simulated {d['progress']['simulated_time_s']:.0f}/21600 seconds, "
       f"depleted {d['progress']['depleted_patients']}/110 sensors.")
      state["milestone"]=boundary;STATE.write_text(json.dumps(state))
   if stage=="workflow-complete":break
  time.sleep(20)

if __name__=="__main__":main()
