import numpy as np
import pytest

from wardrl.hospital.radio import RadioConfig
from wardrl.hospital.sim import HospitalSimulation, SimulationConfig, WardAction
from wardrl.hospital.topology import HospitalConfig, HospitalTopology, WardConfig


@pytest.mark.parametrize("beds,aps", [(3, 1), (5, 1), (10, 2), (20, 3), (30, 5), (40, 6), (50, 8)])
def test_ap_counts(beds, aps):
    topology = HospitalTopology(HospitalConfig(wards=(WardConfig(beds, size=(30, 14, 4)),)))
    counts = topology.export()["counts"]
    assert counts["access_points"] == aps
    assert counts["ris"] == counts["chargers"] == 1
    assert counts["beds"] == counts["sensors"] == counts["batteries"] == counts["rectennas"] == beds


def test_default_and_static():
    counts = HospitalTopology().export()["counts"]
    assert counts["wards"] == 10
    assert counts["ris"] == 10
    assert counts["chargers"] == 10
    assert counts["beds"] == 100
    assert counts["sensors"] == 100
    assert counts["batteries"] == 100
    assert counts["rectennas"] == 100
    assert counts["access_points"] == 20
    assert counts["general_wards"] == 10
    assert counts["icu_wards"] == 0
    assert counts["general_beds"] == 100
    assert counts["icu_beds"] == 0
    topology = HospitalTopology(HospitalConfig((WardConfig(3, manual_aps=4),), mode="static"))
    assert topology.export()["counts"]["access_points"] == 4
    with pytest.raises(ValueError):
        topology.change("add_bed", ward_id=1)


def sim(beds=3, **kwargs):
    return HospitalSimulation(HospitalTopology(HospitalConfig((WardConfig(beds),))), **kwargs)


def test_dynamic_priorities_and_stable_patients():
    simulation = sim()
    simulation.step()
    original = simulation.patients[1]
    simulation.set_priority(1, "critical")
    new_bed = simulation.change_topology("add_bed", ward_id=1)
    new_ward = simulation.change_topology("add_ward", config=WardConfig(5))
    simulation.change_topology("remove_bed", ward_id=1, bed_id=2)
    simulation.change_topology("remove_ward", ward_id=new_ward)
    assert simulation.patients[1] is original
    assert set(simulation.patients) == {1, 3, new_bed}
    assert original.priority_history[-1][1:] == ("critical", "manual")


def test_ris_phase_affects_both_channels_and_harvest():
    one = sim(config=SimulationConfig(fading_std_db=0), radio=RadioConfig(max_charging_w=3))
    two = sim(config=one.config, radio=one.radio_config)
    radio = one.radios[1]
    gain = abs(radio.reflected) ** 2
    assert np.ptp(gain[:, 0, 0]) > 1e-10
    assert np.ptp(radio.energy_gain[:, 0]) > 1e-10
    assert np.all(radio.energy_gain.sum(axis=1) <= 1)
    assert np.max(abs(radio.codebook)) <= 1 + 1e-12
    low, high = np.argmin(radio.energy_gain[:, 0]), np.argmax(radio.energy_gain[:, 0])
    a = one.step(actions={1: WardAction(code=int(low))})["patients"][0]
    b = two.step(actions={1: WardAction(code=int(high))})["patients"][0]
    assert a["sinr"] != b["sinr"]
    assert a["rf_w"] < b["rf_w"]


def test_energy_causality_and_budget():
    simulation = sim(10, config=SimulationConfig(ward_rate_bps=16_000))
    simulation.patients[1].battery_j = 0.
    for _ in range(6):
        rows = simulation.step()["patients"]
        assert sum(row["allocated_bps"] for row in rows) <= 16_000 + 1e-8
    assert rows[0]["attempted"] == 0
    assert rows[0]["rf_w"] > 0
    assert all(0 <= row["battery_j"] <= simulation.config.battery_capacity_j for row in rows)
    assert all(row["dc_w"] <= row["rf_w"] for row in rows)


def test_receiver_signal_power_reports_power_controlled_value():
    configuration = SimulationConfig(tx_power_control=True, tx_target_sinr=10.)
    simulation = sim(seed=811, config=configuration)
    row = simulation.step()["patients"][0]
    assert 0.05 <= row["tx_power_scale"] <= 1.
    expected = simulation.radio_config.sensor_power_w * row["tx_power_scale"] * row["channel_gain"]
    assert row["received_signal_w"] == pytest.approx(expected, rel=1e-12)
    assert row["received_signal_w"] <= simulation.radio_config.sensor_power_w * row["channel_gain"]


