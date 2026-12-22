"""Dynamic network conditions shared by the Python simulator and persistent ns-3.

The scenario (shadowing, AP faults, deterioration) is generated once per seed by
wardrl.hospital.dynamics and must be applied identically by both simulators.
"""
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from hospital_ns3 import persistent_hospital
from hospital_ns3.ns3_adapter import _station_action
from hospital_ns3.persistent_hospital import silent_watchdog_due
from wardrl.hospital.dynamics import DynamicScenario
from wardrl.hospital.settings import HospitalSettings

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
BINARY = ROOT / 'build/hospital-ns3'
STATIC = ROOT / 'config/hospital_v2_selected.json'


def dynamic_settings(**network):
    settings = HospitalSettings.load(STATIC)
    values = dict(priority_change_probability=0., dynamic_shadowing_std_db=3., dynamic_shadowing_tau_s=5.,
                  dynamic_ap_failure_rate_per_s=1 / 60, dynamic_escalation_rate_per_s=1 / 120,
                  dynamic_nakagami_m=0.)
    values.update(network)
    return replace(settings, network=replace(settings.network, **values))


def test_static_configuration_has_no_dynamic_scenario():
    sim = HospitalSettings.load(STATIC).simulation(5)
    assert sim.dynamics is None


def test_scenario_is_deterministic_and_respects_single_fault_and_icu_exemption():
    settings = dynamic_settings()
    first, second = settings.simulation(11).dynamics, settings.simulation(11).dynamics
    other = settings.simulation(12).dynamics
    seen_failure = seen_escalation = False
    for t in range(0, 600):
        first.advance_to(t); second.advance_to(t + .4); other.advance_to(t)
        assert np.array_equal(first.shadow_db, second.shadow_db)
        assert first.failed == second.failed and first.escalated == second.escalated
        wards = [ward for ward, _ in first.failed]
        assert len(wards) == len(set(wards)), 'at most one failed AP per ward'
        assert all(pid <= 100 for pid in first.escalated), 'ICU beds are never escalated'
        seen_failure |= bool(first.failed); seen_escalation |= bool(first.escalated)
    assert seen_failure and seen_escalation
    assert not np.array_equal(first.shadow_db, other.shadow_db)
    # Stationary Gauss-Markov spread is the configured sigma.
    assert 2.5 < float(np.std(first.shadow_db)) < 3.5


def test_python_simulator_applies_faults_escalations_and_shadowing():
    settings = dynamic_settings(dynamic_ap_failure_rate_per_s=1 / 20)
    sim = settings.simulation(3)
    reference = settings.simulation(3).dynamics
    while sim.time_s < 40:
        sim.step()
        reference.advance_to(sim.time_s - sim.config.interval_s)
        assert reference.failed_aps() <= sim.failed_aps
        for pid in reference.eligible:
            expected = reference.priority(pid)
            assert sim.patients[pid].priority == expected
    assert reference.failure_events, 'the test window must contain at least one AP fault'
    ward = sim.topology.wards[0]
    shadow = sim.dynamics.ward_shadow_linear(ward.id, [bed.id for bed in ward.beds], sim.radios[ward.id].ap_ids)
    assert shadow.shape == (len(ward.beds), len(ward.access_points))


def test_adapter_translates_shadowing_and_ap_availability_to_group_indices():
    group_sensors = [(2, 0, None), (2, 1, None), (5, 0, None)]
    group_aps = [(2, 1, None), (2, 2, None), (5, 1, None), (5, 2, None)]
    bed_ids = {(2, 0): 11, (2, 1): 12, (5, 0): 41}
    action = _station_action({'patient_link_shadowing_db': {'11:1': 1.25, '11:2': -3.5, '41:2': 2.0, '99:1': 9.},
                              'hospital_ap_enabled': {'2:1': 1, '2:2': 0, '5:2': 1, '7:1': 0}},
                             group_sensors, group_aps, bed_ids)
    assert action['link_shadowing_gain_db'] == {'0': 1.25, '1': -3.5, '2003': 2.0}
    assert action['ap_enabled'] == {'0': 1., '1': 0., '3': 1.}
    assert 'patient_link_shadowing_db' not in action and 'hospital_ap_enabled' not in action


def test_watchdog_recovers_station_unknown_to_its_ap():
    row = {'ap_id': 1, 'ap_has_station': 0}
    delta = {'generated': 3, 'received': 0, 'sinr_samples': 4}
    assert silent_watchdog_due(row, delta, True, 3, 10., -math.inf, 5.)
    assert not silent_watchdog_due({**row, 'ap_has_station': 1}, delta, True, 3, 10., -math.inf, 5.)
    assert not silent_watchdog_due(row, {**delta, 'received': 1}, True, 3, 10., -math.inf, 5.)


