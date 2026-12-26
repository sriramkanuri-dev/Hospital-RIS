"""Tests for the final-study additions: channel reuse, codebook design, ablation
plumbing, energy feasibility analysis and evaluation statistics."""
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from wardrl.hospital import ablation, energy_analysis, final_evaluation, rectenna_validation
from wardrl.hospital.benchmark import run, scenario
from wardrl.hospital.radio import CODE_OBJECTIVES, RadioConfig, WardRadio
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import HospitalSimulation, SimulationConfig, WardAction
from wardrl.hospital.topology import HospitalTopology


def small(wards=3, beds=4, **overrides):
    topology = scenario("C")[0]
    topology = replace(topology, wards=tuple(replace(topology.wards[0], beds=beds)
                                             for _ in range(wards)))
    config, radio = SimulationConfig(), RadioConfig()
    if overrides:
        config = replace(config, **overrides)
    return HospitalSimulation(HospitalTopology(topology), config, radio, seed=5)


# ---------------------------------------------------------------- channel reuse

def test_reuse_channels_partitions_wards_and_is_exported():
    simulation = small(reuse_channels=3)
    snapshot = simulation.snapshot()
    channels = snapshot["ward_channels"]
    assert set(channels) == {1, 2, 3}
    assert len(set(channels.values())) == 3
    assert snapshot["reuse_channels"] == 3
    simulation.step(policy="aoi")
    assert snapshot["reuse_channels"] == 3


def test_event_driven_packet_completion_is_inside_slot_and_legacy_is_unchanged():
    common = dict(interval_s=.25, initial_mix=(0, 0, 1),
                  priority_change_probability=0., fading_std_db=0., reuse_channels=3,
                  min_patient_rate_bps=4200.)
    event = small(wards=1, beds=10, event_driven_packets=True, **common)
    legacy = small(wards=1, beds=10, event_driven_packets=False, **common)
    event_packet_times = []
    legacy_packet_times = []
    for _ in range(8):
        before = event.time_s
        event_state = event.step(policy="fair")
        legacy_state = legacy.step(policy="fair")
        event_packet_times.extend(e["time_s"] for e in event.events
                                  if e["kind"] == "packet" and before < e["time_s"] <= event.time_s)
        legacy_packet_times.extend(e["time_s"] for e in legacy.events
                                   if e["kind"] == "packet" and before < e["time_s"] <= legacy.time_s)
        assert event_state["time_s"] == pytest.approx(legacy_state["time_s"])
    assert event_packet_times and legacy_packet_times
    assert any(not np.isclose(t / .25, round(t / .25)) for t in event_packet_times)
    assert all(np.isclose(t / .25, round(t / .25)) for t in legacy_packet_times)
    for patient in event_state["patients"]:
        assert patient["mean_aoi_s"] == pytest.approx(
            event.patients[patient["id"]].aoi_integral /
            event.patients[patient["id"]].age_duration_s)
    assert event.config.event_driven_packets is True
    assert legacy.config.event_driven_packets is False


def test_historical_100_bed_and_current_110_bed_configs_keep_exact_hospital_counts():
    from pathlib import Path
    from wardrl.hospital.settings import HospitalSettings

    root = Path(__file__).resolve().parents[1]
    expected = (("hospital_100_historical.json", 10, 100, 20),
                ("hospital_v2.json", 11, 110, 23),
                ("hospital_v2_candidate.json", 11, 110, 23))
    for name, wards_count, beds_count, aps_count in expected:
        setup = HospitalSettings.load(root / "configs" / name)
        topology = HospitalTopology(setup.topology)
        inventory = topology.export()["counts"]
        assert inventory["wards"] == wards_count
        assert inventory["beds"] == inventory["sensors"] == inventory["rectennas"] == inventory["batteries"] == beds_count
        assert inventory["access_points"] == aps_count
        assert inventory["ris"] == inventory["chargers"] == wards_count
    candidate = HospitalSettings.load(root / "configs/hospital_v2_candidate.json")
    icu = [w for w in candidate.topology.wards if w.kind == "icu"]
    assert len(icu) == 1 and icu[0].beds == 10 and icu[0].manual_aps == 3
    assert candidate.network.event_driven_packets is True


