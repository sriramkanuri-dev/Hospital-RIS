from hospital_ns3.ba_diagnostics import classify_window


def window(dest='ap1', epoch=False, skip=False):
    events=[dict(time_s=0.,event='tx_data',detail='QOSDATA to=ap1 seq=4090 retry=1'),
            dict(time_s=.01,event='mac_final_failed',detail='ap1')]
    events += [dict(time_s=.02+i*.001,event='tx_data',
                   detail=f'QOSDATA to={dest} seq={(4090+i)%4096} retry=0')
               for i in range(1,65) if not (skip and i==2)]
    if epoch:events.append(dict(time_s=.015,event='deassoc',detail=''))
    return dict(seed=1,patient_id=1,peak_s=.1,events=events,segments=[[0.,0.,0],[0.,.1,0]])


def test_cross_ap_arithmetic_match_is_not_a_ba_hole():
    r=classify_window(window(dest='ap2'))
    assert not r['candidates']
    assert 'different_recipient' in r['rejected'][0]['reasons']


def test_reassociation_resets_the_evidence_epoch():
    r=classify_window(window(epoch=True))
    assert not r['candidates']
    assert 'association_epoch_changed' in r['rejected'][0]['reasons']


def test_signature_needs_contiguous_same_recipient_sequences():
    assert not classify_window(window(skip=True))['candidates']
    r=classify_window(window())
    assert len(r['candidates'])==1
    assert r['candidates'][0]['status']=='unverified_requires_receiver_agreement_trace'
