#!/usr/bin/env python3
"""Long-horizon ICU reliability/freshness test; unchanged general-ward workload."""
from __future__ import annotations
import argparse, json, math, statistics
from dataclasses import replace
from pathlib import Path
from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP, DEPLOYMENT
from wardrl.hospital.settings import HospitalSettings
from icu_event_driven_study import evaluate


def wilson(successes, trials, z=1.959963984540054):
    if trials <= 0:
        return [None, None]
    p=successes/trials; den=1+z*z/trials
    center=(p+z*z/(2*trials))/den
    half=z*math.sqrt(p*(1-p)/trials+z*z/(4*trials*trials))/den
    return [max(0.,center-half),min(1.,center+half)]


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--config",type=Path,default=Path("configs/hospital_v2_ris512_candidate.json"))
    ap.add_argument("--association-mode",choices=("balanced","sinr"),default="balanced")
    ap.add_argument("--only-selected",action="store_true",help="skip the altered ICU sampling arm")
    ap.add_argument("--duration-s",type=float,default=600.)
    ap.add_argument("--dev-seeds",type=int,nargs="+",default=(2301,2302))
    ap.add_argument("--heldout-seeds",type=int,nargs="+",default=(2303,2304,2305))
    args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    base=HospitalSettings.load(args.config)
    common={**DEPLOYMENT,**ADAPTIVE_CLOSED_LOOP,"interval_s":.05,
      "event_driven_packets":True,"association_mode":args.association_mode,
      "initial_battery_j":base.network.battery_capacity_j}
    selected=f"selected-{args.association_mode}-50ms"
    arms={selected:common}
    if not args.only_selected:
      arms["icu-fast-age-trigger"]={**common,"adaptive_sampling_min_s":(.2,.15,.05),
                               "adaptive_age_target_s":(.25,.22,.10)}
    rows=[];steps=round(args.duration_s/.05)
    for arm,overrides in arms.items():
      setup=HospitalSettings(base.topology,replace(base.network,**overrides),base.radio,base.infrastructure_power)
      splits=(("heldout",args.heldout_seeds),) if arm==selected else (
          ("development",args.dev_seeds),("heldout",args.heldout_seeds))
      for split,seeds in splits:
       for seed in seeds:
        path=args.output/f"{arm}-{split}-seed{seed}.json"
        row=json.loads(path.read_text()) if path.exists() else evaluate(setup,"fair","event-driven",seed,steps)
        row.update(arm=arm,split=split,seed=seed,protocol_duration_s=args.duration_s)
        path.write_text(json.dumps(row,indent=2)+"\n");rows.append(row)
        c=row["icu"]
        print(f"{arm} {split} seed={seed} ICU PDR={c['delivered']}/{c['offered']} "
          f"{100*c['pdr']:.5f}% Wilson95={wilson(c['delivered'],c['offered'])} "
          f"meanAoI={1000*c['mean_time_average_aoi_s']:.1f}ms peak={c['max_instantaneous_peak_aoi_s']:.3f}s "
          f"weighted={row['hospital_weighted_time_average_aoi_s']:.3f}s",
          flush=True)
    summary=[]
    for arm in arms:
      for split in ("development","heldout"):
        g=[r for r in rows if r["arm"]==arm and r["split"]==split]
        if not g:
          continue
        offered=sum(r["icu"]["offered"] for r in g);delivered=sum(r["icu"]["delivered"] for r in g)
        summary.append({"arm":arm,"split":split,"seeds":[r["seed"] for r in g],"duration_s_per_seed":args.duration_s,
          "icu_generated":offered,"icu_delivered":delivered,"icu_pdr":delivered/max(1,offered),
          "icu_pdr_wilson95":wilson(delivered,offered),
          "hospital_weighted_aoi_mean_s":statistics.mean(r["hospital_weighted_time_average_aoi_s"] for r in g),
          "icu_mean_aoi_mean_s":statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in g),
          "worst_patient_average_aoi_mean_s":statistics.mean(r["hospital"]["worst_patient_mean_aoi_s"] for r in g),
          "max_instantaneous_icu_peak_s":max(r["icu"]["max_instantaneous_peak_aoi_s"] for r in g),
          "deadline_violation_mean":statistics.mean(r["icu"]["deadline_violation_fraction"] for r in g)})
    out={"protocol":{"topology":"110 beds; 10 Critical ICU patients; immutable exogenous priority",
      "control_interval_s":.05,"sampling_general":"unchanged ADAPTIVE_CLOSED_LOOP",
      "adaptive_change":"none in selected-only arm; optional fast-age-trigger arm changes ICU sampling only",
      "icu_handover_hysteresis_db":base.network.icu_handover_hysteresis_db,
      "icu_min_residence_s":base.network.icu_min_residence_s,
      "icu_handover_penalty":base.network.icu_handover_penalty,
      "packet_counts":"generated and valid unique server deliveries; Wilson 95% binomial interval",
      "heldout_seeds":list(args.heldout_seeds),"development_seeds":list(args.dev_seeds),
      "evidence":"Python event model, not ns-3 or hardware"},"summary":summary,"runs":rows}
    (args.output/"summary.json").write_text(json.dumps(out,indent=2)+"\n")

if __name__=="__main__":main()
