"""Optimistic per-patient RF upper bound; no deployed parameters changed."""
from pathlib import Path
import json, csv, math
import numpy as np
from wardrl.hospital.settings import HospitalSettings
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
config=ROOT/'outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json'
settings=HospitalSettings.load(config); sim=settings.simulation(71001)
run=json.loads((OUT/'static-heuristic-71001.json').read_text())
patients={r['patient_id']:r for r in run['per_patient']}
rows=[]
for ward in sim.topology.wards:
    radio=sim.radios[ward.id]
    best=radio.energy_gain.max(axis=0)
    for i,bed in enumerate(ward.beds):
        demand=patients[bed.id]['energy_totals_j']['spent_j']/run['duration_s']
        rf=settings.radio.max_charging_w*10**(settings.radio.charger_gain_db/10)*float(best[i])
        stored=sim.rectenna.dc_power_w(rf)*settings.network.pmu_efficiency*settings.network.charge_efficiency
        rows.append(dict(patient_id=bed.id,ward=ward.id,demand_w=demand,rf_w_best_individual_code=rf,
            stored_w_full_duty_upper=stored,coverage_ratio=stored/demand,
            perfect_conversion_deficit_db=10*math.log10(demand/rf),
            calibrated_deficit_db=10*math.log10(demand/stored) if stored>0 else None))
with (OUT/'rf-patient-bounds.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
demand=sum(r['demand_w'] for r in rows); stored=sum(r['stored_w_full_duty_upper'] for r in rows)
summary=dict(evidence='modeled RF propagation plus preserved nonlinear ngspice lookup; no hardware measurements',
    config=str(config),demand_source='fresh static heuristic development seed 71001, 60 s; not a runtime projection',
    assumption='optimistic independent best charging code per patient at full duty; shared ward RIS cannot generally achieve this simultaneously',
    patients=len(rows),eirp_w=settings.radio.max_charging_w*10**(settings.radio.charger_gain_db/10),
    total_demand_w=demand,total_stored_upper_w=stored,coverage_ratio_upper=stored/demand,
    deficit_w=demand-stored,neutral_patients_upper=sum(r['stored_w_full_duty_upper']>=r['demand_w'] for r in rows),
    perfect_conversion_neutral_patients=sum(r['rf_w_best_individual_code']>=r['demand_w'] for r in rows),
    median_perfect_conversion_deficit_db=float(np.median([r['perfect_conversion_deficit_db'] for r in rows])),
    median_calibrated_deficit_db=float(np.median([r['calibrated_deficit_db'] for r in rows if r['calibrated_deficit_db'] is not None])))
(OUT/'rf-summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
