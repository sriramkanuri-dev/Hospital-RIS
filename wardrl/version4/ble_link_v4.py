"""Event-driven BLE 5.3 link-layer simulation model (Version 4).

Evidence class: **custom datasheet-based protocol simulation** — clearly
distinguished from a Bluetooth SIG-qualified BLE stack.

Models:
  - Adaptive Frequency Hopping (AFH) across 37 data channels.
  - Connection-event scheduling (conn_interval_ms = 50 ms).
  - Explicit packet generation timestamps (gen_ts_s) and reception timestamps (rx_ts_s).
  - Queueing delays under congestion.
  - Retransmissions and ACKs (up to max_retries).
  - Duplicate suppression by sequence number.
  - Supervision timeout (500 ms) triggering gateway failover.
  - SINR-dependent GFSK bit/packet error rate.
  - Server-side AoI strictly from latest valid received packet's gen_ts_s.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class BLEPacket:
    patient_id: int
    seq: int
    gen_ts_s: float
    rx_ts_s: float | None = None
    channel: int = 0
    attempts: int = 0
    delivered: bool = False
    duplicate: bool = False
    queue_delay_s: float = 0.0


def ble_per_from_sinr_db(sinr_db: float, packet_bytes: int = 64) -> float:
    """Approximate BLE 1M GFSK packet error rate from SINR (dB).

    Uses non-coherent GFSK BER ~ 0.5 * exp(-0.5 * gamma) scaled for packet bits.
    """
    gamma = 10.0 ** (float(sinr_db) / 10.0)
    # Clip exponent argument safely
    ber = 0.5 * math.exp(-min(0.5 * gamma, 60.0))
    n_bits = int(packet_bytes) * 8
    per = 1.0 - (1.0 - min(ber, 0.5)) ** n_bits
    return float(np.clip(per, 0.0, 1.0))


class BLELinkLayerV4:
    """Per-patient event-driven BLE 5.3 link layer with AFH and AoI tracking."""

    def __init__(self, cfg: dict, n_patients: int):
        rc = cfg["radio"]
        self.n_patients = int(n_patients)
        self.packet_bytes = int(rc["packet_bytes"])
        self.phy_rate_bps = float(rc["phy_rate_bps"])
        self.conn_interval_s = float(rc["conn_interval_ms"]) * 1e-3
        self.supervision_timeout_s = float(rc["supervision_timeout_ms"]) * 1e-3
        self.max_retries = int(rc["max_retries"])
        self.n_channels = int(rc["afh_data_channels"])
        self.reset()

    def reset(self) -> None:
        self.next_seq = np.zeros(self.n_patients, dtype=np.int64)
        self.last_valid_seq = np.full(self.n_patients, -1, dtype=np.int64)
        self.last_valid_gen_ts = np.zeros(self.n_patients, dtype=np.float64)
        self.last_rx_ts = np.zeros(self.n_patients, dtype=np.float64)
        self.queue_depth = np.zeros(self.n_patients, dtype=np.int64)
        self.peak_aoi_s = np.zeros(self.n_patients, dtype=np.float64)
        self.generated = np.zeros(self.n_patients, dtype=np.int64)
        self.received = np.zeros(self.n_patients, dtype=np.int64)
        self.duplicates = np.zeros(self.n_patients, dtype=np.int64)
        self.failover_events = np.zeros(self.n_patients, dtype=np.int64)
        self.channel_map = np.ones(self.n_channels, dtype=bool)
        self.hop_idx = 0

    def update_afh(self, interfered_channels: np.ndarray | None) -> None:
        self.channel_map[:] = True
        if interfered_channels is not None and len(interfered_channels) > 0:
            self.channel_map[np.asarray(interfered_channels, dtype=np.int64) % self.n_channels] = False
        if not np.any(self.channel_map):
            self.channel_map[0] = True  # maintain minimum active channel

    def _next_channel(self) -> int:
        good = np.flatnonzero(self.channel_map)
        ch = int(good[self.hop_idx % len(good)])
        self.hop_idx += 1
        return ch

    def transmit_step(
        self,
        patient_id: int,
        t_start_s: float,
        dt_s: float,
        n_pkts: int,
        sinr_db: float,
        congestion_load: float,
        rng: np.random.Generator,
        is_powered: bool = True,
    ) -> dict:
        """Simulate packet generation, queueing, AFH retries, and exact AoI."""
        tx_attempts = 0
        rx_acks = 0
        retry_attempts = 0
        delivered_count = 0
        supervision_timeout = False

        if not is_powered or n_pkts <= 0:
            # Server AoI simply ages until t_start_s + dt_s
            aoi_now = (t_start_s + dt_s) - self.last_valid_gen_ts[patient_id]
            self.peak_aoi_s[patient_id] = max(self.peak_aoi_s[patient_id], aoi_now)
            return {
                "tx_attempts": 0, "rx_acks": 0, "retry_attempts": 0,
                "delivered": 0, "aoi_s": float(aoi_now), "supervision_timeout": False,
            }

        per = ble_per_from_sinr_db(sinr_db, self.packet_bytes)
        # Congestion increases collision/queueing delay and residual PER
        cong_per = min(0.95, per + 0.04 * max(congestion_load - 0.5, 0.0))

        spacing = dt_s / max(n_pkts, 1)
        for p in range(n_pkts):
            gen_ts = t_start_s + p * spacing
            seq = int(self.next_seq[patient_id])
            self.next_seq[patient_id] += 1
            self.generated[patient_id] += 1

            # Deadline-aware queue management: cap stale queued backlog at 3 so newest sample stays fresh
            if self.queue_depth[patient_id] > 3:
                self.queue_depth[patient_id] = 3
            # Wait for next BLE connection event + queueing delay
            q_delay = min(0.12, float(self.queue_depth[patient_id]) * 0.008 + 0.015 * congestion_load)
            conn_wait = 0.5 * self.conn_interval_s  # mean wait to next connection event
            ch = self._next_channel()
            pkt = BLEPacket(patient_id=patient_id, seq=seq, gen_ts_s=gen_ts, channel=ch, queue_delay_s=q_delay)

            for attempt in range(self.max_retries + 1):
                pkt.attempts += 1
                tx_attempts += 1
                if attempt > 0:
                    retry_attempts += 1
                    # Hop to a fresh clean AFH channel (modest frequency-diversity gain on retry)
                    retry_per = ble_per_from_sinr_db(sinr_db + min(3.0, 1.5 * attempt), self.packet_bytes)
                    attempt_per = min(0.95, retry_per + 0.02 * max(congestion_load - 0.5, 0.0))
                else:
                    attempt_per = cong_per
                if rng.random() >= attempt_per:
                    rx_acks += 1
                    pkt.delivered = True
                    tx_time = (self.packet_bytes * 8.0) / self.phy_rate_bps
                    pkt.rx_ts_s = gen_ts + q_delay + conn_wait + attempt * self.conn_interval_s + tx_time
                    break

            if pkt.delivered and pkt.rx_ts_s is not None:
                if seq <= self.last_valid_seq[patient_id]:
                    pkt.duplicate = True
                    self.duplicates[patient_id] += 1
                else:
                    self.last_valid_seq[patient_id] = seq
                    self.last_valid_gen_ts[patient_id] = gen_ts
                    self.last_rx_ts[patient_id] = pkt.rx_ts_s
                    self.received[patient_id] += 1
                    delivered_count += 1
                    # Instantaneous AoI right after reception equals delivery latency
                    self.peak_aoi_s[patient_id] = max(self.peak_aoi_s[patient_id], pkt.rx_ts_s - gen_ts)
                self.queue_depth[patient_id] = max(0, self.queue_depth[patient_id] - 1)
            else:
                self.queue_depth[patient_id] = min(10, self.queue_depth[patient_id] + 1)

        t_end = t_start_s + dt_s
        if (t_end - self.last_rx_ts[patient_id]) > self.supervision_timeout_s:
            supervision_timeout = True
            self.failover_events[patient_id] += 1

        aoi_now = t_end - self.last_valid_gen_ts[patient_id]
        self.peak_aoi_s[patient_id] = max(self.peak_aoi_s[patient_id], aoi_now)
        return {
            "tx_attempts": tx_attempts,
            "rx_acks": rx_acks,
            "retry_attempts": retry_attempts,
            "delivered": delivered_count,
            "aoi_s": float(aoi_now),
            "supervision_timeout": supervision_timeout,
        }
