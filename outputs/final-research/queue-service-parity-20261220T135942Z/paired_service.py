"""Deterministic paired Python/ns-3 queued-service comparison.

Both backends get identical periodic arrivals (one sample per patient every
SAMPLE_S), packet size (1024 bits), queue limit (6), per-patient service rate
and seed. Python is the real ``HospitalSimulation.step`` (event-driven packets,
50 ms step); ns-3 is the real ``hospital-ns3`` with the opt-in queued service.
Times are reported relative to the start of generation (ns-3 starts at 1.0 s).

Usage (project root):
  PYTHONPATH='NS-3 Simulation/src:NS-3 Simulation/tests:.' .venv/bin/python paired_service.py \
      --binary <hospital-ns3> --out <new dir> [--seed 48201] [--rates 0,512,2048,25600] [--sample-s .05]
"""
import argparse, csv, json, math

_dumps = json.dumps
json.dumps = lambda o, **k: _dumps(o, default=lambda x: x.item(), **k)  # numpy scalars
from dataclasses import replace
from pathlib import Path

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction
from wardrl.hospital.radio import WardRadio
from hospital_ns3.ns3_adapter import run_channel_plan

BASE = Path('NS-3 Simulation/config/dynamic-test/one-ward-two-beds.json')
NS3_START = 1.0


def settings_for(sample_s):
    s = HospitalSettings.load(BASE)
    net = replace(s.network, adaptive_sampling=False, adaptive_backpressure=False,
                  adaptive_stale_replacement=False, priority_change_probability=0.,
                  sampling_intervals_s=(sample_s,) * 3, queue_limit=6, packet_bits=1024)
    return replace(s, network=net)


class _FailStep:
    """Wraps the packet RNG: same draws consumed, but all draws are 1.0 (=> failure) in step."""
    def __init__(self, rng, step):
        self.rng, self.step, self.k = rng, step, -1
    def random(self, *a, **k):
        x = self.rng.random(*a, **k)
        return x * 0 + 1. if self.k == self.step else x
    def __getattr__(self, name):
        return getattr(self.rng, name)


def python_run(settings, seed, rate, duration, service_start_s, fail_step=None):
    """Real Python simulator. Ward budget = 2*rate so each always-queued patient gets ``rate``
    (budget < 2*min_patient_rate, so the allocator splits it equally, independent of scores)."""
    sim = settings.simulation(seed)
    net = settings.network
    assert 2 * rate <= 2 * net.min_patient_rate_bps, 'equal-split regime only'
    pids = sorted(sim.patients)
    ward = sim.topology.wards[0].id
    # Same RIS code ns-3 uses for code=-1 (coverage code of the reflected scenario).
    code = WardRadio(sim.topology.wards[0], settings.radio).coverage_code('reflected')
    steps = round(duration / net.interval_s)
    rows, events = [], []
    if fail_step is not None:
        sim.packet_rng = _FailStep(sim.packet_rng, fail_step)
    for k in range(steps):
        if fail_step is not None:
            sim.packet_rng.k = k
        now = sim.time_s
        fraction = 0. if now + 1e-9 < service_start_s else 2 * rate / net.ward_rate_bps
        sim.events.clear()  # harness: read this step's packet events only
        sim.step('aoi', {ward: WardAction(code=code, rate_fraction=fraction)})
        for e in list(sim.events):
            if e['kind'] == 'packet':
                events.append(dict(patient=e['bed'], attempt_s=round(e['time_s'], 9),
                                   generation_s=round(e['generation_s'], 9), delivered=e['delivered']))
        for pid in pids:
            p = sim.patients[pid]
            rows.append(dict(step=k, ris_code=code, t_end=round(sim.time_s, 9), patient=pid, credit_bits=p.credit_bits,
                             queue=[round(x, 9) for x in p.queue], offered=p.offered, received=p.received,
                             discarded=p.discarded, attempted=p.attempted,
                             age_s=(round(sim.time_s - p.latest_generation_s, 9) if p.has_delivery else None),
                             deadline_s=float(net.deadlines_s[p.priority])))
    final = {pid: dict(offered=sim.patients[pid].offered, received=sim.patients[pid].received,
                       discarded=sim.patients[pid].discarded, attempted=sim.patients[pid].attempted,
                       queued=len(sim.patients[pid].queue)) for pid in pids}
    return dict(rows=rows, events=events, final=final)


