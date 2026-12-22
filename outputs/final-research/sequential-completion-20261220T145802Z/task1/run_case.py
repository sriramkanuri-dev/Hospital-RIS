import sys, os, json, time
from pathlib import Path
import torch
ROOT=Path.cwd()
D=ROOT/'outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/icu-reliability-20261220T060629Z'
sys.path[:0]=[str(D/'code'),str(ROOT/'NS-3 Simulation/src'),str(ROOT)]
from scenario import GeometryPolicy
from hospital_ns3 import persistent_hospital as ph
arm,seed,seconds,binary,outdir=sys.argv[1:]
seed=int(seed); seconds=int(seconds); outdir=Path(outdir); outdir.mkdir(parents=True,exist_ok=False)
os.environ['HOSPITAL_TRACE_DIR']=str(outdir.resolve()/'packet-events')
class Matched(ph.HospitalController):
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw)
        self.model=GeometryPolicy(self,arm)
    def deltas(self,rows):
        self._inc=super().deltas(rows); return self._inc
    def heuristic(self,window,rows,now):
        self.mahdrl(rows,self._inc,self.args.control_interval)
        if arm=='geo-stable':
            for pid in list(self.association_targets):
                ward=self.ward_of[pid]; ap=rows[pid]['ap_id']
                if self.ap_available.get((ward.id,ap),False):
                    loc=next(i for i,b in enumerate(ward.beds) if b.id==pid)
                    apidx=list(ward.access_points).index(ap)
                    gains=self.csi_gains(ward,self.codes[ward.id])
                    if self.uplink_feasible(gains)[loc,apidx]: self.association_targets.pop(pid)
ph.HospitalController=Matched
torch.set_num_threads(1)
args=['--config',str(ROOT/'outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json'),'--output',str(outdir/'result.json'),'--binary',str(Path(binary).resolve()),'--duration',str(seconds),'--interval','.25','--control-interval','1','--sampling-profile','priority-adaptive','--charger','off','--initial-battery-j','50','--server-arp-prefill','--seed',str(seed),'--event-trace','--propagation','reflected','--controller','heuristic','--mahdrl-rate-allocation','on','--mahdrl-ap-activation','on','--patient-trace',str(outdir/'patients.jsonl')]
(outdir/'command.json').write_text(json.dumps(dict(argv=sys.argv,backend_args=args),indent=2))
ph.main(args)
