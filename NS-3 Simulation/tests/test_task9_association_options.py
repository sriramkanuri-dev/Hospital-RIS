"""Task 9 opt-in controller options: association-aware live-minimax RIS and residence guard."""
import json
import os
from pathlib import Path
import numpy as np
import pytest
from hospital_ns3 import persistent_hospital
from hospital_ns3.persistent_hospital import live_minimax_ris_code


def test_measured_stall_excludes_applied_shared_ris_code():
    import numpy as np

    gains = np.array([[[8., 3.], [9., 2.]], [[5., 6.], [4., 7.]]])
    assert live_minimax_ris_code(gains, [True, True], 0, current_code=0,
                                 min_margin_db=20.) == 0
    assert live_minimax_ris_code(gains, [True, True], 0, current_code=0,
                                 min_margin_db=20., excluded_codes=(0,)) == 1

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


def test_live_minimax_ris_stability_prevents_unnecessary_handovers():
    """Issue 06: keep current RIS code when it preserves feasible current APs,
    but switch immediately when current code leaves a patient infeasible."""
    # Two codes, two patients, two APs.
    # Code 0: p0@AP0 = 2.0 (feasible), p1@AP1 = 2.0 (feasible)
    # Code 1: p0@AP0 = 0.5 (infeasible), p0@AP1 = 2.2 (feasible), p1@AP0 = 2.2 (feasible), p1@AP1 = 0.5 (infeasible)
    # Unaware minimax picks code 1 (min best AP 2.2 > 2.0), forcing BOTH patients to swap APs!
    gains = np.array([
        [[2.0, 0.5], [0.5, 2.0]],
        [[0.5, 2.2], [2.2, 0.5]],
    ])
    cur_mask = np.array([[True, False], [False, True]])
    assert live_minimax_ris_code(gains, [True, True], 0) == 1
    assert live_minimax_ris_code(
        gains, [True, True], 0,
        current_code=0, current_ap_mask=cur_mask, min_gain=1.0, min_margin_db=1.5,
    ) == 0
    # If code 0 drops p0 infeasible on ALL APs, switch immediately to code 1.
    broken = gains.copy()
    broken[0, 0, :] = 0.2
    assert live_minimax_ris_code(
        broken, [True, True], 0,
        current_code=0, current_ap_mask=cur_mask, min_gain=1.0, min_margin_db=1.5,
    ) == 1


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
