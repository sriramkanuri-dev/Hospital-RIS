"""Capture the exact geometry files the current adapter writes for a run (no ns-3 execution needed)."""
import shutil, subprocess, sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT.parent)]
from hospital_ns3 import ns3_adapter
from wardrl.hospital.settings import HospitalSettings
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
real = subprocess.run
def capture(cmd, **kw):
    geo = next(a.split('=', 1)[1] for a in cmd if a.startswith('--input='))
    ch = Path(geo).stem.split('-')[-1]
    shutil.copy(geo, out / f'geometry-{ch}.txt')
    (out / f'command-{ch}.json').write_text(json.dumps(cmd[1:]))
    return real(cmd, **kw)
ns3_adapter.subprocess.run = capture
s = HospitalSettings.load(ROOT / 'config/hospital_v2_selected.json')
r = ns3_adapter.run_channel_plan('selected-config', 3, 'reflected', -1, 'pi4', 1603, 8., .25, False,
                                 ROOT / 'build/hospital-ns3', s, objective='minimax')
print(json.dumps({k: r[k] for k in ('generated', 'received', 'pdr', 'mac_failed_data_attempts')}))