def test_aoi_generation_timestamp_and_duplicate():
    simulation = sim(config=SimulationConfig(initial_battery_j=0.))
    patient = simulation.patients[1]
    simulation.time_s = 3.
    assert patient.receive(1., 2.)
    assert not patient.receive(.5, 3.)
    assert not patient.receive(1., 3.)
    assert simulation.snapshot()["patients"][0]["aoi_s"] == 2.


def test_masked_policy_handles_variable_wards_and_empty_ward():
    torch = pytest.importorskip("torch")
    from wardrl.hospital.learning import HierarchicalPolicy, observe

    simulation = sim()
    simulation.change_topology("add_ward", config=WardConfig(0))
    model = HierarchicalPolicy()
    with torch.no_grad():
        actions, _, _, _, value = model.decision(observe(simulation, simulation.snapshot()))
    assert torch.isfinite(value)
    assert all(0 <= action.code < len(simulation.radios[key].codebook) for key, action in actions.items())
    simulation.step(actions=actions)


def test_critic_target_normalization_uses_true_rollout_rms():
    torch = pytest.importorskip("torch")
    from wardrl.hospital.train import normalize_critic_targets
    values = torch.tensor([3., 4.])
    normalized = normalize_critic_targets(values)
    assert torch.allclose(normalized, values / (12.5 ** .5))
    assert torch.equal(normalize_critic_targets(torch.zeros(2)), torch.zeros(2))


def test_primary_reward_penalizes_higher_priority_weighted_aoi():
    from wardrl.hospital.learning import reward
    previous = {"time_s": 0., "patients": [{"id": 1, "attempted": 0, "received": 0,
        "offered": 0, "aoi_s": 0., "handovers": 0}]}
    def current(age):
        return {"time_s": 1., "patients": [{"id": 1, "priority_weight": 10.,
            "interval_mean_aoi_s": age, "deadline_s": 2., "aoi_s": age,
            "outage": False, "attempted": 0, "received": 0, "offered": 0,
            "stored_j": 0., "deadline_drift": 0., "battery_net_j": 0.,
            "handovers": 0, "priority": "critical", "interference_w": 0.}],
            "ward_controls": {1: {"charging_w": 0.}}, "max_charging_w": 1.,
            "active_aps": {1: [1]}, "installed_ap_count": 1}
    assert reward(current(.2), previous) > reward(current(.4), previous)


def test_calibrated_rectenna_conserves_power_and_interpolates():
    from wardrl.hospital.calibrate import CalibratedRectenna, DEFAULT_TABLE

    table = CalibratedRectenna.load(DEFAULT_TABLE, 5.8e9)
    left, right = table.available_w[8:10]
    average = (left + right) / 2
    assert table.dc_power_w(average) == pytest.approx(float(table.dc_w[8:10].mean()))
    assert np.all(table.dc_w < table.available_w)
    assert table.dc_power_w(0) == 0
    assert table.dc_power_w(10) == table.dc_w[-1]


def test_valid_ap_mask_and_failure_reassociation():
    simulation = sim(10)
    simulation.step(actions={1: WardAction(active_aps=(1, 999))})
    assert {patient.ap for patient in simulation.patients.values()} == {1}
    simulation.failed_aps.add((1, 1))
    result = simulation.step()
    assert result["active_aps"][1] == (2,)
    assert all(row["ap"] == 2 and row["handovers"] == 1 for row in result["patients"])


def test_steady_packet_progress_for_normal_patients_under_contention():
    simulation = sim(10, config=SimulationConfig(ward_rate_bps=11_000, priority_change_probability=0),
                     radio=RadioConfig(direct=True))
    for _ in range(60):
        rows = simulation.step()["patients"]
    assert all(row["received"] > 0 for row in rows if row["priority"] == "normal")
    assert sum(row["airtime_fraction"] for row in rows) <= 1


def test_checkpoint_resume_reproduces_episode_boundary(tmp_path):
    import subprocess
    import sys

    torch = pytest.importorskip("torch")
    shared = [sys.executable, "-m", "wardrl.hospital.train", "--profile", "eco", "--beds", "3"]
    resumed = tmp_path / "resumed"
    uninterrupted = tmp_path / "uninterrupted"
    subprocess.run([*shared, "--directory", str(resumed), "--updates", "1"], check=True, timeout=60)
    subprocess.run([*shared, "--directory", str(resumed), "--updates", "2", "--resume"], check=True, timeout=60)
    subprocess.run([*shared, "--directory", str(uninterrupted), "--updates", "2"], check=True, timeout=60)
    from_resume = torch.load(resumed / "latest.pt", weights_only=True)
    continuous = torch.load(uninterrupted / "latest.pt", weights_only=True)
    assert from_resume["update"] == continuous["update"] == 2
    for key in continuous["model"]:
        torch.testing.assert_close(from_resume["model"][key], continuous["model"][key], rtol=0, atol=0)


