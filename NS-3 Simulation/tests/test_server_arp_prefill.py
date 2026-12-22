"""--server-arp-prefill must remove start-up ARP loss for the whole run.

ns-3 clears ARP cache entries when a station's link comes up after association, so
an entry provisioned once before the simulation started had no effect (identical
results with and without the option). The entry is now restored before each
sample is sent. Seed 97002 loses packets to start-up ARP resolution without it.
"""
import json
from pathlib import Path

import pytest

from hospital_ns3 import persistent_hospital

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / 'build/hospital-ns3'


def run(tmp_path, name, extra):
    out = tmp_path / f'{name}.json'
    persistent_hospital.main(['--config', str(ROOT / 'config/hospital_v2_selected.json'), '--output', str(out),
                              '--binary', str(BINARY), '--seed', '97002', '--duration', '3', '--interval', '.05',
                              '--sampling-profile', 'priority-adaptive', '--control-interval', '.5', '--channels', '3',
                              '--propagation', 'reflected', '--controller', 'heuristic', '--tpc', 'on',
                              '--charger', 'off', '--initial-battery-j', '32', '--watchdog-ticks', '3', *extra])
    return json.loads(out.read_text())


@pytest.mark.skipif(not BINARY.is_file(), reason='build ns-3 first')
def test_server_arp_prefill_removes_startup_arp_loss(tmp_path):
    dynamic = run(tmp_path, 'dynamic', [])
    managed = run(tmp_path, 'managed', ['--server-arp-prefill'])
    assert managed['server_arp_prefilled'] is True and dynamic['server_arp_prefilled'] is False
    assert sum(p['arp_dropped'] for p in dynamic['per_patient']) > 0      # scenario exercises ARP loss
    assert sum(p['arp_dropped'] for p in managed['per_patient']) == 0
    assert managed['received'] >= dynamic['received']                      # nothing suppressed or lost to ARP