@pytest.mark.skipif(not BINARY.is_file(), reason='build ns-3 first')
def test_ns3_received_power_includes_the_shared_shadowing(tmp_path):
    """Exact interface parity: ns-3 RSSI = nominal power - RIS path loss + scenario shadowing."""
    settings = dynamic_settings(dynamic_shadowing_std_db=6., dynamic_shadowing_tau_s=1e9,
                                dynamic_ap_failure_rate_per_s=0., dynamic_escalation_rate_per_s=0.)
    config = tmp_path / 'dynamic.json'
    config.write_text(json.dumps(settings.export()))
    out = tmp_path / 'run.json'
    persistent_hospital.main(['--config', str(config), '--output', str(out), '--binary', str(BINARY),
                              '--seed', '7', '--duration', '4', '--interval', '.05',
                              '--sampling-profile', 'priority-adaptive', '--control-interval', '.5',
                              '--channels', '3', '--propagation', 'reflected', '--controller', 'heuristic',
                              '--ris-policy', 'fixed-code', '--ris-code', '7', '--tpc', 'off',
                              '--charger', 'off', '--initial-battery-j', '50', '--server-arp-prefill'])
    result = json.loads(out.read_text())
    assert result['dynamic_scenario']['shadowing_std_db'] == 6.
    sim = settings.simulation(7)
    scenario = sim.dynamics.advance_to(0.)
    nominal = persistent_hospital.nominal_dbm(settings)
    ward_of = {bed.id: ward for ward in sim.topology.wards for bed in ward.beds}
    residuals = []
    previous_ap = {}
    for line in out.with_suffix('.patients.jsonl').read_text().splitlines():
        row = json.loads(line)
        # Skip the interval before the first controller action and any interval in
        # which the station changed AP (its frames then went to two different APs).
        moved = previous_ap.get(row['patient_id'], row['ap_id']) != row['ap_id']
        previous_ap[row['patient_id']] = row['ap_id']
        if row['time_s'] < 1. or moved or not row['sinr_samples_delta'] or row['ap_id'] is None:
            continue
        ward = ward_of[row['patient_id']]
        local = [bed.id for bed in ward.beds].index(row['patient_id'])
        radio = sim.radios[ward.id]
        gain = float(np.abs(radio.communication(7, 'reflected'))[local, radio.ap_ids.index(row['ap_id'])] ** 2)
        predicted = nominal + 10 * math.log10(gain) + scenario.shadow_gain_db(row['patient_id'], row['ap_id'])
        measured = row['rx_signal_dbm_sum_delta'] / row['sinr_samples_delta']
        residuals.append(measured - predicted)
    assert len(residuals) > 100
    assert max(abs(x) for x in residuals) < .01


def controller_for(settings, seed=96064):
    from types import SimpleNamespace
    args = SimpleNamespace(interval=.05, propagation='reflected', ris_policy='controller', ris_code=None,
                           charger='off', initial_battery_j=50., control_interval=.5, rssi_floor_dbm=-82.,
                           rssi_margin_db=3., tpc=True, tpc_rule='receiver-aware', sampling_profile='priority-adaptive',
                           watchdog_ticks=3, controller='heuristic')
    return persistent_hospital.HospitalController(args, settings, settings.simulation(seed))


def test_failover_targets_are_reachable_and_ris_reaims_at_remaining_aps():
    settings = dynamic_settings(dynamic_shadowing_std_db=0.)
    controller = controller_for(settings)
    icu = next(w for w in controller.sim.topology.wards if w.id == 11)
    gains = controller.csi_gains(icu, 7)
    feasible = controller.uplink_feasible(gains)
    expected = controller.nominal + 10 * np.log10(gains) >= -79.
    assert np.array_equal(feasible, expected)
    controller.ap_available[(11, 1)] = False
    code = controller.failure_aware_code(icu)
    worst = lambda c: float(np.min(np.max(controller.csi_gains(icu, c)[:, 1:], axis=1)))
    assert all(worst(code) >= worst(c) for c in range(len(controller.sim.radios[11].codebook)))


