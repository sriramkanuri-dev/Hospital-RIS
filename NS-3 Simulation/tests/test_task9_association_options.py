"""Task 9 opt-in controller options: association-aware live-minimax RIS and residence guard."""
import json
import os
from pathlib import Path
import numpy as np
import pytest
from hospital_ns3 import persistent_hospital
from hospital_ns3.persistent_hospital import live_minimax_ris_code

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate'


def test_live_minimax_scores_residence_held_patient_on_its_current_ap():
    # codes x patients x APs. Code 1 is best only if patient 0 can move to AP 1;
    # patient 0 is held on AP 0 by the residence rule, where code 1 leaves it dark.
    gains = np.array([[[1.0, 0.1], [0.5, 0.5]],
                      [[1e-6, 2.0], [0.9, 0.9]]])
    assert live_minimax_ris_code(gains, [True, True], 0) == 1          # historical (unaware)
    allowed = np.array([[True, False], [True, True]])
    assert live_minimax_ris_code(gains, [True, True], 0, allowed) == 0  # association-aware
    assert live_minimax_ris_code(gains, [True, True], 0, None) == 1     # explicit default unchanged


def test_residence_guard_releases_holds_on_predicted_infeasible_ap(tmp_path):
    binary = ROOT / 'NS-3 Simulation/build/hospital-ns3'
    if not binary.is_file():
        pytest.skip('build ns-3 first')
    common = ['--config', str(BASE/'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
              '--binary', str(binary), '--seed', '97302', '--duration', '60', '--interval', '.05',
              '--control-interval', '.5', '--channels', '3', '--propagation', 'reflected',
              '--sampling-profile', 'priority-adaptive', '--charger', 'off', '--initial-battery-j', '50',
              '--server-arp-prefill', '--controller', 'mahdrl', '--checkpoint', str(BASE/'best.pt'),
              '--tpc', 'on', '--watchdog-ticks', '3', '--mahdrl-rate-allocation', 'on',
              '--mahdrl-ap-activation', 'on', '--mahdrl-association', 'parity',
              '--ris-policy', 'geometry-live-minimax']
    off, on = tmp_path/'off.json', tmp_path/'on.json'
    persistent_hospital.main(common + ['--output', str(off)])
    persistent_hospital.main(common + ['--output', str(on), '--residence-guard', 'on'])
    off, on = json.loads(off.read_text()), json.loads(on.read_text())
    # Default: diagnosed (the residence rule held patients on APs the controller's own CSI
    # predicts infeasible) but never overridden.
    assert off['residence_guard'] == 'off'
    assert off['association_diagnostics']['residence_holds_on_infeasible_ap'] > 0
    assert off['association_diagnostics']['residence_guard_overrides'] == 0
    # Opt-in: every such hold is released.
    d = on['association_diagnostics']
    assert d['residence_guard_overrides'] == d['residence_holds_on_infeasible_ap'] > 0
