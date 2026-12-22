"""Read-only archive recovery verification (no extraction over project files).
Usage (PROJECT root): .venv/bin/python verify_archives.py <out.json> <scratch-restore-dir>"""
import hashlib, json, subprocess, sys, tarfile, random
from pathlib import Path
out, scratch = Path(sys.argv[1]), Path(sys.argv[2]); assert not out.exists() and not scratch.exists()
A = Path.home() / 'Documents/Hospital_RIS_archives'
sha = lambda b: hashlib.sha256(b).hexdigest()
def file_sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''): h.update(c)
    return h.hexdigest()
man = json.load(open(A / 'historical-outputs-20261211.manifest.json'))
res = dict(archive_sha256_ok=file_sha(A / 'historical-outputs-20261211.tar.zst') == man['sha256'])
zline = (A / 'previous-final-r4-20261211.zip.sha256').read_text().split()
res['zip_sha256_ok'] = file_sha(A / zline[1]) == zline[0]
res['zip_test'] = subprocess.run(['unzip', '-tq', str(A / zline[1])], capture_output=True, text=True).stdout.strip()[-200:]
# Stream every tar member and hash it against the manifest.
proc = subprocess.Popen(['zstd', '-dc', str(A / 'historical-outputs-20261211.tar.zst')], stdout=subprocess.PIPE)
members, ok, bad, extra = 0, 0, [], []
names = {}
with tarfile.open(fileobj=proc.stdout, mode='r|') as tar:
    for m in tar:
        if not m.isfile(): continue
        members += 1
        data = tar.extractfile(m).read()
        key = next((k for k in (m.name, m.name.lstrip('./'), 'outputs/' + m.name.lstrip('./')) if k in man['files']), None)
        names[key or m.name] = m.name
        if key is None: extra.append(m.name); continue
        (ok if False else None)
        if sha(data) == man['files'][key]['sha256']: ok += 1
        else: bad.append(key)
proc.wait()
res.update(tar_members=members, manifest_files=len(man['files']), members_hash_ok=ok, members_hash_bad=bad[:20],
           members_not_in_manifest=extra[:20], manifest_missing_from_tar=sorted(set(man['files']) - set(names))[:20])
# Every git-tracked file deleted from the working tree: is HEAD content == manifest content?
st = subprocess.run(['git', 'status', '--porcelain', '-z'], capture_output=True).stdout.decode().split('\0')
deleted = [l[3:] for l in st if l[:2] in (' D', 'D ')]
match, mismatch, absent = 0, [], []
for p in deleted:
    if p not in man['files']: absent.append(p); continue
    blob = subprocess.run(['git', 'show', f'HEAD:{p}'], capture_output=True).stdout
    if sha(blob) == man['files'][p]['sha256']: match += 1
    else: mismatch.append(p)
res.update(deleted_tracked=len(deleted), deleted_in_manifest_same_content=match,
           deleted_content_differs=mismatch[:20], deleted_content_differs_count=len(mismatch),
           deleted_absent_from_manifest=absent[:20])
# Restore a fixed random sample into a fresh scratch dir and re-hash.
random.seed(20261220); sample = sorted(random.sample([p for p in deleted if p in names], min(25, len(deleted))))
scratch.mkdir(parents=True)
subprocess.run(['tar', '--zstd', '-xf', str(A / 'historical-outputs-20261211.tar.zst'), '-C', str(scratch)] + [names[p] for p in sample], check=True)
res['scratch_restore'] = {p: file_sha(scratch / names[p]) == man['files'][p]['sha256'] for p in sample}
res['scratch_restore_all_ok'] = all(res['scratch_restore'].values())
res['tar_member_name_example'] = names[sample[0]] if sample else None
out.write_text(json.dumps(res, indent=1)); print(json.dumps({k: v for k, v in res.items() if k != 'scratch_restore'}, indent=1))