def test_tpc_restores_nominal_power_while_unassociated_or_handing_over():
    """Regression for the held-out set-1 defect: a station that lost its AP kept 4 dBm."""
    import inspect
    source = inspect.getsource(persistent_hospital.HospitalController.tick)
    assert "rows[pid].get('ap_id') is None or pid in self.association_targets" in source
    assert 'self.power[pid] = self.nominal' in source


def test_python_handover_interruption_blocks_data_only_when_configured():
    """The training model charges a measured link interruption per AP change (0 keeps history)."""
    from wardrl.hospital.sim import SimulationConfig
    assert SimulationConfig().handover_interruption_s == 0.
    with pytest.raises(ValueError):
        SimulationConfig(handover_interruption_s=-.1)
    results = {}
    for interruption in (0., .25):
        sim = dynamic_settings(dynamic_ap_failure_rate_per_s=0., dynamic_escalation_rate_per_s=0.,
                               handover_interruption_s=interruption).simulation(seed=7)
        blocked_with_queue = 0
        for _ in range(200):
            sim.step()
            blocked_with_queue += sum(1 for p in sim.patients.values()
                                      if p.handovers and p.link_blocked_until_s > p.last_handover_s)
        results[interruption] = (blocked_with_queue,
                                 sum(p.handovers for p in sim.patients.values()))
        if interruption:
            assert all(abs(p.link_blocked_until_s - p.last_handover_s - interruption) < 1e-9
                       for p in sim.patients.values() if p.handovers)
    assert results[0.][0] == 0 and results[0.][1] > 0 and results[.25][0] > 0


def test_mahdrl_parity_association_matches_training_mode_semantics():
    """--mahdrl-association parity: 'sticky' keeps the current AP where 'balanced' would move."""
    import inspect
    main_source = inspect.getsource(persistent_hospital.main)
    assert "'--mahdrl-association', choices=('legacy', 'parity'), default='legacy'" in main_source
    source = inspect.getsource(persistent_hospital.HospitalController.mahdrl)
    assert "getattr(self.args, 'mahdrl_association', 'legacy') == 'parity'" in source
    assert "effective_mode == 'sticky'" in source and 'np.where(prev, 2.5, 1.)' in source
    assert 'np.where(prev, 1.15, 1.)' in source and '0.2302585093' in source
    from wardrl.hospital import sim as python_sim
    py = inspect.getsource(python_sim)
    # The training simulator uses exactly these factors.
    assert '(2.5 if ap == previous else 1.)' in py and '(1.15 if ap == previous else 1.)' in py
    assert 'hysteresis_db * 0.2302585093' in py


@pytest.mark.skipif(not BINARY.is_file(), reason='ns-3 executable not built')
@pytest.mark.parametrize('seed', [4401, 4403])
def test_watchdog_and_handover_for_one_station_in_one_message(tmp_path, seed):
    """Regression for the SIGABRT (NS_ASSERT m_ptr in WifiAssocManager::CanSetupMultiLink) seen when
    the watchdog re-association and an explicit handover hit the same station in one control message
    (six-hour run, seed 98102, t = 798 s). The station must complete the handover and keep sending."""
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings = HospitalSettings.load(ROOT / 'config/dynamic-test/one-ward-two-beds.json')
    mapping = settings.export(); mapping['wards'][0]['manual_aps'] = 2
    settings = HospitalSettings.from_mapping(mapping)
    topology = settings.simulation(seed).topology
    aps = list(topology.wards[0].access_points)
    pid = topology.wards[0].beds[0].id
    state = {'target': None, 'sent': 0}

    def control(snapshot, channel):
        row = next(r for r in snapshot['per_patient'] if r['patient_id'] == pid)
        actual = row.get('ap_id')
        if actual is None or state['sent'] >= 3:
            return {}
        # Alternate targets; every message carries both actions for the same station.
        state['target'] = next(ap for ap in aps if ap != actual)
        state['sent'] += 1
        code = 1 if state['target'] == aps[0] else 2
        return {'patient_reassociate': {str(pid): 1},
                'patient_ap_association': {str(pid): state['target']}, 'ris_codes': {'1': code}}
    result = run_channel_plan('watchdog-handover-test', 1, 'reflected', -1, 'pi4', seed, 8., .25, False,
                              BINARY, settings, packet_event_dir=tmp_path / 'events',
                              control_callback=control, control_interval=.5)
    station = result['per_channel'][0]['per_station_radio'][0]
    assert state['sent'] == 3
    assert station['forced_reassociations'] == 3 and station['handover_requests'] == 3
    assert station['ap_index'] == aps.index(state['target'])
    assert result['pdr'] >= .9 and station['received'] > 0
