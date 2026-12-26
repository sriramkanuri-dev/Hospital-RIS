"""Conservative Block Ack lead classification; a signature is not receiver proof."""
import re


def classify_window(window):
    events = window['events']
    end = window['segments'][-1][1]
    start = window['segments'][0][1]
    tx = []
    for e in events:
        if e['event'] != 'tx_data' or not start <= e['time_s'] <= end:
            continue
        match = re.search(r'to=(\S+) seq=(\d+)', e['detail'])
        if match:
            tx.append((e['time_s'], match[1], int(match[2])))
    candidates, rejected = [], []
    for e in events:
        if e['event'] != 'mac_final_failed' or not start <= e['time_s'] <= end:
            continue
        previous = [x for x in tx if x[0] <= e['time_s']]
        if not previous:
            continue
        _, recipient, seq = previous[-1]
        reaches = [x for x in tx if x[2] == (seq + 64) % 4096 and x[0] > e['time_s']
                   and 0 <= end - x[0] <= .1]
        for time, target, _ in reaches[:1]:
            row = dict(discarded_seq=seq, discard_s=e['time_s'], recipient=recipient,
                       release_recipient=target, window_edge_tx_s=time,
                       server_receive_s=end, stall_s=end-e['time_s'])
            epoch_change = any(x['event'] in {'assoc', 'deassoc'}
                               and e['time_s'] < x['time_s'] <= end for x in events)
            seen = {s for t, dest, s in tx if dest == recipient and e['time_s'] < t <= time}
            missing = [s % 4096 for s in range(seq+1,seq+65) if s % 4096 not in seen]
            reasons = []
            if target != recipient:
                reasons.append('different_recipient')
            if epoch_change:
                reasons.append('association_epoch_changed')
            if missing:
                reasons.append('not_64_successive_mpdus_to_same_recipient')
            if any(x['event'] == 'tx_mgmt_ctrl' and 'BACKREQ' in x['detail']
                   and e['time_s'] < x['time_s'] <= end for x in events):
                reasons.append('bar_transmitted')
            if reasons:
                rejected.append(dict(**row, reasons=reasons, missing_count=len(missing)))
            else:
                candidates.append(dict(**row, status='unverified_requires_receiver_agreement_trace'))
    return dict(seed=window['seed'], patient_id=window['patient_id'],
                peak_s=window['peak_s'], candidates=candidates, rejected=rejected)
