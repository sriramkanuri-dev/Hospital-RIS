"""Read-only completion-audit verification: recompute key facts from raw artifacts.

Usage (from project root): .venv/bin/python <this> <out.json>
Reads only; writes only <out.json>. No simulation, training or test is run.
"""
import csv, glob, hashlib, json, math, re, subprocess, sys
from pathlib import Path

ROOT = Path.cwd()
out = Path(sys.argv[1]); assert not out.exists()
G = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate'
H = G / 'supervisor-runs/icu-reliability-20261220T060629Z'
HC = G / 'supervisor-runs/icu-reliability-heldout-continuation-20261220T121700+0530'
C = G / 'final-optimization/candidates'
FR = ROOT / 'outputs/final-research'
V = {}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def cp_lower(k, n, alpha=0.05):
    """Exact two-sided Clopper-Pearson lower bound via bisection on the binomial tail."""
    if k == 0: return 0.0
    from math import lgamma, exp, log
    def tail(p):  # P[X >= k]
        s = 0.0
        for i in range(k, n + 1):
            s += exp(lgamma(n + 1) - lgamma(i + 1) - lgamma(n - i + 1) + i * log(p) + (n - i) * log1m(p))
            if i > k + 200 and s > 0: break
        return s
    def log1m(p): return math.log1p(-p)
    if k == n: return (alpha / 2) ** (1 / n)
    lo, hi = 0.0, k / n
    for _ in range(100):
        mid = (lo + hi) / 2
        if tail(mid) < alpha / 2: lo = mid
        else: hi = mid
    return lo


# 1. Static held-out campaign (raw per-case JSON)
cases = [p for p in sorted(glob.glob(str(H / 'held/*.json'))) if not p.endswith(('-live.json', '.deadlines.json'))]
icu_g = icu_r = hg = hr = 0; worst_peak = 0.; seeds = set(); arms = set(); worst_pt_mean = []; starved = []
for p in cases:
    r = json.load(open(p)); name = Path(p).stem; arm, seed = name.rsplit('-', 1); arms.add(arm); seeds.add(seed)
    icu = [q for q in r['per_patient'] if q['ward'] == 11]
    icu_g += sum(q['generated'] for q in icu); icu_r += sum(q['received'] for q in icu)
    hg += r['generated']; hr += r['received']
    worst_peak = max(worst_peak, max(q['peak_aoi_s'] for q in icu))
    worst_pt_mean.append(max(q['mean_aoi_s'] for q in r['per_patient']))
    starved += [(name, q['patient_id']) for q in r['per_patient'] if q['received'] == 0]
log_tail = (HC / 'parallel-held.log').read_text().strip().splitlines()[-1]
V['static_heldout'] = dict(cases=len(cases), arms=sorted(arms), seeds=len(seeds), campaign_log_last_line=log_tail,
    icu_received=icu_r, icu_generated=icu_g, icu_cp95_two_sided_lower=cp_lower(icu_r, icu_g),
    hospital_received=hr, hospital_generated=hg, worst_icu_peak_ms=worst_peak * 1000,
    worst_patient_mean_aoi_ms_max=max(worst_pt_mean) * 1000, starved_patients=starved,
    report_sha_ok=subprocess.run(['sha256sum', '-c', str(HC / 'FINAL_ACCEPTANCE_REPORT.sha256')], capture_output=True).returncode == 0)

# 2. Six-hour 50 J heuristic battery (raw JSON)
r = json.load(open(C / 'six-hour-50j/heuristic-50j-s98101-21600s.json'))
icu = [q for q in r['per_patient'] if q['ward'] == 11]
ig, ir = sum(q['generated'] for q in icu), sum(q['received'] for q in icu)
V['six_hour_heuristic'] = dict(controller=r['controller'], duration_s=r['duration_s'], sensors=len(r['per_patient']),
    min_battery_final_j=min(q['battery_final_j'] for q in r['per_patient']),
    min_battery_ever_j=min(q['battery_min_j'] for q in r['per_patient']),
    below_cold_start=sum(q['first_below_cold_start_s'] is not None for q in r['per_patient']),
    unserved_j=r['energy'].get('unserved_j'), residual_j=r['energy'].get('residual_j'),
    icu_received=ir, icu_generated=ig, icu_cp95_two_sided_lower=cp_lower(ir, ig),
    icu_max_peak_ms=max(q['peak_aoi_s'] for q in icu) * 1000,
    exit_file=(C / 'six-hour-50j/heuristic-50j-s98101-21600s.exit').read_text().strip())
V['six_hour_mahdrl_files'] = sorted(Path(p).name for p in glob.glob(str(C / 'dynamic-20261215/six-hour-mahdrl/*')))[:20]

# 3. Development promotion gate (MAHDRL learned controller)
gate_path = G / 'supervisor-runs/controller-validation-claude-20261220T054043Z/gate.json'
g = json.load(open(gate_path))
V['dev_gate'] = dict(path=str(gate_path.relative_to(ROOT)), heuristic_max_icu_ms=g['heuristic']['max_icu_peak_aoi_ms'],
    heuristic_mac_final=g['heuristic']['mac_final_failures'],
    candidates={k: {kk: v.get(kk) for kk in ('worst_seed_max_icu_aoi_ms', 'mac_final_failures', 'passes', 'pass')} for k, v in g['candidates'].items()})

