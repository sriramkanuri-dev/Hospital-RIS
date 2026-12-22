"""Paths for an isolated 110-bed reliability cohort. All commands run from PROJECT."""
from pathlib import Path
import csv,hashlib,json,os,sys,math
D=Path(__file__).resolve().parents[1].relative_to(Path.cwd())
O=D.parents[1]
C=O/'candidates'/D.name
V=O/'supervisor-runs/controller-validation-claude-20261220T054043Z'
CFG=O/'final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json'
ORIG=O/'best.pt'
C500=O/'candidates/full-actions-lr1e-4-seed42301/latest.pt'
TRACE=D/'tracing/hospital-observe'
DEV=(71001,71002,71003)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,x):
    p=Path(p)
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('x') as f:json.dump(x,f,indent=2,allow_nan=False);f.write('\n')
def write_csv(p,rows):
    rows=list(rows)
    with Path(p).open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
def safe_load(p):
    import torch,numpy as np
    with torch.serialization.safe_globals([np.core.multiarray.scalar,np.dtype,np.dtypes.Int64DType,np.dtypes.Float64DType]):
        return torch.load(p,weights_only=True,map_location='cpu')
def check_inputs():
    assert sha(CFG)=='68392e1eb864b32b40b4048ac03ba19430c06144e197670e34964aa8e27f5383'
    assert sha(ORIG)=='fe96ffb4731c0723e499bff6e3e6443894defc48c11af0e43d44d4d280f093c8'
    assert sha(TRACE)=='34f871f79fe63014dc13ad9c33a2e55fd7afce471211a360e63091c197088ca2'
    assert not os.getenv("HOSPITAL_NS3_EXTRA_ARGS") and not os.getenv("HOSPITAL_NS3_ATTRIBUTES")