def test_single_reuse_keeps_every_ward_co_channel():
    simulation = small(reuse_channels=1)
    assert set(simulation.snapshot()["ward_channels"].values()) == {0}


def test_progressively_larger_reuse_reduces_age():
    ages = []
    for reuse in (1, 2, 3):
        result = ablation.evaluate({"reuse_channels": reuse}, {}, "aoi", seed=911, steps=40)
        ages.append(result["weighted_time_average_aoi_s"])
    assert ages[0] > ages[1] > ages[2], ages


def test_reuse_reduces_interference_power():
    simulation = small(reuse_channels=1)
    simulation.step(policy="aoi")
    co_channel = simulation.snapshot()["patients"][0]["sinr"]
    simulation = small(reuse_channels=3)
    simulation.step(policy="aoi")
    reused = simulation.snapshot()["patients"][0]["sinr"]
    assert reused >= co_channel


def test_invalid_reuse_rejected():
    with pytest.raises(ValueError):
        SimulationConfig(reuse_channels=0)
    with pytest.raises(ValueError):
        SimulationConfig(reuse_channels=1.5)


# -------------------------------------------------------------------- codebooks

def test_code_objective_validated_and_applied():
    assert "meanlog" in CODE_OBJECTIVES
    with pytest.raises(ValueError):
        RadioConfig(code_objective="unknown")
    simulation = small()
    radio = simulation.radios[1]
    codes = {objective: simulation.radios[1].coverage_code(objective=objective)
             for objective in CODE_OBJECTIVES}
    assert codes["meanlog"] == radio.coverage_code()
    assert radio.coverage_code(objective="meanlog") == codes["meanlog"]


def test_codebook_modes_are_deterministic_and_bounded():
    first = small()
    second = small()
    for mode in ("targeted", "greedy"):
        from dataclasses import replace as replace_radio

        left = WardRadio(first.topology.wards[0], replace_radio(first.config and RadioConfig(),
                                                                codebook_mode=mode))
        right = WardRadio(second.topology.wards[0], replace_radio(RadioConfig(), codebook_mode=mode))
        assert 1 <= len(left.codebook) <= 17
        assert np.allclose(left.codebook, right.codebook)
        assert left.coverage_code() == right.coverage_code()


def test_unknown_codebook_mode_rejected():
    with pytest.raises(ValueError):
        RadioConfig(codebook_mode="random")


def test_ward_action_airtime_cap_is_optional_and_bounded():
    simulation = small()
    base = simulation.step(policy="aoi")
    simulation = small()
    limited = simulation.step(policy="aoi", actions={1: WardAction(max_packets=1.)})
    assert limited["metrics"]["weighted_interval_mean_aoi_s"] > 0
    assert base["metrics"]["weighted_interval_mean_aoi_s"] > 0


# -------------------------------------------------------------------- benchmark

def test_benchmark_reports_patient_level_rows():
    from wardrl.hospital.benchmark import run

    result = run("A", "aoi", 801, 8, None, {"reuse_channels": 3, "min_patient_rate_bps": 4200.})
    assert len(result["patient_goodput_bps"]) == len(result["patient_aoi_s"]) == 3
    assert len(result["patient_received"]) == len(result["patient_offered"]) == 3
    delivered = sum(result["patient_received"])
    assert result["final_cohort_pdr"] == pytest.approx(
        delivered / max(1, sum(result["patient_offered"])))
    assert 0. <= result["starved_fraction"] <= 1.
    assert result["reuse_channels"] == 3


def test_benchmark_geometry_uses_config_objective():
    result = run("A", "geometry", 801, 6, None, {"reuse_channels": 3})
    assert math.isfinite(result["weighted_time_average_aoi_s"])


# --------------------------------------------------------------- energy analysis

