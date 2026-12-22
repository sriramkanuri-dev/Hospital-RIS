"""The next observation must describe executed AP activation, not availability."""
import pytest
from hospital_ns3 import persistent_hospital
from _action_fixture import BINARY, make_config, run, FixedPolicy


@pytest.mark.skipif(not BINARY.is_file(), reason="build ns-3 first")
def test_next_policy_observation_includes_ap_limit(tmp_path, monkeypatch):
    config = make_config(tmp_path, beds=6, aps=2)
    seen = []
    original = persistent_hospital.HospitalController.mahdrl
    decision = FixedPolicy.decision

    def inspect(self, rows, deltas, dt):
        limited = set(self.ap_limited)
        available = dict(self.ap_available)
        def check(policy, observations, greedy=True):
            for ward_id, _, _, features, _, ap_count, _ in observations:
                expected = sum(available.get((ward_id, ap), True) and
                               (ward_id, ap) not in limited
                               for ap in self.sim.topology.wards[0].access_points) / ap_count
                seen.append((float(features[3]), expected))
            return decision(policy, observations, greedy)
        monkeypatch.setattr(FixedPolicy, "decision", check)
        return original(self, rows, deltas, dt)

    monkeypatch.setattr(persistent_hospital.HospitalController, "mahdrl", inspect)
    run(tmp_path, monkeypatch, "ap-feedback", config,
        ["--mahdrl-ap-activation", "on"], duration=6., ap_limit=1)
    assert any(expected == .5 for _, expected in seen)
    assert all(actual == pytest.approx(expected) for actual, expected in seen)
