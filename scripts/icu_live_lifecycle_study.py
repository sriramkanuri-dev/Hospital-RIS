#!/usr/bin/env python3
"""Live ward/bed lifecycle test on the full 110-bed ICU topology."""
import json
from dataclasses import replace
from pathlib import Path
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.topology import WardConfig


def inventory(sim):
 c=sim.topology.export()["counts"]
 assert c["ris"]==c["chargers"]==c["wards"]
 assert c["sensors"]==c["rectennas"]==c["batteries"]==c["beds"]
 return c

def fingerprint(sim,ids):
 return {i:(sim.patients[i].battery_j,sim.patients[i].latest_generation_s,
   sim.patients[i].aoi_integral,sim.patients[i].priority,tuple(sim.patients[i].priority_history)) for i in ids}

def main():
 out=Path("outputs/final-research/optimization-20261211/full-topology-lifecycle");out.mkdir(parents=True,exist_ok=True)
 setup=HospitalSettings.load("configs/hospital_v2_candidate.json");dynamic=setup.simulation(seed=1801)
 dynamic.step(policy="fair");initial=inventory(dynamic);initial_ids=set(dynamic.patients);before=fingerprint(dynamic,initial_ids)
 ward_id=dynamic.change_topology("add_ward",config=WardConfig(beds=7));added=inventory(dynamic)
 unchanged_after_add=fingerprint(dynamic,initial_ids)==before
 bed_id=dynamic.change_topology("add_bed",ward_id=ward_id);crossed=inventory(dynamic)
 new_ward=next(w for w in dynamic.topology.wards if w.id==ward_id)
 aps_after_bed_add=len(new_ward.access_points)
 unchanged_after_bed=fingerprint(dynamic,initial_ids)==before
 dynamic.change_topology("remove_bed",ward_id=ward_id,bed_id=bed_id);removed_bed=inventory(dynamic)
 aps_after_bed_remove=len(next(w for w in dynamic.topology.wards if w.id==ward_id).access_points)
 unchanged_after_bed_remove=fingerprint(dynamic,initial_ids)==before
 dynamic.change_topology("remove_ward",ward_id=ward_id);final=inventory(dynamic)
 icu=[p for p in dynamic.snapshot()["patients"] if p["ward"]==11]
 dynamic_result={"initial":initial,"after_add_ward":added,"after_add_bed":crossed,
  "after_remove_bed":removed_bed,"after_remove_ward":final,"new_ward_id":ward_id,
  "ap_count_after_7_to_8_beds":aps_after_bed_add,"ap_count_after_8_to_7_beds":aps_after_bed_remove,
  "patient_state_preserved_at_all_stages":all((unchanged_after_add,unchanged_after_bed,unchanged_after_bed_remove)),
  "counts_restored":initial==final,"icu_patients":len(icu),"icu_all_critical":all(p["priority"]=="critical" for p in icu)}
 static_settings=replace(setup,topology=replace(setup.topology,mode="static"));static=static_settings.simulation(seed=1801)
 before_static=inventory(static);static_ids=set(static.patients);state_static=fingerprint(static,static_ids);rejections=[]
 for op,kw in [("add_ward",{"config":WardConfig(beds=7)}),("add_bed",{"ward_id":1}),
               ("remove_bed",{"ward_id":1,"bed_id":1}),("remove_ward",{"ward_id":1})]:
  try:static.change_topology(op,**kw);rejections.append({"operation":op,"rejected":False})
  except ValueError as e:rejections.append({"operation":op,"rejected":True,"reason":str(e)})
 static_result={"before":before_static,"after":inventory(static),"all_changes_rejected":all(x["rejected"] for x in rejections),
  "state_preserved":state_static==fingerprint(static,static_ids),"events":rejections}
 result={"protocol":{"seed":1801,"hospital":"110-bed ICU configuration","controller":"fair","dynamic_operations":"executed between simulation intervals","automatic_ap_ratio":"ceil(beds/7), minimum 1"},
  "dynamic":dynamic_result,"static":static_result}
 path=out/"lifecycle-110-bed.json";path.write_text(json.dumps(result,indent=2)+"\n")
 print(json.dumps({"dynamic":dynamic_result,"static":static_result},indent=2))
 if not (dynamic_result["counts_restored"] and dynamic_result["patient_state_preserved_at_all_stages"] and dynamic_result["icu_all_critical"] and static_result["all_changes_rejected"] and static_result["state_preserved"]):raise SystemExit("lifecycle invariant failed")

if __name__=="__main__":main()