def test_link_budget_reports_model_evidence_and_positive_gain():
    rows, simulation = energy_analysis.link_budgets(beds=3)
    assert len(rows) == 3
    for row in rows:
        assert row.gain_per_w > 0
        assert row.rf_power_w_at_eirp > 0
        assert row.dc_power_w >= 0
        assert row.distance_charger_ris_m > 0 and row.distance_ris_rectenna_m > 0
        assert 0 <= row.incidence_cosine <= 1 and 0 <= row.emergence_cosine <= 1
    assert simulation.rectenna is not None


def test_energy_sensitivity_never_claims_neutrality_under_the_regulatory_ceiling():
    rows, meta = energy_analysis.sensitivity(beds=2)
    assert meta["consumption_j_per_interval"] > 0
    assert meta["required_eirp_w"] > 4.
    assert meta["harvest_to_consumption_ratio"] < 1e-6
    cases = {row["case"] for row in rows}
    assert "required_for_neutrality" in cases
    assert any(row["neutral"] for row in rows if row["case"] == "required_for_neutrality")
    for row in rows:
        if row["case"].startswith("eirp_"):
            assert not row["neutral"]


def test_required_eirp_increases_with_consumption():
    simulation = HospitalSimulation(HospitalTopology(scenario("C")[0]), scenario("C")[1],
                                    scenario("C")[2], seed=1)
    rectenna = simulation.rectenna
    low = energy_analysis.required_eirp(1e-5, 1e-9, rectenna)
    high = energy_analysis.required_eirp(1e-3, 1e-9, rectenna)
    assert high > low


# ------------------------------------------------------------ rectenna evidence

def test_rectenna_table_verifies_and_refits():
    rows = rectenna_validation.load_rows()
    checks, available, absorbed, dc, voltage = rectenna_validation.verify(rows)
    assert checks["all_pass"]
    assert checks["frequency_hz"] == pytest.approx(5.8e9)
    fit = rectenna_validation.analytical_fit(available[available > 0],
                                             np.maximum(dc[available > 0], 1e-30))
    assert 0 < fit["sensitivity_w"] < 1e-2
    assert fit["max_efficiency"] < 1.
    points = rectenna_validation.operating_points(rows)
    assert points["peak_efficiency"] > .05
    assert points["peak_efficiency_dbm"] > -20


def test_rectenna_rerun_is_skipped_without_ngspice(tmp_path):
    report = rectenna_validation.write(tmp_path, rerun=True)
    assert report["rerun"] is None or report["ngspice"]["available"]
    assert report["evidence"]["hardware_measurement"] == "none"


# ------------------------------------------------------------------ statistics

def test_bootstrap_and_paired_difference():
    values = [1., 2., 3., 4., 5.]
    interval = final_evaluation.bootstrap_ci(values, resamples=2000)
    assert interval["mean"] == pytest.approx(3.)
    assert interval["ci_low"] < 3. < interval["ci_high"]
    assert final_evaluation.bootstrap_ci([]) is None
    single = final_evaluation.bootstrap_ci([2.])
    assert single == {"mean": 2., "ci_low": 2., "ci_high": 2., "sd": 0., "n": 1}
    improvement = final_evaluation.paired_difference([2., 2.1, 1.9], [1., 1.1, .9])
    assert improvement["candidate_better"]
    assert improvement["mean_difference"] < 0
    assert final_evaluation.paired_difference([1.], [2.]) is None


def test_jain_index_bounds():
    assert final_evaluation.jain_index([1., 1., 1., 1.]) == pytest.approx(1.)
    assert final_evaluation.jain_index([1., 0., 0., 0.]) == pytest.approx(.25)
    assert final_evaluation.jain_index([0., 0.]) == 0.


def test_targets_reached_counts_runs():
    rows = [{"weighted_time_average_aoi_s": .4, "final_cohort_pdr": .99,
             "deadline_violation_fraction": 0.},
            {"weighted_time_average_aoi_s": .9, "final_cohort_pdr": .8,
             "deadline_violation_fraction": .05}]
    targets = final_evaluation.targets_reached(rows)
    assert targets["pdr_gt_95"] == .5
    assert targets["aoi_lt_500ms"] == .5
    assert targets["all_three"] == .5


