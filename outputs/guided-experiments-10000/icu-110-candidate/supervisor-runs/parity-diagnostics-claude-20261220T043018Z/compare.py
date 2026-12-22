"""Build comparison.json from persistent ns-3 run JSON + patient traces only."""
import json, sys, pathlib, statistics as st
D = pathlib.Path(sys.argv[1]); CFG = sys.argv[2]
sys.path[:0] = ["NS-3 Simulation/src", "."]
from wardrl.hospital.settings import HospitalSettings
settings = HospitalSettings.load(CFG); sim = settings.simulation(1)
icu_ward = {w.id for w in sim.topology.wards if w.config.kind == "icu"}
deadlines = settings.network.deadlines_s
out = {"source": "run JSON and .patients.jsonl only", "config": CFG, "arms": {}}
for arm in ("heuristic", "mahdrl", "mahdrl-actions"):
    rows = []
    for seed in (71001, 71002, 71003):
        r = json.load(open(D / f"{arm}-{seed}.json"))
        pp = r["per_patient"]
        icu = [p for p in pp if p["ward"] in icu_ward]
        trace = [json.loads(l) for l in open(D / f"{arm}-{seed}.patients.jsonl")]
        prio = {"normal": 0, "moderate": 1, "critical": 2}
        viol = sum(t["aoi_s"] > deadlines[prio[t["priority"]]] for t in trace if t["time_s"] >= 1)
        n = sum(1 for t in trace if t["time_s"] >= 1)
        rows.append({"seed": seed, "hospital_pdr": r["pdr"],
                     "icu_pdr": sum(p["received"] for p in icu) / max(1, sum(p["generated"] for p in icu)),
                     "icu_lost": sum(p["generated"] - p["received"] for p in icu),
                     "weighted_aoi_ms": 1e3 * r["priority_weighted_aoi_s"],
                     "max_icu_peak_aoi_ms": 1e3 * max(p["peak_aoi_s"] for p in icu),
                     "worst_patient_mean_aoi_ms": 1e3 * max(p["mean_aoi_s"] for p in pp),
                     "deadline_violation_fraction_tick_sampled": viol / max(1, n),
                     "ap_changes": r["ap_changes"], "ap_activation_safety_overrides": r.get("ap_activation_safety_overrides"),
                     "mac_final_failures": r["mac_final_failures"],
                     "battery_min_j": r["energy"]["battery_min_ever_j"], "unserved_j": r["energy"]["unserved_j"],
                     "energy_spent_j": r["energy"]["spent_j"], "energy_residual_j": r["energy"]["residual_j"],
                     "final_ris_codes": sorted(set(r["final_ris_codes"].values())), "wall_s": r["wall_s"]})
    keys = ["hospital_pdr", "icu_pdr", "weighted_aoi_ms", "max_icu_peak_aoi_ms", "worst_patient_mean_aoi_ms",
            "deadline_violation_fraction_tick_sampled", "mac_final_failures", "energy_spent_j", "battery_min_j", "wall_s"]
    out["arms"][arm] = {"runs": rows, "mean": {k: st.mean(x[k] for x in rows) for k in keys},
                        "discretionary_ap_changes_total": sum(x["ap_changes"]["discretionary"] for x in rows),
                        "icu_lost_total": sum(x["icu_lost"] for x in rows)}
json.dump(out, open(D / "comparison.json", "w"), indent=2)
for arm, v in out["arms"].items():
    m = v["mean"]
    print(f"{arm:15s} PDR {m['hospital_pdr']:.5f} ICU {m['icu_pdr']:.5f} lostICU {v['icu_lost_total']:3d} wAoI {m['weighted_aoi_ms']:.1f} ms "
          f"ICUpeak {m['max_icu_peak_aoi_ms']:.0f} ms worst {m['worst_patient_mean_aoi_ms']:.0f} ms viol {m['deadline_violation_fraction_tick_sampled']:.4f} "
          f"APchg {v['discretionary_ap_changes_total']} macfail {m['mac_final_failures']:.0f} E {m['energy_spent_j']:.2f} J minB {m['battery_min_j']:.2f} codes {v['runs'][0]['final_ris_codes']}")