def ns3_run(settings, seed, rate, duration, binary, out, test_drop_first=0):
    patients = settings.simulation(seed).patients
    action = {'patient_service_bps': {str(p): rate for p in patients},
              'patient_service_queue_limits': {str(p): settings.network.queue_limit for p in patients}}
    ticks = []
    result = run_channel_plan('service', 1, 'reflected', -1, 'pi4', seed, duration, settings.network.sampling_intervals_s[0],
                              False, binary, settings, packet_event_dir=out / 'events', stagger_fraction=0.,
                              control_callback=lambda st, _c: ticks.append(st) or action,
                              control_interval=.05, server_arp_prefill=True,
                              test_drop_first=test_drop_first)
    events = [r for p in sorted((out / 'events').glob('*.csv')) for r in csv.DictReader(p.open(newline=''))]
    (out / 'ns3-result.json').write_text(json.dumps(result, indent=1))
    (out / 'ns3-ticks.json').write_text(json.dumps(ticks, indent=1))
    return result, ticks, events


def compare(py, ns3_result, ticks, ns3_events, settings):
    rel = lambda x: round(float(x) - NS3_START, 9)
    pids = sorted(py['final'])
    out = {}
    final = {int(r['patient_id']): r for r in ns3_result['per_channel'][0]['per_patient_radio']}
    for pid in pids:
        gen_ns3 = sorted(rel(r['generation_s']) for r in ns3_events
                         if r['event'] == 'generated' and int(r['patient_id']) == pid)
        rx_ns3 = sorted((rel(r['server_receive_s']), rel(r['generation_s'])) for r in ns3_events
                        if r['event'] == 'received' and int(r['patient_id']) == pid)
        rx_py = sorted((e['attempt_s'], e['generation_s']) for e in py['events']
                       if e['patient'] == pid and e['delivered'])
        gen_py_count = py['final'][pid]['offered']
        f = final[pid]
        # Python: newest-first service; a success supersedes everything older.
        out[pid] = dict(
            generated=dict(python=gen_py_count, ns3=int(f['generated'])),
            ns3_generation_times_first=gen_ns3[:8],
            delivered=dict(python=len(rx_py), ns3=len(rx_ns3)),
            delivered_generation_times=dict(python=[g for _, g in rx_py], ns3=[g for _, g in rx_ns3]),
            delivered_receive_times=dict(python=[t for t, _ in rx_py], ns3=[t for t, _ in rx_ns3]),
            delivered_age_s=dict(python=[round(t - g, 6) for t, g in rx_py], ns3=[round(t - g, 6) for t, g in rx_ns3]),
            submissions=dict(python_attempts=py['final'][pid]['attempted'], ns3_application_submitted=int(f['application_submitted'])),
            dropped=dict(python_discarded=py['final'][pid]['discarded'], ns3_service_queue_dropped=int(f['service_queue_dropped']), ns3_service_superseded=int(f.get('service_superseded', 0))),
            queued_at_end=dict(python=py['final'][pid]['queued'], ns3=int(f['application_pending_packets'])),
            conservation=dict(python=gen_py_count == py['final'][pid]['received'] + py['final'][pid]['discarded'] + py['final'][pid]['queued'],
                              ns3=int(f['generated']) == int(f['received']) + int(f['application_pending_packets']) + int(f['service_queue_dropped']) + int(f.get('service_superseded', 0))),
            mac=dict(ns3_mac_final_failed=f.get('mac_final_failed'), ns3_retries=f.get('data_mpdu_retries'),
                     ns3_test_injected_drops=ns3_result.get('test_injected_drops'),
                     python_failed_attempts=sum(1 for e in py['events'] if e['patient'] == pid and not e['delivered'])),
        )
    # Per-tick state on the shared 50 ms grid (ns-3 control state at T vs Python after the step ending at T).
    station_pid = {int(r['station']): int(r['patient_id']) for r in ns3_events if r['event'] == 'generated'}
    py_rows = {(round(r['t_end'], 6), r['patient']): r for r in py['rows']}
    ticks_cmp = {pid: dict(compared=0, credit_equal=0, pending_equal=0, age_equal_1ms=0, mismatches=[]) for pid in pids}
    for st in ticks:
        T = round(float(st['time_s']) - NS3_START, 6)
        for row in st['per_station']:
            pid = station_pid.get(int(row['station']))
            r = py_rows.get((T, pid))
            if r is None or T < .1:  # before the first service decision both are start-up state
                continue
            c = ticks_cmp[pid]; c['compared'] += 1
            ce = abs(float(row['service_credit_bits']) - r['credit_bits']) < 1e-6
            pe = int(row['application_pending_packets']) == len(r['queue'])
            ae = r['age_s'] is not None and abs(float(row['age_s']) - r['age_s']) < 1e-3
            c['credit_equal'] += ce; c['pending_equal'] += pe; c['age_equal_1ms'] += ae
            if not (ce and pe and ae):
                c['mismatches'].append(dict(t=T, ns3_credit=float(row['service_credit_bits']), py_credit=r['credit_bits'],
                                            ns3_pending=int(row['application_pending_packets']), py_pending=len(r['queue']),
                                            ns3_age=float(row['age_s']), py_age=r['age_s']))
    for pid in pids:
        out[pid]['per_tick'] = ticks_cmp[pid]
        dl = next(r['deadline_s'] for r in py['rows'] if r['patient'] == pid)
        out[pid]['deadline'] = dict(deadline_s=float(dl),
            delivered_late=dict(python=int(sum(a > dl for a in out[pid]['delivered_age_s']['python'])),
                                ns3=int(sum(a > dl for a in out[pid]['delivered_age_s']['ns3']))))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--binary', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--seed', type=int, default=48201); ap.add_argument('--duration', type=float, default=6.)
    ap.add_argument('--rates', default='0,512,2048'); ap.add_argument('--sample-s', type=float, default=.05)
    ap.add_argument('--service-start-s', type=float, default=.05)
    ap.add_argument('--loss', action='store_true',
                    help='fail the first service attempt of every patient in both backends '
                         '(Python: forced failed draw; ns-3: test-only server drop of the start-up + first service packet)')
    a = ap.parse_args()
    root = Path(a.out); root.mkdir(parents=True, exist_ok=False)
    settings = settings_for(a.sample_s)
    summary = {}
    for rate in [float(x) for x in a.rates.split(',')]:
        out = root / f'rate-{int(rate)}'; out.mkdir()
        fail_step = None
        if a.loss and rate > 0:
            clean = python_run(settings, a.seed, rate, a.duration, a.service_start_s)
            first = min(e['attempt_s'] for e in clean['events'])
            fail_step = math.floor(round(first / settings.network.interval_s, 6))
            (out / 'python-fail-step.json').write_text(json.dumps(dict(step=fail_step, first_attempt_s=first)))
        py = python_run(settings, a.seed, rate, a.duration, a.service_start_s, fail_step)
        (out / 'python-steps.json').write_text(json.dumps(py['rows']))
        (out / 'python-events.json').write_text(json.dumps(py['events'], indent=1))
        res, ticks, ev = ns3_run(settings, a.seed, rate, a.duration, Path(a.binary), out,
                                 test_drop_first=2 if (a.loss and rate > 0) else 0)
        cmp = compare(py, res, ticks, ev, settings)
        (out / 'comparison.json').write_text(json.dumps(cmp, indent=1))
        summary[int(rate)] = {pid: dict(generated=c['generated'], delivered=c['delivered'], dropped=c['dropped'],
                                        submissions=c['submissions'], queued_at_end=c['queued_at_end'],
                                        conservation=c['conservation'],
                                        mean_delivered_age_s={k: (sum(v) / len(v) if v else None) for k, v in c['delivered_age_s'].items()},
                                        delivered_generation_times_equal=c['delivered_generation_times']['python'] == c['delivered_generation_times']['ns3'],
                                        delivered_generation_times_equal_excluding_startup=[g for g in c['delivered_generation_times']['python'] if g > 0] == [g for g in c['delivered_generation_times']['ns3'] if g > 0],
                                        delivered_step_equal_excluding_startup=[math.floor(round(t / .05, 6)) for t, g in zip(c['delivered_receive_times']['python'], c['delivered_generation_times']['python']) if g > 0] == [math.floor(round(t / .05, 6)) for t, g in zip(c['delivered_receive_times']['ns3'], c['delivered_generation_times']['ns3']) if g > 0],
                                        max_receive_time_difference_s=max((abs(a - b) for a, b in zip([t for t, g in zip(c['delivered_receive_times']['python'], c['delivered_generation_times']['python']) if g > 0], [t for t, g in zip(c['delivered_receive_times']['ns3'], c['delivered_generation_times']['ns3']) if g > 0])), default=None),
                                        per_tick={k: v for k, v in c['per_tick'].items() if k != 'mismatches'},
                                        deadline=c['deadline'], mac=c['mac'])
                          for pid, c in cmp.items()}
    (root / 'summary.json').write_text(json.dumps(dict(seed=a.seed, binary=a.binary, sample_s=a.sample_s,
                                                       duration_s=a.duration, rates=summary), indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
