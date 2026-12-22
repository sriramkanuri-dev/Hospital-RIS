"""Execution parity step 4: quantify Python-vs-persistent-ns-3 differences under
identical fixed learned actions (all action fields active). Measured, not masked.

Usage (from PROJECT): PYTHONPATH="NS-3 Simulation/src:NS-3 Simulation/tests:$PWD" \
    .venv/bin/python <this file> <output_dir>
"""
import json, pathlib, sys, tempfile

from _action_fixture import make_config, run
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction

OUT = pathlib.Path(sys.argv[1])
SEED, DURATION = 48201, 20.
FIELDS = dict(rate_fraction=.3, patient_weights={1: 2.5, 2: .35, 3: 1., 4: 2.5, 5: .35, 6: 1.},
              ap_limit=1, max_packets=1.)
FLAGS = ["--mahdrl-rate-allocation", "on", "--mahdrl-ap-activation", "on", "--sampling-profile", "priority-adaptive"]


class MP:
    def setattr(self, obj, name, value):
        setattr(obj, name, value)


tmp = pathlib.Path(tempfile.mkdtemp())
config = make_config(tmp, beds=6, aps=2)
settings = HospitalSettings.load(config)
sim = settings.simulation(SEED)
ward = sim.topology.wards[0]
from hospital_ns3.persistent_hospital import selected_ris_code
# ns-3 fixture runs with --ris-policy geometry-minimax; use the identical code in Python.
CODE = selected_ris_code("geometry-minimax", 0, sim.radios[ward.id], "reflected")
action = WardAction(code=int(CODE), charging_fraction=.6, sampling_scale=1., **FIELDS)
steps = int(round(DURATION / settings.network.interval_s))
for _ in range(steps):
    snap = sim.step(actions={ward.id: action})
python = {row["id"]: {"offered": row["offered"], "attempted": row["attempted"], "received": row["received"],
                      "discarded": row["discarded"], "buffer_overflows": row["buffer_overflows"],
                      "mean_aoi_s": row["mean_aoi_s"], "peak_aoi_s": row["peak_aoi_s"], "ap": row["ap"],
                      "allocated_bps": row["allocated_bps"]} for row in snap["patients"]}
result, final, _rows = run(tmp, MP(), "ns3", config, FLAGS, seed=SEED, duration=DURATION, interval=.05, **FIELDS)
ns3 = {pid: {"generated": r["generated_total"], "received": r["received_total"],
             "packet_cap_drops": r["packet_cap_drops_total"], "packet_cap": r["packet_cap"],
             "mac_retries": r["mac_retries_total"], "mac_final_failed": r["mac_final_failed_total"],
             "ap": r["ap_id"], "last_aoi_s": r["aoi_s"]} for pid, r in final.items()}
rows = []
for pid in sorted(python):
    p, n = python[pid], ns3[pid]
    rows.append({"patient": pid, "weight": FIELDS["patient_weights"][pid],
                 "python_offered": p["offered"], "ns3_generated": n["generated"],
                 "python_received": p["received"], "ns3_received": n["received"],
                 "python_unserved_kept_or_discarded": p["offered"] - p["received"],
                 "ns3_cap_drops": n["packet_cap_drops"],
                 "python_allocated_pkt_per_s": p["allocated_bps"] / settings.network.packet_bits,
                 "ns3_cap_pkt_per_interval": n["packet_cap"],
                 "python_mean_aoi_s": p["mean_aoi_s"], "python_ap": p["ap"], "ns3_ap": n["ap"]})
summary = {
    "config": "one ward, 6 beds, 2 APs (fixture); seed %d; %.0f s; identical fixed actions" % (SEED, DURATION),
    "actions": {**FIELDS, "ris_code": int(CODE), "sampling": "priority-adaptive (both)"},
    "per_patient": rows,
    "totals": {"python_offered": sum(r["python_offered"] for r in rows), "ns3_generated": sum(r["ns3_generated"] for r in rows),
               "python_received": sum(r["python_received"] for r in rows), "ns3_received": sum(r["ns3_received"] for r in rows),
               "ns3_cap_drops": sum(r["ns3_cap_drops"] for r in rows)},
    "ns3_result": {k: result.get(k) for k in ("pdr", "priority_weighted_aoi_s", "ap_activation_safety_overrides")},
    "same_active_ap": all(r["python_ap"] == r["ns3_ap"] for r in rows),
    "weight_order_preserved": {
        "python": sorted(rows, key=lambda r: -r["python_received"])[0]["weight"] == max(FIELDS["patient_weights"].values()),
        "ns3": sorted(rows, key=lambda r: -r["ns3_received"])[0]["weight"] == max(FIELDS["patient_weights"].values())},
}
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "parity-quantification.json").write_text(json.dumps(summary, indent=2))
print(json.dumps({k: summary[k] for k in ("totals", "ns3_result", "same_active_ap", "weight_order_preserved")}, indent=2))
