"""Issue 04: initial shared RIS application and wrap-safe deduplication."""
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / 'NS-3 Simulation/build/hospital-ns3'
CPP = ROOT / 'NS-3 Simulation/src/cpp'


def test_initial_ris_code_controls_primary_and_backup(tmp_path):
    geometry = tmp_path / 'geometry.txt'
    geometry.write_text('''2 2
0 0 1 0 1 0.25 1 0 0.05 6
1 0 1 0 1 0.25 1 0 0.05 0
0 1 2 0 1 0.25 1
4 1 2 1 1 0.25 1
0 2 -1 200
0 2 1 40
0 3 -1 200
0 3 1 45
1 2 -1 42
1 2 1 42
1 3 -1 55
1 3 1 55
I 1 1
''')
    binary = os.environ.get('HOSPITAL_TASK10_BINARY', str(BINARY))
    result = subprocess.run([binary, f'--input={geometry}', '--duration=2',
                             '--seed=97301', '--failoverIcu=1'],
                            capture_output=True, text=True, check=True, timeout=30)
    patient = json.loads(result.stdout)['per_station_radio'][0]
    assert patient['received'] == patient['generated'] == 8
    assert patient['redundant_ap_index'] == 1
    assert patient['primary_phy_tx_power_dbm'] == patient['backup_phy_tx_power_dbm'] == 17
    assert (patient['primary_tx_power_ratio_sum'] + patient['backup_tx_power_ratio_sum'] ==
            patient['tx_power_ratio_sum'])


def test_sequence_window_rejects_old_and_wraparound_duplicates(tmp_path):
    source = tmp_path / 'window.cc'
    source.write_text('''#include "sequence_window.hpp"
#include <cstdint>
int main() {
  SequenceWindow w(2048);
  for (uint32_t i=0; i<4096; ++i) if (!w.insert(i)) return 1;
  if (w.insert(0) || w.recentSize()>2048 || !w.insert(4096)) return 2;
  SequenceWindow wrap(2048);
  for (uint64_t i=UINT32_MAX-2ULL; i<=UINT32_MAX+3ULL; ++i)
    if (!wrap.insert(static_cast<uint32_t>(i))) return 3;
  if (wrap.insert(UINT32_MAX) || wrap.insert(0)) return 4;
  if (!wrap.insert(7) || wrap.insert(UINT32_MAX-3000U)) return 5;
  SequenceWindow reorder(8);
  if (!reorder.insert(10) || !reorder.insert(12) || !reorder.insert(11)) return 6;
  if (reorder.insert(11) || !reorder.insert(18) || reorder.insert(10)) return 7;
  if (!reorder.insert(17) || reorder.insert(17) || reorder.recentSize()>8) return 8;
  return 0;
}
''')
    binary = tmp_path / 'window'
    subprocess.run(['g++', '-std=c++20', '-I', str(CPP), str(source), '-o', str(binary)],
                   check=True, capture_output=True, text=True)
    subprocess.run([str(binary)], check=True, capture_output=True, text=True)


def test_primary_tpc_dip_does_not_teardown_feasible_backup_radio(tmp_path):
    """Backup retention must evaluate at max allowed power, not low primary TPC power."""
    import socket
    import threading
    import time

    geometry = tmp_path / 'geometry.txt'
    # Station 0 -> AP0 (primary): 40 dB (very strong; TPC may drop to 4 dBm)
    # Station 0 -> AP1 (backup):  92 dB (-75 dBm at 17 dBm >= -79 dBm, -88 dBm at 4 dBm < -79 dBm)
    geometry.write_text('''1 2
0 0 1 0 1 0.25 1 0 0.05 6
0 1 2 0 1 0.25 1
4 1 2 1 1 0.25 1
0 1 -1 200
0 1 1 40
0 2 -1 200
0 2 1 92
I 1 1
''')
    parent_sock, child_sock = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)

    def controller():
        buf = b''
        tick = 0
        try:
            while True:
                data = parent_sock.recv(65536)
                if not data:
                    break
                buf += data
                while b'\n' in buf:
                    _, buf = buf.split(b'\n', 1)
                    tick += 1
                    # Drop primary-link TPC to 4.0 dBm for several ticks.
                    pwr = 4.0 if 1 <= tick <= 8 else 17.0
                    cmd = {'ris_codes': {'1': 1}, 'station_tx_power_dbm': {'0': pwr}}
                    parent_sock.sendall((json.dumps(cmd) + '\n').encode())
        except OSError:
            pass
        finally:
            parent_sock.close()

    t = threading.Thread(target=controller, daemon=True)
    t.start()
    binary = os.environ.get('HOSPITAL_TASK10_BINARY', str(BINARY))
    try:
        result = subprocess.run([
            binary,
            f'--input={geometry}',
            f'--controlFd={child_sock.fileno()}',
            '--controlInterval=0.25',
            '--duration=4',
            '--seed=97301',
            '--failoverIcu=1',
            '--powerDbm=17',
        ], pass_fds=(child_sock.fileno(),), capture_output=True, text=True, check=True, timeout=30)
    finally:
        child_sock.close()
    t.join(timeout=2)
    patient = json.loads(result.stdout)['per_station_radio'][0]
    assert patient['received'] == patient['generated']
    assert patient['redundant_ap_index'] == 1
    assert patient['backup_associated_at_end'] is True
    assert patient['backup_reselections'] == 0
    assert patient['primary_phy_tx_power_dbm'] == patient['backup_phy_tx_power_dbm']

