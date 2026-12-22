"""Mean over validation seeds per arm. Usage: val_table.py DIR"""
import glob, re, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from dyn_summarize import summary
KEYS = ['weighted_aoi_ms', 'icu_pdr', 'icu_lost', 'icu_max_inst_aoi_ms', 'icu_mean_aoi_ms', 'worst_patient_mean_aoi_ms',
        'hospital_pdr', 'max_sensor_power_mw', 'mean_sensor_power_mw', 'ap_changes_discretionary', 'ap_changes_forced',
        'watchdog_reassociations', 'starved_patients']
arms = collections.defaultdict(list)
for f in sorted(glob.glob(sys.argv[1] + '/*-s[0-9]*[0-9].json')):
    arms[re.sub(r'-s\d+\.json$', '', Path(f).name)].append(summary(f))
print(f"{'arm':30s} n " + ''.join(f'{k[:14]:>15s}' for k in KEYS))
for arm, rows in arms.items():
    vals = [sum(float(r[k] or 0) for r in rows) / len(rows) for k in KEYS]
    print(f'{arm:30s} {len(rows)} ' + ''.join(f'{v:15.5g}' for v in vals))
