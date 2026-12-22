#!/usr/bin/env python3
"""Measure live RIS-code changes in the persistent two-bed ns-3 scenario."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT.parent))
from wardrl.hospital.settings import HospitalSettings
from hospital_ns3.ns3_adapter import run_channel_plan

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--seed',type=int,default=8891);ap.add_argument('--duration',type=float,default=4.)
 ap.add_argument('--output',type=Path,default=ROOT/'results/continuous-improvements/ris-action-diagnostic.json');args=ap.parse_args()
 settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json');binary=ROOT/'build/hospital-ns3';rows=[]
 for code in (0,7):
  def action(state,channel):return {'interval_s':.25,'tx_power_dbm':17.,'ris_codes':{'1':code}}
  payload=run_channel_plan(f'ris-live-code{code}',1,'reflected',-1,'pi4',args.seed,args.duration,.25,False,
      binary,settings,packet_event_dir=args.output.parent/(args.output.stem+f'-code{code}-events'),
      control_callback=action,control_interval=1.)
  sub=payload['per_channel'][0]
  rows.append({'requested_shared_ward_ris_code':code,'selected_initial_codes':payload['selected_codes'],
      'pdr':payload['pdr'],'mean_delay_s':payload['mean_delay_s'],'mean_aoi_s':payload['mean_aoi_s'],
      'mean_associated_ap_data_sinr_linear':payload['mean_rx_sinr_linear'],
      'per_patient_sinr':sub['per_patient_sinr'],'generated':payload['generated'],'received':payload['received'],
      'control_ticks':sub.get('controller_ticks',[])})
 result={'scenario':'one dynamic ward, two beds, one shared passive RIS, one data AP; reflected-only ns-3 packet run',
  'seed':args.seed,'duration_s':args.duration,'ris_codebook_action_is_shared_per_ward':True,
  'evidence_type':'ns-3 packet simulation using geometry-derived phase-code path losses; not hardware',
  'runs':rows,'code_action_effect_observed':abs(rows[0]['mean_associated_ap_data_sinr_linear']-
       rows[1]['mean_associated_ap_data_sinr_linear'])>1e-9}
 args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({'output':str(args.output.resolve()),'code0_sinr':rows[0]['mean_associated_ap_data_sinr_linear'],
    'code7_sinr':rows[1]['mean_associated_ap_data_sinr_linear'],'pdr':[r['pdr'] for r in rows],
    'action_effect':result['code_action_effect_observed']},indent=2))
if __name__=='__main__':main()
