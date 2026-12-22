"""Task 10: opt-in redundant ICU uplink logic and association-repair backoff.

Pure-Python, side-effect free, and NOT yet wired into the ns-3 data path: the
packet-level dual-association transport needs C++ changes (see DESIGN.md of
outputs/final-research/remaining-issues-resolution/task10-*). Everything here
defaults to the historical behaviour when the new options are off.
"""
from __future__ import annotations

from dataclasses import dataclass, field

LEGACY_REPAIR_COOLDOWN_S = 5.0


def repair_cooldown_s(control_interval_s, failed_repairs=0, mode='legacy',
                      first_retry_s=1.0, cap_s=LEGACY_REPAIR_COOLDOWN_S):
    """Minimum time between association repairs of one station.

    ``legacy`` is the historical fixed max(5 s, 4 control intervals). ``escalating``
    retries sooner after a repair that did not restore the association: the first
    retry waits max(first_retry_s, 4 intervals), each further failed repair doubles
    the wait, capped at the legacy value so repeated failures never retry faster
    than a bounded exponential schedule (no repair storm).
    """
    legacy = max(LEGACY_REPAIR_COOLDOWN_S, 4 * control_interval_s)
    if mode == 'legacy':
        return legacy
    if mode != 'escalating':
        raise ValueError(f'unknown repair backoff mode {mode!r}')
    if failed_repairs <= 0:
        return legacy            # a first repair of a healthy-then-broken link keeps the guard
    base = max(first_retry_s, 4 * control_interval_s)
    return min(legacy, base * 2 ** (failed_repairs - 1))


def select_secondary_ap(rssi_by_ap, feasible_by_ap, primary_ap, ap_ward=None, min_margin_db=0.0):
    """Best feasible AP different from the primary; None when no second usable link exists.

    ``ap_ward`` optionally maps AP id -> channel/ward group; APs sharing the primary's
    group are rejected because a co-channel secondary fades together with the primary.
    """
    best = None
    for ap, rssi in rssi_by_ap.items():
        if ap == primary_ap or not feasible_by_ap.get(ap, False):
            continue
        if ap_ward is not None and ap_ward.get(ap) == ap_ward.get(primary_ap) and ap_ward.get(ap) is not None:
            continue
        if best is None or rssi > best[1]:
            best = (ap, rssi)
    if best is None:
        return None
    return best[0]


def pair_ris_code(code_rssi, ap_pair):
    """Association-aware RIS code for a (primary, secondary) pair: maximise the weaker link.

    ``code_rssi`` maps code -> {ap: predicted rssi dbm}. Ties go to the lower code
    (deterministic, matches the historical argmax behaviour).
    """
    primary, secondary = ap_pair
    best_code, best_score = None, -float('inf')
    for code in sorted(code_rssi):
        r = code_rssi[code]
        score = min(r.get(primary, -float('inf')), r.get(secondary, -float('inf')) if secondary is not None else float('inf'))
        if score > best_score:
            best_code, best_score = code, score
    return best_code


@dataclass
class FailoverConfig:
    fail_ticks: int = 1          # consecutive bad primary observations before failover
    recover_ticks: int = 4       # consecutive verified-good primary observations before fallback
    min_dwell_ticks: int = 8     # anti-flap: minimum ticks on a leg after any switch


@dataclass
class FailoverState:
    cfg: FailoverConfig = field(default_factory=FailoverConfig)
    active: str = 'primary'      # 'primary' or 'secondary'
    bad: int = 0
    good: int = 0
    dwell: int = 10 ** 9
    switches: int = 0

    def step(self, primary_ok: bool, secondary_ok: bool) -> str:
        """Advance one tick and return the leg that carries the stream.

        Failover requires the secondary to be verified usable (never fail over into a
        dead link). Fallback to the primary requires ``recover_ticks`` consecutive
        verified-good primary ticks AND a still-usable secondary is not required.
        """
        self.dwell += 1
        if self.active == 'primary':
            self.bad = 0 if primary_ok else self.bad + 1
            if self.bad >= self.cfg.fail_ticks and secondary_ok and self.dwell >= self.cfg.min_dwell_ticks:
                self._switch('secondary')
        else:
            self.good = self.good + 1 if primary_ok else 0
            if self.good >= self.cfg.recover_ticks and self.dwell >= self.cfg.min_dwell_ticks:
                self._switch('primary')
            elif not secondary_ok and primary_ok:
                self._switch('primary')      # secondary died first: return immediately
        return self.active

    def _switch(self, leg):
        self.active, self.bad, self.good, self.dwell = leg, 0, 0, 0
        self.switches += 1


class Deduplicator:
    """Server-side first-arrival-wins packet deduplication per stream.

    Mirrors the existing ns-3 server rule (`stream.sequences.insert(seq)`), adding
    explicit duplicate and latency-gain accounting. AoI uses the first copy only.
    """

    def __init__(self):
        self.first = {}              # (stream, seq) -> first receive time
        self.unique = 0
        self.duplicates = 0
        self.latency_gain_s = 0.0    # sum over duplicated seqs of (later - first)

    def receive(self, stream, seq, t_rx):
        key = (stream, seq)
        if key in self.first:
            self.duplicates += 1
            self.latency_gain_s += max(0.0, t_rx - self.first[key])
            return False
        self.first[key] = t_rx
        self.unique += 1
        return True

    @property
    def duplication_ratio(self):
        total = self.unique + self.duplicates
        return self.duplicates / total if total else 0.0
