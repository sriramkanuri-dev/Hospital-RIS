"""Metrics computed from actual generated/received packet event CSV rows."""
from __future__ import annotations
import csv
from collections import defaultdict, deque
from pathlib import Path


def load_events(paths):
    rows=[]
    for source in paths:
        with Path(source).open(newline='',encoding='utf-8') as stream:
            for row in csv.DictReader(stream):
                event=(row.get('event') or '').strip().lower()
                if event not in {'generated','received'}: continue
                try:
                    rows.append({**row,'event':event,'station':int(row.get('patient_id') or row['station']),
                        'sequence':int(row.get('sequence') or 0),
                        'generation_s':float(row.get('generation_s') or 0),
                        'server_receive_s':(float(row['server_receive_s']) if row.get('server_receive_s') else None),
                        'age_s':(float(row['age_s']) if row.get('age_s') else None)})
                except (KeyError,ValueError) as exc:
                    raise ValueError(f'Invalid ns-3 event row in {source}: {row}') from exc
    return sorted(rows,key=lambda x:(x['server_receive_s'] or x['generation_s'],x['station'],x['sequence']))


def summarize(events, duration_s, priorities=None, weights=None, expected_stations=None):
    """Server-side AoI integral ignores duplicate/out-of-order old generations."""
    if duration_s<=0: raise ValueError('duration_s must be positive')
    priorities=priorities or {}; weights=weights or {'normal':1.,'moderate':5.,'critical':10.}
    generated=defaultdict(set); delivered=defaultdict(set); latest=defaultdict(float)
    received_rows=defaultdict(list); delays=[]; mac_failures=0
    for event in events:
        station=event['station']; seq=event['sequence']
        if event['event']=='generated': generated[station].add(seq)
        elif event['event']=='received':
            delivered[station].add(seq)
            rx=event['server_receive_s']; gen=event['generation_s']
            if rx is not None:
                received_rows[station].append((rx,gen,seq))
                delays.append(max(0.,rx-gen))
    stations=sorted(set(generated)|set(delivered)|set(expected_stations or ()))
    per=[]; weighted_integral=0.; sum_weights=0.; aggregate_integral=0.; aggregate_peak=0.
    for station in stations:
        updates=sorted(received_rows[station]); newest=0.; last=0.; integral=0.; peak=0.
        # Initial server generation timestamp is zero, matching the environment's cold start.
        for rx,gen,seq in updates:
            if rx<last or rx>duration_s: continue
            age_at_rx=max(0.,last-newest)
            dt=rx-last; integral+=age_at_rx*dt+.5*dt*dt; peak=max(peak,age_at_rx+dt)
            if gen>newest: newest=gen
            last=rx
        end=max(last,duration_s); age=max(0.,last-newest); dt=max(0.,end-last)
        integral+=age*dt+.5*dt*dt; peak=max(peak,age+dt)
        mean=integral/duration_s; aggregate_integral+=integral; aggregate_peak=max(aggregate_peak,peak)
        class_name=priorities.get(station,'normal'); weight=float(weights.get(class_name,1.))
        weighted_integral+=mean*weight;sum_weights+=weight
        offered=len(generated[station]); got=len(delivered[station])
        per.append({'station':station,'priority':class_name,'generated':offered,'received':got,
                    'pdr':got/max(1,offered),'mean_aoi_s':mean,'peak_aoi_s':peak,
                    'goodput_bps':got*1024/duration_s})
    n=max(1,len(stations)); total_gen=sum(len(generated[s]) for s in stations); total_rx=sum(len(delivered[s]) for s in stations)
    return {'evidence':'replay of recorded ns-3 packet events','duration_s':duration_s,'stations':len(stations),
        'generated':total_gen,'received':total_rx,'pdr':total_rx/max(1,total_gen),
        'mean_server_aoi_s':aggregate_integral/(n*duration_s),
        'priority_weighted_mean_aoi_s':weighted_integral/max(sum_weights,1e-30),
        'maximum_instantaneous_aoi_s':aggregate_peak,'mean_delay_s':sum(delays)/len(delays) if delays else None,
        'goodput_bps':total_rx*1024/duration_s,'per_station':per}


