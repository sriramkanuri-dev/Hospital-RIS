from pathlib import Path
import sys,json
sys.path.insert(0,'NS-3 Simulation/src')
from hospital_ns3.ba_diagnostics import classify_window
src,dst=map(Path,sys.argv[1:])
rows=[classify_window(json.loads(s)) for s in src.open()]
with dst.open('x') as f:json.dump(rows,f,indent=2)
print(json.dumps(dict(windows=len(rows),candidates=sum(len(r['candidates']) for r in rows),rejected=sum(len(r['rejected']) for r in rows)),indent=2))