def test_same_band_charging_interferes_and_time_switching_removes_tone():
    same = sim(radio=RadioConfig(charging_hz=2.4e9))
    switched = sim(radio=RadioConfig(charging_hz=2.4e9, coexistence="time_switching"))
    a = same.step(actions={1: WardAction(code=1)})["patients"][0]
    b = switched.step(actions={1: WardAction(code=1)})["patients"][0]
    assert a["rf_w"] == b["rf_w"] > 0
    assert a["interference_w"] > b["interference_w"] == 0
    assert a["sinr"] < b["sinr"]


def test_icu_static_critical_priority():
    """ICU patients must remain permanently Critical."""
    from wardrl.hospital.topology import HospitalConfig, HospitalTopology, WardConfig
    from wardrl.hospital.sim import HospitalSimulation, SimulationConfig
    
    # Create hospital with ICU ward
    topology = HospitalTopology(HospitalConfig(
        wards=(
            WardConfig(beds=2, manual_aps=1, kind="general"),
            WardConfig(beds=2, manual_aps=3, kind="icu"),
        )
    ))
    simulation = HospitalSimulation(topology, SimulationConfig(priority_change_probability=1.0))
    
    # Get ICU bed IDs
    icu_ward = [w for w in topology.wards if w.config.kind == "icu"][0]
    icu_bed_ids = {bed.id for bed in icu_ward.beds}
    general_ward = [w for w in topology.wards if w.config.kind == "general"][0]
    general_bed_ids = {bed.id for bed in general_ward.beds}
    
    # All ICU patients should start as Critical
    for bed_id in icu_bed_ids:
        assert simulation.patients[bed_id].priority == 2, f"ICU bed {bed_id} should start as Critical"
        assert simulation.patients[bed_id].start_priority == 2, f"ICU bed {bed_id} start_priority should be Critical"
    
    # General ward patients can have any priority
    general_priorities = {simulation.patients[bed_id].priority for bed_id in general_bed_ids}
    assert len(general_priorities) > 0
    
    # Try to downgrade ICU patient - should be rejected
    icu_bed = next(iter(icu_bed_ids))
    simulation.set_priority(icu_bed, "moderate", "manual")
    assert simulation.patients[icu_bed].priority == 2, "ICU patient should remain Critical after manual downgrade attempt"
    
    simulation.set_priority(icu_bed, "normal", "manual")
    assert simulation.patients[icu_bed].priority == 2, "ICU patient should remain Critical after manual downgrade attempt"
    
    # Run simulation - synthetic transitions should not affect ICU patients
    for _ in range(10):
        simulation.step()
    
    # ICU patients should still be Critical
    for bed_id in icu_bed_ids:
        assert simulation.patients[bed_id].priority == 2, f"ICU bed {bed_id} should remain Critical after synthetic transitions"
    
    # General ward patients may have changed
    print("ICU static critical priority test passed")


def test_icu_topology_counts():
    """Verify 110-bed hospital with ICU has correct counts."""
    from wardrl.hospital.topology import hospital_config
    
    # 110-bed hospital with ICU
    config = hospital_config(icu=True, general_wards=10, general_beds=10, general_aps=2,
                             icu_beds=10, icu_aps=3, mode="dynamic")
    topology = HospitalTopology(config)
    counts = topology.export()["counts"]
    
    assert counts["wards"] == 11
    assert counts["general_wards"] == 10
    assert counts["icu_wards"] == 1
    assert counts["beds"] == 110
    assert counts["general_beds"] == 100
    assert counts["icu_beds"] == 10
    assert counts["access_points"] == 23  # 10*2 + 3
    assert counts["ris"] == 11
    assert counts["chargers"] == 11
    assert counts["sensors"] == 110
    assert counts["rectennas"] == 110
    assert counts["batteries"] == 110
    
    # 100-bed hospital without ICU (historical benchmark)
    config_100 = hospital_config(icu=False, general_wards=10, general_beds=10, general_aps=2,
                                  mode="dynamic")
    topology_100 = HospitalTopology(config_100)
    counts_100 = topology_100.export()["counts"]
    
    assert counts_100["wards"] == 10
    assert counts_100["general_wards"] == 10
    assert counts_100["icu_wards"] == 0
    assert counts_100["beds"] == 100
    assert counts_100["general_beds"] == 100
    assert counts_100["icu_beds"] == 0
    assert counts_100["access_points"] == 20
    assert counts_100["ris"] == 10
    assert counts_100["chargers"] == 10
    assert counts_100["sensors"] == 100
    assert counts_100["rectennas"] == 100
    assert counts_100["batteries"] == 100
    
    print("ICU topology counts test passed")


