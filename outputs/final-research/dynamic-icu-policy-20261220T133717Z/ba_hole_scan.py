"""Scan ICU peak windows for the Block-Ack reordering-hole signature (observation only).

Signature: a data MPDU with MAC sequence s is discarded (mac_final_failed) while associated, no
BlockAckReq is transmitted, later MPDUs s+1.. are sent without any server delivery, and the
delivering server receive happens within 0.1 s after MPDU s+64 (mod 4096, window 64) is first sent.
Usage: .venv/bin/python ba_hole_scan.py <peak-windows.jsonl> <out.json>
"""
import json, re, sys
from pathlib import Path
src, dst = Path(sys.argv[1]), Path(sys.argv[2])
assert not dst.exists()
res = []
for line in src.open():
    w = json.loads(line)
    ev = w['events']; R = w['segments'][-1][1]; G1 = w['segments'][0][1]
    tx = [(e['time_s'], int(re.search(r'seq=(\d+)', e['detail']).group(1))) for e in ev if e['event'] == 'tx_data' and G1 <= e['time_s'] <= R]
    hit = None
    for i, e in enumerate(ev):
        if e['event'] != 'mac_final_failed' or not (G1 <= e['time_s'] <= R): continue
        before = [s for t, s in tx if t <= e['time_s']]
        if not before: continue
        s = before[-1]; tgt = (s + 64) % 4096
        reach = [t for t, q in tx if q == tgt and t > e['time_s']]
        if reach and 0 <= R - reach[0] <= 0.1:
            hit = dict(discarded_seq=s, discard_s=e['time_s'], window_edge_tx_s=reach[0], server_receive_s=R,
                       stall_s=R - e['time_s']); break
    res.append(dict(seed=w['seed'], patient_id=w['patient_id'], peak_s=w['peak_s'], ba_hole=hit))
dst.write_text(json.dumps(res, indent=1))
hits = [r for r in res if r['ba_hole']]
print(f"{src.name}: {len(hits)}/{len(res)} peaks end with BA-hole release; stall total {sum(r['ba_hole']['stall_s'] for r in hits):.3f} s of {sum(r['peak_s'] for r in res):.3f} s peak time;",
      'worst-per-seed:', {s: max((r for r in res if r['seed'] == s), key=lambda r: r['peak_s'])['ba_hole'] is not None for s in sorted({r['seed'] for r in res})})
