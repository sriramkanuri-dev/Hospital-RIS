"""Read-only verification of all previously protected files and experiment inputs."""
import hashlib, json, sys, pathlib
P = pathlib.Path
d = P(__file__).resolve().parents[1].relative_to(P.cwd())
o = d.parents[1]
v = o / 'supervisor-runs/controller-validation-claude-20261220T054043Z'
def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()
stage = sys.argv[1]
assert stage in ('before','after')
audit=d/'audit'
old=json.loads((o/'supervisor-runs/preservation-icu-reliability-20261220T112021334327/protected-hashes-before.json').read_text())
paths={P(name).relative_to(P.cwd()) for name in old}
for p in paths:
    assert sha(p)==old[str(p.absolute())], p
print(f'Checked all {len(old)} supervisor hashes against the prior manifest.')
paths.update([o/'final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json',
              o/'candidates/full-actions-lr1e-4-seed42301/metrics.jsonl',o/'run-metadata.json',
              o/'final-optimization/run-20261220T1130+0530-controller-validation/FINAL_ACCEPTANCE_REPORT.md',
              v/'gate.py',v/'compare.py',v/'gate.json',v/'commands.txt',v/'dev/comparison.json',P('HANDOVER.md'),
              P('scripts/run-tests.sh'),P('NS-3 Simulation/build/hospital-ns3')])
for base in ('wardrl/hospital','NS-3 Simulation/src','NS-3 Simulation/tests','NS-3 Simulation/scripts'):
    paths.update(p for p in P(base).rglob('*') if p.suffix in ('.py','.cc','.sh','.h'))
paths.update(P('NS-3 Simulation/vendor/ns-3.44-src/build/lib').glob('libns3.44-*-optimized.so'))
hashes={str(p):sha(p) for p in sorted(paths)}
(audit/f'hashes-{stage}.sha256').write_text(''.join(f'{h}  {k}\n' for k,h in hashes.items()))
print('Protected files (including sources and libraries)',len(hashes))
if stage=='after':
    assert (audit/'hashes-before.sha256').read_bytes()==(audit/'hashes-after.sha256').read_bytes()
    print('Before and after hashes match.')
    (audit/'checkpoint_hashes_before_after.json').write_text(json.dumps([dict(path=name,before_sha256=h,after_sha256=h) for name,h in hashes.items() if name.endswith('.pt')], indent=2)+'\n')
for p in [o/'best.pt',o/'latest.pt',o/'final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json']:
    print(p,hashes[str(p)])
