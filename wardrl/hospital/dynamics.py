"""Shared, seeded dynamic hospital conditions for the Python and ns-3 simulators.

One ``DynamicScenario`` produces, at a fixed update period, the same three
processes for both simulators from the same seed:

* large-scale shadowing of every sensor-to-AP link in a ward, as a first-order
  Gauss-Markov (Gudmundson) process in dB, which models people moving between
  the bed sensor, the RIS panel and the APs;
* independent AP failure and repair (single-fault per ward, only in wards
  with a redundant AP, so failover is always possible);
* clinical deterioration events that temporarily raise a non-ICU patient to
  Critical priority (higher sampling demand and AoI weight), then restore the
  patient's base priority. ICU patients are always Critical already.

The generator advances strictly in time order and draws a fixed number of
random variates per update, so every consumer that walks the same update grid
sees identical values. It is disabled (no object is created) unless a
``dynamic_*`` rate or spread in ``SimulationConfig`` is positive, which keeps
every historical static configuration unchanged.
"""
import math

import numpy as np

STREAM_TAG = 0x44594E  # "DYN": separates these draws from the simulator's own streams.


def dynamics_enabled(config):
    return bool(config.dynamic_shadowing_std_db > 0 or config.dynamic_ap_failure_rate_per_s > 0
                or config.dynamic_escalation_rate_per_s > 0)


class DynamicScenario:
    def __init__(self, topology, config, seed, exempt_patients=(), base_priorities=None):
        self.config = config
        self.update_s = float(config.dynamic_update_s)
        self.wards = [(ward.id, tuple(bed.id for bed in ward.beds), tuple(ward.access_points))
                      for ward in topology.wards]
        self.links = [(pid, ward_id, ap) for ward_id, beds, aps in self.wards for pid in beds for ap in aps]
        self.link_index = {(pid, ap): index for index, (pid, _, ap) in enumerate(self.links)}
        self.ward_slices = {}
        for ward_id, beds, aps in self.wards:
            self.ward_slices[ward_id] = np.array([[self.link_index[(pid, ap)] for ap in aps] for pid in beds],
                                                 dtype=int).reshape(len(beds), len(aps))
        self.redundant = [(ward_id, aps) for ward_id, _, aps in self.wards if len(aps) >= 2]
        exempt = set(exempt_patients)
        self.eligible = [pid for _, beds, _ in self.wards for pid in beds if pid not in exempt]
        self.base_priorities = dict(base_priorities or {})
        streams = np.random.SeedSequence([int(seed), STREAM_TAG]).spawn(3)
        self.shadow_rng, self.failure_rng, self.clinical_rng = map(np.random.default_rng, streams)
        self.rho = (math.exp(-self.update_s / config.dynamic_shadowing_tau_s)
                    if config.dynamic_shadowing_tau_s > 0 else 0.)
        self.tick = -1
        self.shadow_db = np.zeros(len(self.links))
        self.failed = {}       # (ward, ap) -> repair time (s)
        self.escalated = {}    # patient -> end time (s)
        self.failure_events = []
        self.escalation_events = []

    # -- generation -------------------------------------------------------
    def advance_to(self, time_s):
        """Advance to the update that covers ``time_s`` (seconds since traffic start)."""
        target = int(math.floor(max(0., time_s) / self.update_s + 1e-9))
        while self.tick < target:
            self._step()
        return self

    def _step(self):
        config = self.config
        self.tick += 1
        now = self.tick * self.update_s
        noise = self.shadow_rng.standard_normal(len(self.links))
        sigma = config.dynamic_shadowing_std_db
        if self.tick == 0:
            self.shadow_db = sigma * noise
        else:
            self.shadow_db = self.rho * self.shadow_db + math.sqrt(1. - self.rho ** 2) * sigma * noise
        # AP failures: one uniform per AP per update plus one repair draw, always consumed.
        p_fail = 1. - math.exp(-config.dynamic_ap_failure_rate_per_s * self.update_s)
        low, high = config.dynamic_ap_repair_s
        for ward_id, aps in self.redundant:
            draws = self.failure_rng.random(len(aps))
            repair = self.failure_rng.uniform(low, high)
            for ap in aps:
                if (ward_id, ap) in self.failed and self.failed[(ward_id, ap)] <= now + 1e-9:
                    del self.failed[(ward_id, ap)]
                    self.failure_events.append({"time_s": now, "ward": ward_id, "ap_id": ap, "event": "recovered"})
            if any(key[0] == ward_id for key in self.failed):
                continue  # single fault per ward: a redundant AP always remains
            for draw, ap in zip(draws, aps):
                if draw < p_fail:
                    self.failed[(ward_id, ap)] = now + repair
                    self.failure_events.append({"time_s": now, "ward": ward_id, "ap_id": ap, "event": "failed",
                                                "repair_s": repair})
                    break
        # Clinical deterioration of non-ICU patients.
        p_escalate = 1. - math.exp(-config.dynamic_escalation_rate_per_s * self.update_s)
        draws = self.clinical_rng.random(len(self.eligible))
        lengths = self.clinical_rng.uniform(*config.dynamic_escalation_s, size=len(self.eligible))
        for draw, length, pid in zip(draws, lengths, self.eligible):
            if pid in self.escalated:
                if self.escalated[pid] <= now + 1e-9:
                    del self.escalated[pid]
                    self.escalation_events.append({"time_s": now, "patient_id": pid, "event": "restored"})
            elif draw < p_escalate:
                self.escalated[pid] = now + length
                self.escalation_events.append({"time_s": now, "patient_id": pid, "event": "escalated",
                                               "duration_s": float(length)})

    # -- queries ----------------------------------------------------------
    def shadow_gain_db(self, patient_id, ap_id):
        return float(self.shadow_db[self.link_index[(patient_id, ap_id)]])

    def ward_shadow_linear(self, ward_id, bed_ids=None, ap_ids=None):
        """(beds x APs) linear power-gain multipliers in the given bed and AP order.

        Links unknown to the scenario (a ward added after construction) get 0 dB.
        """
        if bed_ids is None and ap_ids is None and ward_id in self.ward_slices:
            return 10 ** (self.shadow_db[self.ward_slices[ward_id]] / 10)
        values = np.array([[self.shadow_db[self.link_index[(pid, ap)]] if (pid, ap) in self.link_index else 0.
                            for ap in ap_ids] for pid in bed_ids], dtype=float).reshape(len(bed_ids), len(ap_ids))
        return 10 ** (values / 10)

    def failed_aps(self):
        return set(self.failed)

    def priority(self, patient_id):
        """Priority index for this update (escalated patients are Critical)."""
        if patient_id in self.escalated:
            return 2
        return self.base_priorities.get(patient_id)

    def link_shadowing_map(self, digits=3):
        return {f"{pid}:{ap}": round(float(value), digits)
                for (pid, _, ap), value in zip(self.links, self.shadow_db)}
