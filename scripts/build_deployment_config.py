#!/usr/bin/env python3
"""Regenerate the deployment configuration from measured evidence.

The configuration is a control-plane proposal, not an energy claim. Its values
are taken from the factor studies and re-applied through ``HospitalSettings`` so
that the exported JSON can be loaded by the simulator, the web services and the
tests without a parallel schema.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from wardrl.hospital.settings import HospitalSettings  # noqa: E402

DEFAULT = ROOT / "outputs/final-research/deployment-config.json"


def measured(root, relative):
    path = root / relative
    return json.loads(path.read_text()) if path.is_file() else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT / "outputs/final-research")
    parser.add_argument("--output", type=Path, default=DEFAULT)
    args = parser.parse_args()

    if args.output.is_file():
        settings = HospitalSettings.from_mapping(
            json.loads(args.output.read_text())["settings"])
    else:
        from wardrl.hospital.settings import HospitalConfig, WardConfig
        settings = HospitalSettings(topology=HospitalConfig(
            wards=tuple(WardConfig(10) for _ in range(10))))
    network = settings.network

    # Values established by the factor studies (see docs/FINAL_RESEARCH_REPORT.md).
    updates = {"reuse_channels": 4, "min_patient_rate_bps": 4200.,
               # Individual fairness cap and best-instantaneous-SINR association
               # are what bring the worst patient's time average under 0.5 s.
               "association_mode": "sinr", "patient_aoi_target_s": .45,
               "sampling_scale": 1.0,
               # closed-loop sampling: sample again once the server copy is
               # older than the target and the previous sample has been sent
               "adaptive_sampling": True, "adaptive_backpressure": True,
               "adaptive_stale_replacement": False,
               "sampling_intervals_s": (.5, .35, .2),
               "adaptive_age_target_s": (.25, .22, .18),
               "adaptive_sampling_min_s": (.2, .15, .1)}
    from dataclasses import replace
    # The proposal uses the whole 4 W EIRP ceiling so that the negative energy
    # result is not an artefact of an under-powered charger.
    settings = replace(settings, network=replace(network, **updates),
                       radio=replace(settings.radio, max_charging_w=4.0))

    sampling = measured(args.root, "sampling/sampling-matrix.json")
    heldout = {}
    if sampling:
        for row in sampling["heldout"]["rows"]:
            if row["case"] == "adaptive-closed-loop" and row["policy"] == "equal":
                heldout = {"aoi_s": row["aoi_s"], "pdr": row["pdr"],
                           "samples_per_patient_interval": row["samples_per_patient_interval"],
                           "seeds": sampling["protocol"]["heldout_seeds"]}
    energy = measured(args.root, "placement/placement-study.json")
    tail = measured(args.root, "tail/tail-study.json")
    tail_evidence = {}
    if tail:
        association = next((row for row in tail["association"]["rows"]
                            if row["case"] == "reuse4-sinr"), None)
        static = next((row for row in tail["modes"]["rows"]
                       if row["mode"] == "static"), None)
        if association:
            tail_evidence = {
                "seeds": tail["protocol"]["heldout_seeds"],
                "weighted_aoi_s": association["aoi_s"],
                "worst_patient_mean_aoi_s": association["worst_patient_mean_aoi_s"],
                "p95_patient_mean_aoi_s": association["p95_patient_mean_aoi_s"],
                "fraction_patients_lt_500ms": association["fraction_patients_lt_500ms"],
                "static_worst_patient_mean_aoi_s": (static or {}).get(
                    "worst_patient_mean_aoi_s"),
                "recommended_scheduler": "fair",
            }

    payload = {
        "settings": settings.export(),
        "provenance": {
            "name": "final-research deployment",
            "channel_plan": "ward w uses channel (w-1) mod 4",
            "rationale": ("reuse 3 removes inter-ward co-channel interference; targeted mean-log "
                          "codebook is the best measured RIS objective; 4200 bit/s per-patient "
                          "floor adds a further 1.3% AoI improvement; closed-loop sampling "
                          "regenerates a sample only after the previous one has been served; "
                          "reuse 4 with best-SINR association and the fair scheduler keeps every "
                          "patient's time-average AoI under 0.5 s on independent seeds"),
            "measured_holdout": heldout,
            "sampling_evidence": "outputs/final-research/sampling/sampling-matrix.json",
            "tail_evidence": "outputs/final-research/tail/tail-study.json",
            "measured_tail": tail_evidence,
            "not_energy_neutral": True,
            "energy_note": "outputs/final-research/energy-analysis/link-budget.json",
            "placement_note": ("re-siting the RIS and charger beside the beds raises harvested "
                               "power by up to five orders of magnitude but remains far below "
                               "the node load: outputs/final-research/placement/placement-study.json"),
            "best_required_eirp_w": (energy or {}).get("best_required_eirp_w"),
            "controller_reference": "outputs/guided-experiments-500/curriculum/best.pt",
            "historical_note": ("historical runs keep the periodic sampling defaults; this "
                                "configuration is a proposal and is never used to overwrite "
                                "preserved results"),
        },
    }
    args.output.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
