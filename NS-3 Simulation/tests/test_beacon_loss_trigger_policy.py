"""Opt-in earlier link-failure trigger (--beacon-loss-trigger) for dynamic ICU roaming.

Default must keep the historical ns-3 configuration (no attribute override, MaxMissedBeacons 10).
The opt-in maps to ns3::StaWifiMac::MaxMissedBeacons, reaches the ns-3 children and is recorded.
Evidence: outputs/final-research/dynamic-icu-policy-20261220T133717Z/.
"""
import json
from pathlib import Path
import pytest
from hospital_ns3 import persistent_hospital, ns3_adapter

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate'
BINARY = ROOT / 'NS-3 Simulation/build/hospital-ns3'


def scenario(out, *extra):
    return ['--config', str(BASE / 'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
            '--binary', str(BINARY), '--output', str(out), '--seed', '97411', '--duration', '3',
            '--interval', '.05', '--control-interval', '.5', '--channels', '3', '--propagation', 'reflected',
            '--sampling-profile', 'priority-adaptive', '--charger', 'off', '--initial-battery-j', '50',
            '--server-arp-prefill', '--controller', 'mahdrl', '--checkpoint', str(BASE / 'best.pt'),
            '--tpc', 'on', '--watchdog-ticks', '3', '--mahdrl-rate-allocation', 'on',
            '--mahdrl-ap-activation', 'on', '--mahdrl-association', 'parity',
            '--ris-policy', 'geometry-live-minimax', *extra]


@pytest.fixture
def child_args(monkeypatch):
    """Record the attribute arguments the ns-3 children are launched with."""
    monkeypatch.setenv('HOSPITAL_NS3_ATTRIBUTES', '')
    seen = []
    original = ns3_adapter.ns3_attribute_args
    def spy():
        values = original(); seen.append(values); return values
    monkeypatch.setattr(ns3_adapter, 'ns3_attribute_args', spy)
    return seen


def test_default_keeps_historical_beacon_loss(tmp_path, child_args):
    if not BINARY.is_file(): pytest.skip('build ns-3 first')
    persistent_hospital.main(scenario(tmp_path / 'default.json'))
    result = json.loads((tmp_path / 'default.json').read_text())
    assert result['beacon_loss_trigger'] == 0
    assert result['ns3_attributes'] == []
    assert child_args and all(values == [] for values in child_args)


def test_opt_in_trigger_reaches_ns3_and_is_recorded(tmp_path, child_args):
    if not BINARY.is_file(): pytest.skip('build ns-3 first')
    persistent_hospital.main(scenario(tmp_path / 'trigger.json', '--beacon-loss-trigger', '5'))
    result = json.loads((tmp_path / 'trigger.json').read_text())
    assert result['beacon_loss_trigger'] == 5
    assert result['ns3_attributes'] == ['ns3::StaWifiMac::MaxMissedBeacons=5']
    assert child_args and all(values == ['--ns3::StaWifiMac::MaxMissedBeacons=5'] for values in child_args)


def test_conflicting_explicit_attribute_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv('HOSPITAL_NS3_ATTRIBUTES', '')
    with pytest.raises(SystemExit):
        persistent_hospital.main(scenario(tmp_path / 'conflict.json', '--beacon-loss-trigger', '5',
                                          '--ns3-attribute', 'ns3::StaWifiMac::MaxMissedBeacons=7'))
