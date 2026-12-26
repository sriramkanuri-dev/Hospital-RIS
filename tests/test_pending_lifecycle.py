"""Shared Python traffic lifecycle under a permanent server outage."""
from dataclasses import replace
from pathlib import Path

from wardrl.hospital.settings import HospitalSettings


def trace(expiry):
    settings=HospitalSettings.load(Path('NS-3 Simulation/config/dynamic-test/one-ward-two-beds.json'))
    settings=replace(settings,network=replace(settings.network,adaptive_sampling=True,
        adaptive_backpressure=True,adaptive_pending_expiry=expiry,priority_change_probability=0.,
        deadlines_s=(.3,)*3,sampling_intervals_s=(.2,)*3,adaptive_sampling_min_s=(.05,)*3,
        adaptive_age_target_s=(.15,)*3))
    sim=settings.simulation(97301);sim.server_failed=True
    for _ in range(40):sim.step('fair')
    return sim


def test_python_pending_deadline_bounds_source_blocking():
    sim=trace(True)
    for p in sim.patients.values():
        assert p.offered>=5
        assert p.expired>=4 and p.discarded==p.expired
        assert p.offered==p.received+p.discarded+len(p.queue)
        assert len(p.queue)<=1 and p.received==0
        assert p.latest_generation_s==0.  # local expiry never refreshes AoI
        assert p.battery_j>=0


def test_python_legacy_backpressure_remains_reproducible():
    sim=trace(False)
    for p in sim.patients.values():
        assert p.offered==1 and p.received==0 and p.expired==0
        assert len(p.queue)==1