# 4. Historical dynamic held-out (handover reduction, ICU)
V['dynamic_heldout_20261215_summary_head'] = (C / 'dynamic-20261215/statistics/heldout-summary.txt').read_text().splitlines()[:8]

# 5. Latest matched dynamic ICU (fixed baseline and opt-in trigger), raw JSON
def dyn(prefix_dir, prefix):
    rows = []
    for s in (97301, 97302, 97303):
        r = json.load(open(prefix_dir / f'{prefix}-{s}.json')); icu = [q for q in r['per_patient'] if q['ward'] == 11]
        rows.append(dict(seed=s, icu_peak_ms=max(q['peak_aoi_s'] for q in icu) * 1000,
                         icu_patients_over_500ms=sum(q['peak_aoi_s'] > .5 for q in icu),
                         icu_rx=sum(q['received'] for q in icu), icu_gen=sum(q['generated'] for q in icu),
                         icu_mean_ms=1000 * sum(q['mean_aoi_s'] for q in icu) / len(icu),
                         discretionary=r['ap_changes']['discretionary'], forced=r['ap_changes']['forced']))
    return rows
V['dynamic_latest_fixed'] = dyn(FR / 'dynamic-icu-peak-20261220T125334Z', 'fixed')
V['dynamic_latest_trigger5'] = dyn(FR / 'dynamic-icu-policy-20261220T133717Z', 'matched-trigger5')

# 6. RF neutrality bound
rf = json.load(open(FR / 'continuation-20261220T071714Z/rf-summary.json'))
V['rf_summary_keys'] = {k: rf[k] for k in list(rf)[:25] if not isinstance(rf[k], (list, dict))}

# 7. Websites (last browser run) and isolated API tests
b = json.load(open(C / 'dynamic-20261215/browser/live-browser-results.json'))
V['browser_20261215'] = dict(passed=b.get('passed'), failed=b.get('failed'), started=b.get('started'), finished=b.get('finished'))
iso = FR / 'continuation-20261220T-local-audit/isolated-web-and-evidence.xml'
V['isolated_api_xml'] = re.findall(r'(tests|failures|errors|skipped)="(\d+)"', iso.read_text())[:4] if iso.exists() else 'missing'

# 8. Latest regression logs and whether the code under test is unchanged since
pol = FR / 'dynamic-icu-policy-20261220T133717Z'
V['tests_latest'] = dict(project=(pol / 'project-tests.log').read_text().strip().splitlines()[-2:],
    ns3=re.findall(r'(tests|failures|errors|skipped)="(\d+)"', (pol / 'ns3-tests.xml').read_text())[:4])
changed = {}
for line in (pol / 'changed-files-after.sha256').read_text().splitlines():
    h, p = line.split(maxsplit=1); changed[p] = sha(p) == h
for line in (pol / 'protected-before.sha256').read_text().splitlines():
    h, p = line.split(maxsplit=1)
    if 'persistent_hospital.py' not in p: changed[p] = sha(p) == h
V['code_unchanged_since_latest_tests'] = changed

# 9. Environment
V['environment'] = subprocess.run(['.venv/bin/python', '-c',
    'import sys,torch;print(sys.version.split()[0], torch.__version__, torch.cuda.is_available())'],
    capture_output=True, text=True).stdout.strip()

# 10. Topology: one RIS and one charger per ward in the selected and dynamic configs
def topo(path):
    c = json.load(open(path)); w = c['wards']
    return dict(wards=len(w), beds=sum(len(x.get('beds', [])) if isinstance(x.get('beds'), list) else x.get('beds', 0) for x in w),
                keys_example=sorted(w[0])[:20])
V['topology_selected'] = topo(ROOT / 'configs/hospital_v2_selected.json')

# 11. Preservation: tracked files missing from the working tree
st = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout.splitlines()
deleted = [l[3:] for l in st if l.startswith(' D') or l.startswith('D ')]
V['git_tracked_deleted'] = dict(count=len(deleted), by_top=sorted({'/'.join(d.split('/')[:2]) for d in deleted})[:60])
V['git_head'] = subprocess.run(['git', 'log', '-1', '--format=%h %s'], capture_output=True, text=True).stdout.strip()

# 12. FILE_INDEX path existence (backticked/explicit project-relative paths)
text = (ROOT / 'FILE_INDEX.md').read_text()
cands = set(re.findall(r'`((?:outputs|configs|docs|scripts|wardrl|tests|acceptance_tests|NS-3 Simulation)/[^`*<>]+?)`', text))
cands = {c.rstrip('/').split(' ')[0] if not c.startswith('NS-3') else c.rstrip('/') for c in cands if '...' not in c and '{' not in c and '$' not in c}
missing = sorted(c for c in cands if not (ROOT / c).exists())
V['file_index_paths'] = dict(checked=len(cands), missing=len(missing), missing_examples=missing[:40])

out.write_text(json.dumps(V, indent=1, default=str))
print(json.dumps(V, indent=1, default=str)[:12000])