def test_summary_preserves_protocol_fields_in_output(tmp_path):
    records = [{"controller": controller, "family": "heuristic",
                "weighted_time_average_aoi_s": aoi, "final_cohort_pdr": pdr,
                "deadline_violation_fraction": 0., "patient_goodput_bps": [1., 2.],
                "patient_received": [2, 2], "patient_offered": [2, 2]}
               for controller, aoi, pdr in (("aoi", .50, .990), ("aoi", .52, .992),
                                            ("geometry", .60, .980), ("geometry", .62, .982))]
    rows = final_evaluation.summarize(records)
    controls = [row["controller"] for row in rows]
    assert controls == ["aoi", "geometry"]
    aoi = next(row for row in rows if row["controller"] == "aoi")
    assert aoi["jain_delivery"]["mean"] == pytest.approx(1.)
    assert aoi["paired_vs_geometry"]["candidate_better"]


# ---------------------------------------------------------------- ablation plan

def test_ablation_plan_covers_every_factor_and_evaluate_is_deterministic():
    rows = ablation.plan(911, 20)
    labels = {label for label, *_ in rows}
    for expected in ("reuse1-aoi", "reuse3-aoi", "objective-meanlog", "codebook-greedy",
                     "attempts-8", "minrate-4200"):
        assert expected in labels
    first = ablation.evaluate({"reuse_channels": 3}, {}, "aoi", seed=913, steps=15)
    second = ablation.evaluate({"reuse_channels": 3}, {}, "aoi", seed=913, steps=15)
    assert first["weighted_time_average_aoi_s"] == second["weighted_time_average_aoi_s"]
    assert 0. <= first["jain_delivery"] <= 1.


def test_ablation_seed_changes_trajectory():
    first = ablation.evaluate({"reuse_channels": 1}, {}, "aoi", seed=911, steps=15)
    second = ablation.evaluate({"reuse_channels": 1}, {}, "aoi", seed=912, steps=15)
    assert first["weighted_time_average_aoi_s"] != second["weighted_time_average_aoi_s"]


def test_deployment_config_is_loadable_if_present():
    path = Path("outputs/final-research/deployment-config.json")
    if not path.is_file():
        pytest.skip("final artifacts not generated in this checkout")
    payload = json.loads(path.read_text())
    settings = HospitalSettings.from_mapping(payload["settings"])
    assert settings.network.reuse_channels == 4
    assert settings.network.association_mode == "sinr"
    assert settings.network.patient_aoi_target_s == .45
    assert settings.radio.code_objective == "meanlog"
    assert settings.radio.max_charging_w == 4.0
    assert sum(ward.beds for ward in settings.topology.wards) == 100
    assert settings.network.adaptive_sampling is True
    assert settings.network.adaptive_backpressure is True
    assert tuple(settings.network.adaptive_sampling_min_s) == (.2, .15, .1)
    assert payload["provenance"]["not_energy_neutral"] is True
    assert payload["provenance"]["best_required_eirp_w"] > 4.0
    tail = payload["provenance"]["measured_tail"]
    assert tail["fraction_patients_lt_500ms"] == 1.
    assert tail["static_worst_patient_mean_aoi_s"] > tail["worst_patient_mean_aoi_s"]


# ------------------------------------------------- sampling and placement study

def test_benchmark_reports_energy_delay_and_queueing_instrumentation():
    result = run("C", "equal", 11, 6, network={"reuse_channels": 3})
    for key in ("mean_rf_w", "mean_dc_w", "mean_delivery_delay_s", "mean_queue_length",
                "mean_consumed_j", "samples_per_patient_interval", "discard_fraction"):
        assert key in result
    assert result["mean_rf_w"] >= 0.
    assert 0. <= result["discard_fraction"] <= 1.
    assert result["samples_per_patient_interval"] > 0.


