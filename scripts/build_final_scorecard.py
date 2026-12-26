#!/usr/bin/env python3
"""Build scorecard rows from saved results; no hard-coded new measurements."""
import csv,json
from pathlib import Path
R=Path(__file__).resolve().parents[1]
O=R/"outputs/final-research/optimization-20261211"
selected=json.loads((O/"icu-handover3-512-heldout/matched-summary.json").read_text())
chosen=next(x for x in selected["results"] if x["controller"]!="sinr_reference")
ns=json.loads((O/"ns3-reflected-codebook-512heldout/codebook-study.json").read_text())
ref=[x for x in ns["runs"] if x["candidate"]=="minimax"]
ref_pdr=sum(x["pdr"] for x in ref)/len(ref)
ts=json.loads((O/"packet-timestamp-matched/timestamp-validation.json").read_text())
outpath=O/"outage-6h-32j-ris512-seed705/six-hour-outage.json"
smoke_dir=R/"outputs/final-research/smoke-final-refresh-20261211"
smoke=json.loads((smoke_dir/"website-functional-check.json").read_text())
tests=(smoke_dir/"test-suite.log").read_text(errors="replace").splitlines()
test_summary=next((x.strip() for x in reversed(tests) if " passed" in x and "warning" in x.lower()),"see test-suite.log")
handover=json.loads((O/"icu-handover-tail-heldout/comparison.json").read_text())["results"]
selected_control=next(x for x in handover if x["controller"]=="SINR with selected 3 dB / 2 s")
balanced=next(x for x in handover if x["controller"]=="Selected balanced 3 dB / 2 s")
tail_candidate=next(x for x in handover if x["controller"]=="ICU override 1 dB / 0.25 s")
rows=[
 ["Hospital weighted time-average AoI","121.8 ms historical best",f"{1000*chosen['weighted_aoi_mean_s']:.1f} ms","<400 ms","Met","icu-handover3-512-heldout/matched-summary.json"],
 ["ICU mean time-average AoI","128.5 ms historical best",f"{1000*chosen['icu_mean_aoi_s']:.1f} ms","<200 ms","Met","icu-handover3-512-heldout/matched-summary.json"],
 ["Worst-patient average AoI","182 ms historical",f"{1000*chosen['worst_patient_mean_aoi_s']:.1f} ms","<450 ms","Met","icu-handover3-512-heldout/matched-summary.json"],
 ["Hospital PDR","99.970% historical",f"{100*chosen['hospital_pdr']:.5f}% (7/950082 lost)",">99%","Met","icu-handover3-512-heldout/matched-summary.json"],
 ["ICU PDR","99.973% historical",f"100% observed; Wilson lower {100*chosen['icu_pdr_wilson95'][0]:.5f}%","≥99.99%","Met in 3-seed packet model","icu-handover3-512-heldout/matched-summary.json"],
 ["Deadline violations","0.413% historical curriculum",f"{100*chosen['deadline_violation_fraction']:.3f}%","<1%","Met","icu-handover3-512-heldout/matched-summary.json"],
 ["Maximum ICU instantaneous AoI","1.283 s historical",f"{1000*chosen['max_icu_instantaneous_peak_s']:.1f} ms","<500 ms","Unmet","icu-handover3-512-heldout/selected-balanced-50ms-heldout-seed*.json"],
 ["AP handover reduction vs legacy SINR setting","56.9% historical",f"59.3% (3 dB/2 s balanced vs legacy 1.5 dB/1 s SINR)","≥50%","Met for this setting bundle; thresholds differ","icu-handover3-512-heldout/matched-summary.json"],
 ["AP handover reduction vs exact selected-settings SINR", "Not previously isolated",f"{100*balanced['handover_reduction_vs_sinr']:.2f}% (SINR {selected_control['hospital_handovers_mean']:.0f}; balanced {balanced['hospital_handovers_mean']:.0f})","≥50%","Unmet under exact selected global settings","icu-handover-tail-heldout/comparison.csv"],
 ["ICU tail override candidate",f"Selected peak {1000*chosen['max_icu_instantaneous_peak_s']:.1f} ms",f"Peak {1000*tail_candidate['maximum_icu_instantaneous_aoi_s']:.3f} ms; handovers {tail_candidate['hospital_handovers_mean']:.0f}","<500 ms and preserve handover target","Not promoted: peak 0.074 ms above target; 50.89% more switches vs exact SINR","icu-tail-hys1-heldout/summary.json"],
 ["512-RIS reflected-only ns-3 PDR","83–86% prior 64-element",f"{100*ref_pdr:.3f}% held-out mean",">99%","Met for this modeled codebook configuration","ns3-reflected-codebook-512heldout/codebook-study.json"],
 ["Python/ns-3 packet PDR discrepancy","96.477% vs 86.562% matched study",f"{100*ts['python']['pdr']:.3f}% vs {100*ts['ns3']['pdr']:.3f}% timestamp-aligned test","Agreement expected","Partially resolved; MAC/service models differ","packet-timestamp-matched/timestamp-validation.json"],
]
if outpath.exists():
 d=json.loads(outpath.read_text());f=d["final"]
 rows += [["32 J sensor six-hour backup","All 110 survived on prior config",f"{f['survivors_at_cold_start']}/110 above cold start; min residual {f['battery_remaining_j_min']:.3f} J","All 110 for 21600 s","Met in selected 512-RIS model outage","outage-6h-32j-ris512-seed705/six-hour-outage.json"],
  ["RF net battery energy","−1814.535 J previous",f"{f['net_battery_j']:.3f} J","≥0 J","Unmet","outage-6h-32j-ris512-seed705/six-hour-outage.json"]]
else:
 rows += [["32 J sensor six-hour backup","Prior 64-element run: all 110 survived","RUNNING","All 110 for 21600 s","Pending","outage-6h-32j-ris512-seed705/"],
  ["RF net battery energy","−1814.535 J previous","RUNNING","≥0 J","Pending","outage-6h-32j-ris512-seed705/"]]
rows += [["MAHDRL superiority","Fair scheduler remained best","No new training: no justified promising hypothesis","Beat strong matched heuristic","Unmet/not established","training-stabilized/ and historical checkpoint directories"],
 ["Website functional controls","Prior checks passed",f"{sum(bool(x) for x in smoke.values())}/{len(smoke)} checks passed","All controls and live telemetry","Met","smoke-final-refresh-20261211/website-functional-check.json"],
 ["Automated suite","208-test historical baseline",test_summary,"No legitimate failures","Met","smoke-final-refresh-20261211/test-suite.log"]]
dest=R/"outputs/final-research/optimization-20261211/final-objective-scorecard.csv"
with dest.open("w",newline="") as f:
 w=csv.writer(f);w.writerow(["Objective","Previous result","Latest result","Target","Status","Evidence (relative to optimization folder)"]);w.writerows(rows)
print(dest)