class StreamingAoI:
    """Bounded-memory server AoI/PDR accumulator, exactly equivalent to ``summarize``.

    ``update(events, end_time)`` returns what ``summarize(all events so far, end_time)``
    returns, without keeping the event history. Receptions later than ``end_time``
    are counted as delivered (as ``summarize`` does) but their AoI contribution is
    deferred to the first update whose horizon includes them, instead of being
    dropped. Memory is one state per patient, a small pending heap of not-yet-due
    receptions and a bounded duplicate window.
    """
    def __init__(self, stations=(), weights=None, duplicate_window=4096):
        self.weights = weights or {'normal': 1., 'moderate': 5., 'critical': 10.}
        self.duplicate_window = max(32, int(duplicate_window))
        self.state = {}
        self.event_stations = set()
        self.last_time = 0.
        self.delay_sum = 0.
        self.delay_count = 0
        for station in stations: self._patient(int(station))

    def _patient(self, station):
        if station not in self.state:
            self.state[station] = {'generated': 0, 'received': 0, 'newest': 0., 'last': 0.,
                'integral': 0., 'peak': 0., 'pending': [], 'rx_seen': set(), 'rx_order': deque(),
                'priority': 'normal'}
        return self.state[station]

    def update(self, events, end_time, priorities=None, expected_stations=None):
        import heapq
        end_time = float(end_time)
        if end_time <= 0: raise ValueError('end_time must be positive')
        priorities = priorities or {}
        for station, cls in priorities.items(): self._patient(int(station))['priority'] = cls
        for event in events:
            station = int(event.get('patient_id', event['station']))
            s = self._patient(station); self.event_stations.add(station)
            if event['event'] == 'generated':
                s['generated'] += 1
                continue
            if event['event'] != 'received': continue
            seq = int(event['sequence'])
            if seq in s['rx_seen']: continue
            s['rx_seen'].add(seq); s['rx_order'].append(seq)
            if len(s['rx_order']) > self.duplicate_window:
                s['rx_seen'].discard(s['rx_order'].popleft())
            s['received'] += 1
            rx = event.get('server_receive_s')
            if rx is None: continue
            rx = float(rx); gen = float(event['generation_s'])
            self.delay_sum += max(0., rx - gen); self.delay_count += 1
            heapq.heappush(s['pending'], (rx, gen, seq))
        for s in self.state.values():
            # Commit receptions that are due, in (rx, gen, seq) order as summarize sorts them.
            while s['pending'] and s['pending'][0][0] <= end_time:
                rx, gen, _ = heapq.heappop(s['pending'])
                if rx < s['last']: continue
                age = max(0., s['last'] - s['newest']); dt = rx - s['last']
                s['integral'] += age * dt + .5 * dt * dt; s['peak'] = max(s['peak'], age + dt)
                if gen > s['newest']: s['newest'] = gen
                s['last'] = rx
        self.last_time = end_time
        expected = {int(x) for x in (expected_stations if expected_stations is not None else self.state)}
        stations = sorted(self.event_stations | expected)
        per = []; weighted = 0.; total_weight = 0.; area_total = 0.; peak_total = 0.
        for station in stations:
            s = self._patient(station)
            end = max(s['last'], end_time); age = max(0., s['last'] - s['newest']); dt = max(0., end - s['last'])
            integral = s['integral'] + age * dt + .5 * dt * dt; peak = max(s['peak'], age + dt)
            mean = integral / end_time; area_total += integral; peak_total = max(peak_total, peak)
            weight = float(self.weights.get(s['priority'], 1.)); weighted += mean * weight; total_weight += weight
            per.append({'station': station, 'priority': s['priority'], 'generated': s['generated'],
                        'received': s['received'], 'pdr': s['received'] / max(1, s['generated']),
                        'mean_aoi_s': mean, 'peak_aoi_s': peak, 'goodput_bps': s['received'] * 1024 / end_time})
        n = max(1, len(stations))
        total_gen = sum(x['generated'] for x in per); total_rx = sum(x['received'] for x in per)
        return {'evidence': 'streaming server-side AoI from ns-3 packet events (exactly equivalent to replay summarize)',
            'duration_s': end_time, 'stations': len(stations), 'generated': total_gen,
            'received': total_rx, 'pdr': total_rx / max(1, total_gen),
            'mean_server_aoi_s': area_total / (n * end_time),
            'priority_weighted_mean_aoi_s': weighted / max(total_weight, 1e-30),
            'maximum_instantaneous_aoi_s': peak_total,
            'mean_delay_s': self.delay_sum / self.delay_count if self.delay_count else None,
            'goodput_bps': total_rx * 1024 / end_time, 'per_station': per}