def test_closed_loop_sampling_changes_workload_but_not_fixed_mode():
    fixed = run("C", "equal", 12, 24, network={"reuse_channels": 3})
    adaptive = run("C", "equal", 12, 24, network={
        "reuse_channels": 3, "adaptive_sampling": True,
        "sampling_intervals_s": (.5, .35, .2), "adaptive_age_target_s": (.25, .22, .18),
        "adaptive_sampling_min_s": (.2, .15, .1), "adaptive_backpressure": True})
    assert adaptive["samples_per_patient_interval"] > fixed["samples_per_patient_interval"]
    # The sampler must never generate more than one sample per patient per interval.
    assert adaptive["samples_per_patient_interval"] <= 1.0001


def test_backpressure_prevents_queue_growth_under_fast_sampling():
    shared = {"reuse_channels": 3, "adaptive_sampling": True,
              "sampling_intervals_s": (.5, .35, .2),
              "adaptive_age_target_s": (.25, .22, .18),
              "adaptive_sampling_min_s": (.2, .15, .1)}
    capped = run("C", "equal", 13, 24, network={**shared, "adaptive_backpressure": True})
    open_loop = run("C", "equal", 13, 24, network={**shared, "adaptive_backpressure": False})
    assert capped["mean_queue_length"] <= open_loop["mean_queue_length"] + 1e-9
    assert capped["discard_fraction"] <= open_loop["discard_fraction"] + 1e-9


def test_adaptive_trigger_requires_configured_age_target():
    quiet = run("C", "equal", 14, 24, network={
        "reuse_channels": 3, "adaptive_sampling": True,
        "adaptive_age_target_s": (4., 4., 4.), "sampling_intervals_s": (.5, .35, .2)})
    timed = run("C", "equal", 14, 24, network={"reuse_channels": 3,
                                              "sampling_intervals_s": (.5, .35, .2)})
    assert quiet["weighted_time_average_aoi_s"] == pytest.approx(
        timed["weighted_time_average_aoi_s"], abs=1e-9)


def test_placement_study_measures_link_and_reports_shortfall():
    from wardrl.hospital import placement_analysis as placement
    result = placement.measure((12., 8., 3.2), 6., 6.5, 64, 4., steps=4)
    assert result["mean_rf_w"] > 0. and result["mean_dc_w"] > 0.
    assert result["mean_dc_w"] < result["mean_rf_w"]
    row = placement.analyse(result, 4.)
    assert row["harvest_to_consumption_ratio"] < 1.
    assert row["energy_neutral"] is False
    assert row["required_eirp_w"] > placement.EIRP_CEILING_W


def test_harvested_power_scales_with_eirp_and_elements():
    low = placement_measure(eirp=1.)
    high = placement_measure(eirp=4.)
    assert high["mean_rf_w"] > 3.5 * low["mean_rf_w"]
    many = placement_measure(elements=256)
    assert many["mean_rf_w"] > 5 * low["mean_rf_w"]


def placement_measure(eirp=4., elements=64):
    from wardrl.hospital import placement_analysis as placement
    return placement.measure((12., 8., 3.2), 6., 6.5, elements, eirp, steps=4)


def test_sampling_summary_keeps_seed_spread_and_energy_accounting():
    from wardrl.hospital import sampling_analysis as sampling
    records = [run("C", "equal", seed, 6, network=dict(sampling.BASE))
               for seed in (21, 22)]
    for record, case in zip(records, sampling.CASES):
        record["case"] = "periodic-baseline"
        record["policy"] = "equal"
    rows = sampling.summarise(records)
    assert len(rows) == 1
    row = rows[0]
    assert row["runs"] == 2
    assert row["aoi_sd"] is not None and row["aoi_sd"] >= 0.
    assert row["mean_consumed_j"] is not None and row["mean_consumed_j"] > 0.
    assert row["samples_per_patient_interval"] > 0.
    csv = sampling.csv_rows(rows)
    assert csv.splitlines()[0].startswith("case,policy")
    assert len(csv.splitlines()) == 2