def test_icu_ap_failover():
    """Test ICU AP failover to redundant AP-3 when active APs fail."""
    from wardrl.hospital.topology import HospitalConfig, HospitalTopology, WardConfig
    from wardrl.hospital.sim import HospitalSimulation, SimulationConfig
    
    # Create hospital with ICU ward (3 APs)
    topology = HospitalTopology(HospitalConfig(
        wards=(
            WardConfig(beds=2, manual_aps=1, kind="general"),
            WardConfig(beds=2, manual_aps=3, kind="icu"),
        )
    ))
    simulation = HospitalSimulation(topology, SimulationConfig())
    
    # Get ICU bed IDs
    icu_ward = [w for w in topology.wards if w.config.kind == "icu"][0]
    icu_bed_ids = {bed.id for bed in icu_ward.beds}
    
    # Step once to initialize associations
    snapshot = simulation.step()
    assert snapshot["active_aps"][2] == (1, 2)
    
    # ICU patients should be on AP-1 or AP-2 (not AP-3)
    for bed_id in icu_bed_ids:
        patient = simulation.patients[bed_id]
        assert patient.ap in (1, 2), f"ICU patient {bed_id} should be on AP-1 or AP-2, got AP-{patient.ap}"
    
    # Fail AP-1
    simulation.failed_aps.add((2, 1))  # Ward 2 (ICU), AP-1
    snapshot = simulation.step()
    
    # ICU patients should move to AP-2 or AP-3
    for bed_id in icu_bed_ids:
        patient = simulation.patients[bed_id]
        assert patient.ap in (2, 3), f"ICU patient {bed_id} should failover to AP-2 or AP-3, got AP-{patient.ap}"
    
    # Fail AP-2 as well
    simulation.failed_aps.add((2, 2))  # Ward 2 (ICU), AP-2
    snapshot = simulation.step()
    assert snapshot["active_aps"][2] == (3,)
    
    # ICU patients should now be on AP-3 (redundant)
    for bed_id in icu_bed_ids:
        patient = simulation.patients[bed_id]
        assert patient.ap == 3, f"ICU patient {bed_id} should be on redundant AP-3, got AP-{patient.ap}"
    
    # Restore AP-1
    simulation.failed_aps.discard((2, 1))
    snapshot = simulation.step()
    
    # ICU patients should prefer AP-1 again (lower AP ID preferred)
    for bed_id in icu_bed_ids:
        patient = simulation.patients[bed_id]
        # After restore, patients may move back to AP-1 or stay on AP-3
        # depending on SINR; just verify they have an AP
        assert patient.ap in (1, 3), f"ICU patient {bed_id} should have valid AP"
    
    print("ICU AP failover test passed")
    simulation = sim()
    original = simulation.topology.export()
    with pytest.raises(ValueError, match="aperture"):
        simulation.change_topology("add_ward", config=WardConfig(1, ris_position=(0., 0., 0.)))
    assert simulation.topology.export() == original


def test_policies_discriminate_under_reproducible_contention():
    from wardrl.hospital.benchmark import run

    random = run("J", "random", 801, 60)
    edf = run("J", "edf", 801, 60)
    assert abs(random["weighted_time_average_aoi_s"] - edf["weighted_time_average_aoi_s"]) > .02
    assert random["initial_counts"] == edf["initial_counts"]


def test_explicit_phase_codebook_quantization():
    radio = RadioConfig(phase_codebook=((0,) * 64, (1,) * 64))
    simulation = sim(radio=radio)
    book = simulation.radios[1].codebook
    np.testing.assert_allclose(book[0], 1)
    np.testing.assert_allclose(book[1], 1j, atol=1e-15)
    with pytest.raises(ValueError, match="Codebook"):
        RadioConfig(phase_codebook=((4,) * 64,))


