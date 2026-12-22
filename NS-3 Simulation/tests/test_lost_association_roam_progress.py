"""A STA that lost its local association during a pending roam must not stay parked.

When the old AP stops hearing a STA after a handover request, the STA's Disassociation
frame cannot be acknowledged and ns-3's beacon watchdog drops the local association.
From then on the STA cannot transmit another Disassociation (QueueDisassociation needs
an association), so AP-side release proof can never be produced by that STA. Waiting
for it held the STA unassociated, outside its target scan, until an unrelated controller
retry 2 s later (seed 97301-97303 ICU peaks; outputs/final-research/dynamic-icu-peak-*).

Invariant checked at every exported controller state (completion polling runs first):
no ICU STA is both roam-pending and locally unassociated.
"""
import json
import os
from pathlib import Path
import pytest
from hospital_ns3 import persistent_hospital

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate'


def test_locally_disassociated_station_is_not_held_in_pending_roam(tmp_path, monkeypatch):
    binary = Path(os.environ.get('HOSPITAL_LOST_ASSOC_BINARY', str(ROOT / 'NS-3 Simulation/build/hospital-ns3')))
    if not binary.is_file(): pytest.skip('build ns-3 first')
    out = Path(os.environ.get('HOSPITAL_LOST_ASSOC_ARTIFACT_DIR', str(tmp_path)))
    out.mkdir(parents=True, exist_ok=True)
    captured = []
    original = persistent_hospital.HospitalController.tick

    def capture(self, states):
        for state in states.values():
            rows = {int(r['station']): r for r in state['per_patient'] if r['ward'] == 11}
            if rows: captured.append((state['time_s'], json.loads(json.dumps(rows))))
        return original(self, states)
    monkeypatch.setattr(persistent_hospital.HospitalController, 'tick', capture)
    persistent_hospital.main([
        '--config', str(BASE / 'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--binary', str(binary), '--output', str(out / 'lost-association.json'), '--seed', '97301', '--duration', '20',
        '--interval', '.05', '--control-interval', '.5', '--channels', '3', '--propagation', 'reflected',
        '--sampling-profile', 'priority-adaptive', '--charger', 'off', '--initial-battery-j', '50',
        '--server-arp-prefill', '--controller', 'mahdrl', '--checkpoint', str(BASE / 'best.pt'),
        '--tpc', 'on', '--watchdog-ticks', '3', '--mahdrl-rate-allocation', 'on',
        '--mahdrl-ap-activation', 'on', '--mahdrl-association', 'parity', '--ris-policy', 'geometry-live-minimax'])
    (out / 'raw-lost-association.json').write_text(json.dumps(captured, indent=2))
    held = [(now, row['patient_id']) for now, rows in captured for row in rows.values()
            if row['roam_pending'] and row['ap_index'] is None]
    requests = max(row['handover_requests'] for _, rows in captured for row in rows.values())
    assert requests > 0  # the window exercises roaming, so the check is not vacuous
    assert not held, f'roam-pending STAs without a local association: {held}'