# ------------------------------------------------ individual-stream tail study

def test_fair_policy_tracks_individual_streams():
    consequence = run("C", "fair", 31, 8, network={
        "reuse_channels": 4, "association_mode": "sinr", "patient_aoi_target_s": .45})
    assert 0. <= consequence["fraction_patients_mean_aoi_lt_500ms"] <= 1.
    assert consequence["worst_patient_mean_aoi_s"] >= consequence["p95_patient_mean_aoi_s"]
    assert len(consequence["patient_mean_aoi_s"]) == 100
    assert consequence["mode"] == "dynamic"


def test_static_plan_never_hands_over():
    network = {"reuse_channels": 4, "association_mode": "sinr"}
    static = run("C", "fair", 32, 12, network=network, mode="static")
    dynamic = run("C", "fair", 32, 12, network=network, mode="dynamic")
    assert static["handovers_final_cohort"] == 0
    assert dynamic["handovers_final_cohort"] > 0
    assert static["mode"] == "static"


def test_predictive_scheduler_produces_finite_metrics():
    result = run("C", "predictive", 33, 8, network={"reuse_channels": 4})
    assert math.isfinite(result["weighted_time_average_aoi_s"])
    assert result["final_cohort_pdr"] >= 0.


def test_joint_policy_chooses_sampling_and_association():
    from wardrl.hospital.learning import HierarchicalPolicy, observe
    simulation = small()
    model = HierarchicalPolicy(0, joint_control=True)
    actions, _, log_probability, entropy, value = model.decision(observe(simulation, simulation.snapshot()))
    assert len(actions) == len(simulation.topology.wards)
    for action in actions.values():
        assert action.sampling_scale in model.sampling_choices
        assert action.association_mode in model.association_choices
    assert math.isfinite(float(log_probability)) and math.isfinite(float(value))
    assert math.isfinite(float(entropy))


def test_compatible_actions_pin_unexecutable_heads_and_replay_exactly():
    import torch
    from wardrl.hospital.learning import HierarchicalPolicy, observe
    simulation = small()
    model = HierarchicalPolicy(3, joint_control=True)
    model.compatible_actions = True
    observation = observe(simulation, simulation.snapshot())
    actions, choices, log_probability, entropy, value = model.decision(observation)
    for ward in simulation.topology.wards:
        action = actions[ward.id]
        assert action.rate_fraction == 1.
        assert action.patient_weights == {}
        assert action.ap_limit == len(ward.access_points)
        assert action.max_packets == 1.
        assert action.sampling_scale in model.sampling_choices
        assert action.association_mode in model.association_choices
    # The PPO replay path must reproduce the exact same probability over the
    # reduced action set; otherwise a compatible fine-tune would be biased.
    _, _, replay, _, _ = model.decision(observation, choices)
    assert torch.allclose(log_probability, replay)
    assert math.isfinite(float(entropy)) and math.isfinite(float(value))


def test_sampling_scale_reduces_generated_samples():
    base = {"reuse_channels": 4, "adaptive_sampling": True, "adaptive_backpressure": True}
    fast = run("C", "fair", 34, 16, network={**base, "sampling_scale": 1.})
    slow = run("C", "fair", 34, 16, network={**base, "sampling_scale": 2.5})
    assert slow["samples_per_patient_interval"] < fast["samples_per_patient_interval"]
    assert slow["final_cohort_pdr"] > .9


def test_tail_summary_reports_tail_and_lifetime():
    from wardrl.hospital import tail_analysis
    records = [run("C", "fair", seed, 6, network=dict(tail_analysis.BASE))
               for seed in (41, 42)]
    row = tail_analysis.summary(records)
    assert row["runs"] == 2
    assert row["aoi_sd"] is not None and row["aoi_sd"] >= 0.
    assert row["worst_patient_mean_aoi_s"] >= row["p95_patient_mean_aoi_s"]
    assert row["battery_lifetime_h"] is None or row["battery_lifetime_h"] > 0.


