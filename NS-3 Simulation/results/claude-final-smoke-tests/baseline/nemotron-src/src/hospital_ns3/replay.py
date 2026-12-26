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
    """Bounded-memory server AoI/PDR accumulator for continuous ns-3 runs.

    It stores counters and one AoI state per patient, plus a bounded duplicate
    window. Unlike replay ``summarize``, memory does not scale with packet count.
    """
    def __init__(self, stations=(), weights=None, duplicate_window=4096):
        self.weights = weights or {'normal': 1., 'moderate': 5., 'critical': 10.}
        self.duplicate_window = max(32, int(duplicate_window))
        self.state = {}
        self.last_time = 0.
        self.delay_sum = 0.
        self.delay_count = 0
        for station in stations: self._patient(int(station))

    def _patient(self, station):
        if station not in self.state:
            self.state[station] = {'generated': 0, 'received': 0, 'latest': 0.,
                'last': 0., 'integral': 0., 'weighted_integral': 0., 'peak': 0.,
                'rx_seen': set(), 'rx_order': deque(), 'priority': 'normal'}
        return self.state[station]

    def update(self, events, end_time, priorities=None):
        priorities = priorities or {}
        for station, cls in priorities.items(): self._patient(int(station))['priority'] = cls
        for event in events:
            station = int(event.get('patient_id', event['station']))
            s = self._patient(station)
            if event['event'] == 'generated':
                s['generated'] += 1
                continue
            seq = int(event['sequence'])
            if seq in s['rx_seen']: continue
            s['rx_seen'].add(seq); s['rx_order'].append(seq)
            if len(s['rx_order']) > self.duplicate_window:
                s['rx_seen'].discard(s['rx_order'].popleft())
            rx = float(event['server_receive_s'])
            gen = float(event['generation_s'])
            if rx < s['last'] or rx > end_time: continue
            dt = rx - s['last']; age = max(0., s['last'] - s['latest'])
            s['integral'] += age*dt + .5*dt*dt
            s['weighted_integral'] += (age*dt + .5*dt*dt) * float(self.weights.get(s['priority'], 1.))
            s['peak'] = max(s['peak'], age + dt)
            if gen > s['latest']: s['latest'] = gen
            s['last'] = rx; s['received'] += 1
            self.delay_sum += max(0., rx-gen); self.delay_count += 1
        end_time = float(end_time)
        for s in self.state.values():
            dt = max(0., end_time - s['last']); age = max(0., s['last'] - s['latest'])
            area = age*dt + .5*dt*dt
            s['integral'] += area
            s['weighted_integral'] += area * float(self.weights.get(s['priority'], 1.))
            s['peak'] = max(s['peak'], age+dt)
            s['last'] = end_time
        self.last_time = max(self.last_time, end_time)
        n = max(1, len(self.state)); total_gen = sum(s['generated'] for s in self.state.values())
        total_rx = sum(s['received'] for s in self.state.values())
        total_area = sum(s['integral'] for s in self.state.values())
        weighted = sum(s['weighted_integral'] for s in self.state.values())
        total_weight = sum(float(self.weights.get(s['priority'], 1.)) for s in self.state.values())
        per = [{'station': pid, 'priority': s['priority'], 'generated': s['generated'],
                'received': s['received'], 'pdr': s['received']/max(1,s['generated']),
                'mean_aoi_s': s['integral']/max(self.last_time,1e-30), 'peak_aoi_s': s['peak'],
                'goodput_bps': s['received']*1024/max(self.last_time,1e-30)}
               for pid,s in sorted(self.state.items())]
        return {'evidence':'streaming server-side AoI from ns-3 packet events',
            'duration_s':self.last_time,'stations':len(self.state),'generated':total_gen,
            'received':total_rx,'pdr':total_rx/max(1,total_gen),
            'mean_server_aoi_s':total_area/(n*max(self.last_time,1e-30)),
            'priority_weighted_mean_aoi_s':weighted/(max(self.last_time,1e-30)*max(total_weight,1e-30)),
            'maximum_instantaneous_aoi_s':max((s['peak'] for s in self.state.values()),default=0.),
            'mean_delay_s':self.delay_sum/self.delay_count if self.delay_count else None,
            'goodput_bps':total_rx*1024/max(self.last_time,1e-30),'per_station':per}