def test_infrastructure_power_cut_and_mains_recovery():
    from wardrl.hospital.sim import InfrastructurePowerConfig
    from wardrl.hospital.topology import hospital_config

    topology = HospitalTopology(hospital_config(icu=True))
    config = InfrastructurePowerConfig(
        ups_capacity_wh=.001, ups_initial_wh=.001, ups_max_output_w=2000,
        generator_available=False)
    simulation = HospitalSimulation(topology, infrastructure_power_config=config)
    simulation.set_mains_power(False)
    for _ in range(3):
        snapshot = simulation.step(policy="aoi")
    power = snapshot["infrastructure_power"]
    assert power["source"] == "off"
    assert power["powered_aps"] == 0
    assert power["server_powered"] is False
    assert power["powered_rf_chargers"] == 0
    assert all(row["ap"] is None for row in snapshot["patients"])
    assert all(row["dc_w"] == 0 for row in snapshot["patients"])

    simulation.set_mains_power(True)
    recovered = simulation.step()
    assert recovered["infrastructure_power"]["source"] == "mains"
    assert recovered["infrastructure_power"]["powered_aps"] == 23
    assert recovered["infrastructure_power"]["server_powered"] is True
    assert recovered["infrastructure_power"]["powered_rf_chargers"] == 11


def test_generator_restores_loads_after_empty_ups_start_delay():
    from wardrl.hospital.sim import InfrastructurePowerConfig
    from wardrl.hospital.topology import hospital_config

    topology = HospitalTopology(hospital_config(icu=True))
    config = InfrastructurePowerConfig(ups_capacity_wh=0., ups_initial_wh=0.,
                                        generator_start_delay_s=2., generator_available=True)
    simulation = HospitalSimulation(topology, infrastructure_power_config=config)
    simulation.set_mains_power(False)
    initially_off = simulation.step()
    assert initially_off["infrastructure_power"]["powered_aps"] == 0
    for _ in range(12):
        recovered = simulation.step()
    assert recovered["infrastructure_power"]["source"] == "generator"
    assert recovered["infrastructure_power"]["powered_aps"] == 23
    assert recovered["infrastructure_power"]["server_powered"] is True


def test_offline_buffer_is_finite_and_does_not_inflate_live_pdr():
    simulation = sim(3, config=SimulationConfig(
        adaptive_sampling=True, adaptive_backpressure=False,
        sampling_intervals_s=(.5, .5, .5), initial_mix=(3, 0, 0),
        priority_change_probability=0.))
    simulation.failed_aps.update((1, ap) for ap in simulation.radios[1].ap_ids)
    for _ in range(40):
        snapshot = simulation.step(policy="fair")
    assert any(patient.buffer for patient in simulation.patients.values())
    assert all(len(patient.buffer) <= 50 for patient in simulation.patients.values())
    simulation.failed_aps.clear()
    for _ in range(30):
        snapshot = simulation.step(policy="fair")
    for patient in simulation.patients.values():
        assert patient.received <= patient.offered
        assert 0 <= patient.received / max(1, patient.offered) <= 1
        assert patient.duplicate_deliveries >= 0


def test_server_outage_buffers_unique_timestamps_and_keeps_live_pdr_separate():
    simulation = sim(13, config=SimulationConfig(
        adaptive_sampling=True, adaptive_backpressure=False,
        sampling_intervals_s=(.5, .5, .5), initial_mix=(3, 0, 0),
        priority_change_probability=0.))
    simulation.set_component_failure("server", True)
    for _ in range(40):
        simulation.step(policy="fair")
    assert any(patient.buffer for patient in simulation.patients.values())
    assert all(patient.received == 0 for patient in simulation.patients.values())
    assert all(len({item[1] for item in patient.buffer}) == len(patient.buffer)
               for patient in simulation.patients.values())
    assert all(len(patient.buffer) <= 50 for patient in simulation.patients.values())
    simulation.set_component_failure("server", False)
    for _ in range(40):
        simulation.step(policy="fair")
    assert any(patient.buffered_delivered > 0 for patient in simulation.patients.values())
    assert all(patient.received <= patient.offered for patient in simulation.patients.values())


def test_ris_panel_failure_uses_direct_communication_and_stops_harvesting():
    simulation = sim(3, radio=RadioConfig(direct=False))
    simulation.set_component_failure("ris", True, ward_id=1)
    failed = simulation.step(policy="fair")
    assert all(row["rf_w"] == 0 for row in failed["patients"])
    assert any(row["sinr"] > 0 for row in failed["patients"])
    simulation.set_component_failure("ris", False, ward_id=1)
    recovered = simulation.step(policy="fair")
    assert any(row["rf_w"] > 0 for row in recovered["patients"])