def test_presets_preserve_the_measured_closed_loop_configuration():
    from wardrl.hospital import presets
    network = presets.network("adaptive-closed-loop")
    assert network["adaptive_sampling"] is True
    assert network["adaptive_backpressure"] is True
    assert network["adaptive_stale_replacement"] is False
    assert network["reuse_channels"] == 3
    assert network["sampling_intervals_s"] == (.5, .35, .2)


# --------------------------------------------------- sensor architecture study

def test_sensor_architecture_extends_lifetime_without_changing_freshness():
    from wardrl.hospital import sensor_analysis
    base = run("C", "fair", 51, 8, network=dict(sensor_analysis.BASE))
    efficient = run("C", "fair", 51, 8, network={
        **sensor_analysis.BASE, "idle_w": 50e-6, "transmit_j": 100e-6, "reception_j": 10e-6})
    assert base["mean_net_battery_j"] < 0.
    assert efficient["mean_net_battery_j"] > base["mean_net_battery_j"]
    assert efficient["weighted_time_average_aoi_s"] <= base["weighted_time_average_aoi_s"] + .01
    assert sensor_analysis.CASES["efficient-radio"]["transmit_j"] == 100e-6


def test_joint_summary_is_consistent_if_present():
    path = Path("outputs/final-research/training-joint/summary.json")
    if not path.is_file():
        pytest.skip("joint campaign not generated in this checkout")
    payload = json.loads(path.read_text())
    arms = {row["arm"] for row in payload["rows"]}
    assert "joint-s331-best" in arms
    assert "control-s332-best" in arms
    for row in payload["rows"]:
        assert 0. < row["pdr"] <= 1.
        assert row["aoi_s"] > 0.
        if row["mean_sampling_scale"] is not None:
            assert 0.25 <= row["mean_sampling_scale"] <= 3.
    assert payload["conclusion"]


def test_ris512_candidate_preserves_topology_and_passive_power_bounds():
    from wardrl.hospital.settings import HospitalSettings
    from wardrl.hospital.radio import WardRadio, LIGHT_SPEED
    from wardrl.hospital.topology import HospitalTopology

    settings = HospitalSettings.load("configs/hospital_v2_ris512_candidate.json")
    counts = HospitalTopology(settings.topology).export()["counts"]
    assert counts == {"wards": 11, "ris": 11, "chargers": 11, "beds": 110,
                      "rectennas": 110, "sensors": 110, "batteries": 110,
                      "access_points": 23, "general_wards": 10, "icu_wards": 1,
                      "general_beds": 100, "icu_beds": 10}
    assert settings.radio.elements == 512
    assert settings.radio.aperture_m == 1.2
    assert settings.radio.phase_bits == 2
    assert settings.radio.spacing_m < LIGHT_SPEED / settings.radio.communication_hz / 2
    assert settings.radio.code_objective == "minimax"
    for ward in HospitalTopology(settings.topology).wards:
        radio = WardRadio(ward, settings.radio)
        assert len(radio.codebook[0]) == 512
        assert np.max(radio.energy_gain.sum(axis=1)) <= 1. + 1e-12
        assert np.max(np.sum(np.abs(radio.reflected) ** 2, axis=(1, 2))) <= 1. + 1e-12


def test_icu_handover_overrides_are_optional_and_nonnegative():
    from dataclasses import replace
    from wardrl.hospital.settings import HospitalSettings

    base = HospitalSettings.load("configs/hospital_v2_selected.json").network
    assert base.icu_handover_hysteresis_db is None
    tuned = replace(base, icu_handover_hysteresis_db=0.,
                    icu_min_residence_s=.25, icu_handover_penalty=0.)
    assert tuned.icu_handover_hysteresis_db == 0.
    assert tuned.icu_min_residence_s == .25
    with pytest.raises(ValueError):
        replace(base, icu_min_residence_s=-.1)
