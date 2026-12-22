from pathlib import Path
import sys,importlib.util,json,torch
sys.path[:0]=['NS-3 Simulation/src','.']
from hospital_ns3 import persistent_hospital as ph
root=Path(__file__).resolve().parent;phase=sys.argv[1];out=root/f'controller-{phase}';out.mkdir(exist_ok=False)
if phase=='before':
 spec=importlib.util.spec_from_file_location('hospital_ns3.persistent_before',root/'before-persistent_hospital.py')
 ph=importlib.util.module_from_spec(spec);spec.loader.exec_module(ph)
binary=root/'before-hospital-ns3' if phase=='before' else Path('NS-3 Simulation/build/hospital-ns3')
args=['--config','NS-3 Simulation/config/dynamic-test/one-ward-two-beds.json','--output',str(out/'result.json'),
 '--binary',str(binary.resolve()),'--duration','6','--interval','.05','--control-interval','.05',
 '--seed','48305','--sampling-profile','priority-adaptive','--server-arp-prefill','--charger','off',
 '--controller','mahdrl','--checkpoint','outputs/guided-experiments-10000/icu-110-candidate/best.pt',
 '--mahdrl-service-allocation','on','--event-trace']
(out/'command.json').write_text(json.dumps(args,indent=2));torch.set_num_threads(1);ph.main(args)
