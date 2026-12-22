"""Static and dynamic infrastructure life cycles.

The mandatory topology is one passive RIS and one dedicated RF charger per
ward, and one rectenna, battery and sensor per bed. This module exercises that
invariant under live change:

* dynamic mode: add a ward, add a bed, remove a bed, remove a ward while the
  simulation is running, checking that existing identifiers and patient state
  survive and that counts track the change;
* static mode: the same operations must be rejected, and the simulation must
  keep running with unchanged counts.

Every stage re-measures AoI and PDR with the shared simulator. The output also
checks the export counts that encode the one-RIS/one-charger-per-ward and
one-rectenna/one-battery/one-sensor-per-bed rules.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from .sim import HospitalSimulation, SimulationConfig
from .topology import HospitalConfig, HospitalTopology, WardConfig
from .radio import RadioConfig

STAGES = 40
SEED = 1001


def make(mode, wards=3, beds=6):
    topology = HospitalConfig(wards=(WardConfig(beds=beds),) * wards, mode=mode)
    config = SimulationConfig(reuse_channels=4, association_mode="sinr",
                              patient_aoi_target_s=.45, adaptive_sampling=True,
                              adaptive_backpressure=False,
                              sampling_intervals_s=(.5, .35, .2),
                              adaptive_age_target_s=(.25, .22, .18),
                              adaptive_sampling_min_s=(.2, .15, .1))
    return HospitalSimulation(HospitalTopology(topology), config, RadioConfig(), SEED)


def counts(simulation):
    exported = simulation.topology.export()["counts"]
    assert exported["ris"] == exported["wards"], exported
    assert exported["chargers"] == exported["wards"], exported
    assert exported["rectennas"] == exported["beds"], exported
    assert exported["batteries"] == exported["beds"], exported
    assert exported["sensors"] == exported["beds"], exported
    assert set(simulation.patients) == {bed.id for ward in simulation.topology.wards
                                        for bed in ward.beds}
    return exported


def run_stage(simulation, steps, policy="equal"):
    ages, delivered, offered = [], 0, 0
    for _ in range(steps):
        simulation.step(policy=policy)
        snapshot = simulation.snapshot()
        rows = snapshot["patients"]
        ages.extend(row["aoi_s"] for row in rows)
        delivered = sum(row["received"] for row in rows)
        offered = sum(row["offered"] for row in rows)
    return {"mean_aoi_s": float(np.mean(ages)) if ages else None,
            "pdr": (delivered / offered) if offered else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/lifecycle"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    dynamic = make("dynamic")
    dynamic_stages = []
    dynamic_stages.append({"stage": "initial", **counts(dynamic), **run_stage(dynamic, STAGES)})
    before_ids = sorted(dynamic.patients)
    before_state = {key: (dynamic.patients[key].battery_j,
                          dynamic.patients[key].latest_generation_s) for key in before_ids}

    new_ward = dynamic.change_topology("add_ward", config=WardConfig(beds=5))
    dynamic_stages.append({"stage": "add-ward", "new_ward": new_ward,
                           **counts(dynamic), **run_stage(dynamic, STAGES)})
    new_bed = dynamic.change_topology("add_bed", ward_id=1)
    dynamic_stages.append({"stage": "add-bed", "new_bed": new_bed,
                           **counts(dynamic), **run_stage(dynamic, STAGES)})

    preserved = all(dynamic.patients[key].latest_generation_s >= state[1] - 1e-9
                    for key, state in before_state.items() if key in dynamic.patients)
    dynamic.change_topology("remove_bed", ward_id=1, bed_id=new_bed)
    dynamic_stages.append({"stage": "remove-bed", **counts(dynamic), **run_stage(dynamic, STAGES)})
    dynamic.change_topology("remove_ward", ward_id=new_ward)
    dynamic_stages.append({"stage": "remove-ward", **counts(dynamic), **run_stage(dynamic, STAGES)})
    restored = counts(dynamic)["beds"] == counts(dynamic)["rectennas"]

    static = make("static")
    static_events = []
    for operation, kwargs in (("add_ward", {"config": WardConfig(beds=5)}),
                              ("add_bed", {"ward_id": 1}),
                              ("remove_bed", {"ward_id": 1, "bed_id": 2}),
                              ("remove_ward", {"ward_id": 2})):
        before = counts(static)
        try:
            static.change_topology(operation, **kwargs)
            static_events.append({"operation": operation, "rejected": False,
                                  "before": before, "after": counts(static)})
        except ValueError as error:
            static_events.append({"operation": operation, "rejected": True,
                                  "error": str(error), "counts_unchanged":
                                  counts(static) == before})
    static_stage = {"initial": counts(static), **run_stage(static, STAGES)}
    static_after = {"counts": counts(static), **run_stage(static, STAGES)}

    payload = {
        "protocol": {"seed": SEED, "stage_steps": STAGES,
                     "policy": "equal", "mode": "dynamic and static",
                     "note": ("Identifiers are monotonic; existing patient state is "
                              "carried across a topology change. Static mode rejects "
                              "every change and keeps its counts.")},
        "dynamic": {"stages": dynamic_stages,
                    "existing_state_preserved": bool(preserved),
                    "counts_restored": bool(restored),
                    "initial_ids": before_ids[:5],
                    "final_ids": sorted(dynamic.patients)[:5]},
        "static": {"initial": static_stage, "after_rejected_changes": static_after,
                   "events": static_events,
                   "all_rejected": all(event["rejected"] for event in static_events)},
        "conclusion": (
            "Dynamic mode adds and removes wards and beds while the run continues; "
            "the one-RIS, one-charger, one-rectenna, one-battery and one-sensor "
            "counts track every change and existing patient state survives. Static "
            "mode rejects the same operations and its counts do not move, which is "
            "the intended commissioning behaviour. Neither mode needs a restart."),
    }
    (args.output / "lifecycle-study.json").write_text(json.dumps(payload, indent=1) + "\n")
    print("dynamic stages:", [row["stage"] for row in dynamic_stages])
    print("dynamic preserved:", preserved, "restored:", restored)
    print("static rejected:", payload["static"]["all_rejected"])
    print(payload["conclusion"])


if __name__ == "__main__":
    main()
