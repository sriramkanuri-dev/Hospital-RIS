"""Development diagnostics only; immutable checkpoints, new output paths."""
from pathlib import Path
import subprocess, os, json, shlex
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
BASE = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate'
env = dict(os.environ, PYTHONPATH='NS-3 Simulation/src:.', OMP_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1')
commands = []
for scenario in ('static', 'dynamic'):
    config = (BASE / 'final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json'
              if scenario == 'static' else BASE / 'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json')
    seeds = (71001, 71002, 71003) if scenario == 'static' else (97301, 97302, 97303)
    arms = ('heuristic', 'learned', 'hybrid') if scenario == 'static' else ('heuristic', 'hybrid')
    for seed in seeds:
        for arm in arms:
            path = OUT / f'{scenario}-{arm}-{seed}.json'
            if path.exists():
                raise RuntimeError(f'preserve existing evidence: {path}')
            args = ['.venv/bin/python', '-m', 'hospital_ns3.persistent_hospital',
                    '--config', str(config), '--output', str(path), '--duration', '60',
                    '--interval', '.25' if scenario == 'static' else '.05',
                    '--control-interval', '1' if scenario == 'static' else '.5',
                    '--sampling-profile', 'priority-adaptive', '--charger', 'off',
                    '--initial-battery-j', '50', '--server-arp-prefill', '--seed', str(seed),
                    '--controller', 'heuristic' if arm == 'heuristic' else 'mahdrl', '--event-trace']
            if scenario == 'dynamic':
                args += ['--channels', '3', '--propagation', 'reflected', '--tpc', 'on', '--watchdog-ticks', '3']
            if arm != 'heuristic':
                args += ['--checkpoint', str(BASE / 'best.pt'), '--mahdrl-rate-allocation', 'on',
                         '--mahdrl-ap-activation', 'on']
                if scenario == 'dynamic':
                    args += ['--mahdrl-association', 'parity']
            if arm == 'hybrid':
                args += ['--ris-policy', 'geometry-minimax']
            commands.append(shlex.join(args))
            (OUT / 'study-commands.txt').write_text('\n'.join(commands)+'\n')
            with path.with_suffix('.log').open('w') as f:
                rc = subprocess.run(args, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
            if rc:
                raise RuntimeError((path, rc))
