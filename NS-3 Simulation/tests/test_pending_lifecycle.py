"""Issue 02: bounded adaptive backpressure; no hidden losses or AoI resets."""
import csv
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
BINARY = Path(os.environ.get('HOSPITAL_ISSUE02_BINARY', ROOT/'NS-3 Simulation/build/hospital-ns3'))


def run_case(tmp_path, *, lifetime=.3, drop=10000):
    geometry=tmp_path/'geometry.txt'; events=tmp_path/'events.csv'
    geometry.write_text(f'1 1\n0 0 1 0 1 .2 1 .15 .05 6 {lifetime}\n1 0 2 0 1 .2 1\n0 1 40\n')
    result=subprocess.run([str(BINARY.resolve()), f'--input={geometry}', '--duration=2',
        '--seed=97301', '--interval=.2', '--staggerFraction=0', '--samplingQuantum=.05',
        '--adaptiveBackpressure=1', f'--testDropFirst={drop}', f'--eventFile={events}'],
        capture_output=True,text=True,check=True,timeout=30)
    rows=list(csv.DictReader(events.open()))
    assert all(None not in row and row['tx_power_dbm'] for row in rows)
    return json.loads(result.stdout)['per_station_radio'][0], rows


def test_permanent_loss_cannot_block_new_generation(tmp_path):
    row, events=run_case(tmp_path)
    generated=[r for r in events if r['event']=='generated']
    assert len(generated)>=6  # old implementation generates exactly one
    assert row['received']==0
    assert row['application_expired']>=5
    assert row['generated']==row['application_expired']+row['application_pending_packets']
    assert row['application_pending_packets']<=1
    assert row['application_retry_attempts']>0
    assert row['peak_age_s']>=2.  # expiry never resets server age
    assert {r['sequence'] for r in events if r['event']=='application_expired'}


def test_transient_loss_resumes_with_fresh_samples(tmp_path):
    row, events=run_case(tmp_path,drop=10)
    assert row['generated']>=6
    assert row['received']>1
    assert row.get('application_expired',0)>0
    assert row['generated']==(row['received']+row['application_pending_packets']+
                              row['application_expired']-row['expired_late_received'])
    assert max(float(r['generation_s']) for r in events if r['event']=='received')>2.


def test_zero_lifetime_preserves_historical_backpressure(tmp_path):
    row, events=run_case(tmp_path,lifetime=0.)
    assert row['generated']==1 and row['received']==0
    assert row['application_pending_packets']==1
    assert len([r for r in events if r['event']=='generated'])==1


def test_no_loss_sampling_workload_is_unchanged(tmp_path):
    bounded=tmp_path/'bounded';legacy=tmp_path/'legacy';bounded.mkdir();legacy.mkdir()
    a,ea=run_case(bounded,drop=0);b,eb=run_case(legacy,lifetime=0.,drop=0)
    assert [r['generation_s'] for r in ea if r['event']=='generated']==[r['generation_s'] for r in eb if r['event']=='generated']
    assert a['generated']==a['received']==b['generated']==b['received']
    assert a.get('application_expired',0)==0
    assert a['peak_age_s']==b['peak_age_s']


def test_expired_in_flight_arrivals_are_counted_without_hiding_delivery(tmp_path):
    row, events=run_case(tmp_path,lifetime=.00001,drop=0)
    assert row.get('application_expired',0)>0
    assert row['expired_late_received']==row['received']
    assert row['generated']==(row['received']+row['application_pending_packets']+
                              row['application_expired']-row['expired_late_received'])
    assert row['received']>1
