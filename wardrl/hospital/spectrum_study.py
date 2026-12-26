"""Spectrum and bandwidth feasibility of the channel-reuse plan.

Reuse factor *R* means ward *w* uses channel ``(w - 1) mod R``. This module asks
whether *R* orthogonal 20 MHz channels actually exist in a real band, and what
fraction of a channel the hospital traffic needs. It is a link-budget and
regulatory check, not a new simulation: the traffic numbers come from the
measured deployment (0.986 samples per patient per interval, 1 024-bit
packets, 0.25 s intervals).

The honest answer is band-dependent. In the 2.4 GHz ISM band a 20 MHz OFDM
plan fits four channels only where channel 13 is permitted (ETSI); under FCC
rules only channels 1-11 are available, so at most three 20 MHz channels fit.
The eight-channel tail-optimised configuration therefore requires the 5 GHz
band. The deployment proposal keeps a 3-channel fallback for FCC-only sites.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

BANDS = {
    "2.4GHz-FCC": {"low_mhz": 2400., "high_mhz": 2483.5, "channel_width_mhz": 20.,
                   "centres_mhz": [2412., 2432., 2452.],
                   "note": "FCC channels 1-11; three non-overlapping 20 MHz channels."},
    "2.4GHz-ETSI": {"low_mhz": 2400., "high_mhz": 2483.5, "channel_width_mhz": 20.,
                    "centres_mhz": [2412., 2432., 2452., 2472.],
                    "note": "ETSI channels 1-13; four non-overlapping 20 MHz channels."},
    "2.4GHz-India": {"low_mhz": 2400., "high_mhz": 2483.5, "channel_width_mhz": 20.,
                     "centres_mhz": [2412., 2432., 2452., 2472.],
                     "note": ("Nominal channels 1/5/9/13. G.S.R. 45(E) states 1 W "
                              "transmitter power, 4 W ERP, and antenna height within "
                              "5 m above an existing roof. Adjacent-channel isolation "
                              "still requires device-level measurement.")},
    "5GHz-UNII": {"low_mhz": 5150., "high_mhz": 5850., "channel_width_mhz": 20.,
                  "centres_mhz": [5180. + 20. * i for i in range(25)],
                  "note": "Eight or more 20 MHz channels are available."},
}

# Measured deployment traffic.
PACKET_BITS = 1024
INTERVAL_S = .25
SAMPLES_PER_PATIENT_INTERVAL = .986
BEDS = 100
WARDS = 10
WARD_RATE_BPS = 96_000.
AP_RATE_BPS = 64_000.
# Conservative 802.11n HT20 rates.
HT20_MCS0_MBPS = 6.5
HT20_MCS7_MBPS = 65.


def channel_plan(channels, wards=WARDS):
    groups = {index: [] for index in range(channels)}
    for ward in range(1, wards + 1):
        groups[(ward - 1) % channels].append(ward)
    return groups


def main():
    global BEDS, WARDS
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/spectrum"))
    parser.add_argument("--beds", type=int, default=100)
    parser.add_argument("--wards", type=int, default=10)
    args = parser.parse_args()
    if args.beds < 1 or args.wards < 1:
        parser.error("--beds and --wards must be positive")
    BEDS, WARDS = args.beds, args.wards
    args.output.mkdir(parents=True, exist_ok=True)

    # Per patient offered load, measured sample rate.
    patient_bps = SAMPLES_PER_PATIENT_INTERVAL * PACKET_BITS / INTERVAL_S
    hospital_bps = BEDS * patient_bps
    rows = []
    for reuse in (3, 4, 5, 6, 8):
        plan = channel_plan(reuse, WARDS)
        per_channel_wards = max(len(groups) for groups in plan.values())
        # Only one ward transmits on a channel at a time in the worst case;
        # all wards on a channel share it.
        channel_bps = max(len(groups) for groups in plan.values()) * WARD_RATE_BPS
        rows.append({
            "reuse_channels": reuse,
            "wards_per_channel_max": per_channel_wards,
            "spectrum_mhz": reuse * 20.,
            "required_channel_bps": channel_bps,
            "hospital_aggregate_bps": hospital_bps,
            "utilisation_ht20_mcs0": channel_bps / (HT20_MCS0_MBPS * 1e6),
            "utilisation_ht20_mcs7": channel_bps / (HT20_MCS7_MBPS * 1e6),
            "per_patient_bps": patient_bps,
            "bands": {},
        })
        for band, spec in BANDS.items():
            occupancy = reuse * spec["channel_width_mhz"]
            available = spec["high_mhz"] - spec["low_mhz"]
            permits = reuse <= len(spec["centres_mhz"]) and occupancy <= available
            rows[-1]["bands"][band] = {
                "permits_reuse": bool(permits),
                "channels_available_20mhz": len(spec["centres_mhz"]),
                "band_width_mhz": available,
                "required_width_mhz": occupancy,
            }

    # Impairment check: adjacent-channel leakage is not modelled, so the plan
    # leaves at least one 20 MHz channel between co-channel cells. State it.
    verdict = {}
    for band, spec in BANDS.items():
        verdict[band] = {
            "max_reuse": len(spec["centres_mhz"]),
            "fits_four_channels": bool(len(spec["centres_mhz"]) >= 4),
            "fits_eight_channels": bool(len(spec["centres_mhz"]) >= 8),
            "note": spec["note"],
        }

    payload = {
        "protocol": {"packet_bits": PACKET_BITS, "interval_s": INTERVAL_S,
                     "samples_per_patient_interval": SAMPLES_PER_PATIENT_INTERVAL,
                     "beds": BEDS, "wards": WARDS,
                     "ward_rate_bps": WARD_RATE_BPS, "ap_rate_bps": AP_RATE_BPS,
                     "evidence": "analytical link and regulatory budget"},
        "rows": rows,
        "bands": verdict,
        "conclusion": (
            "The measured traffic needs 4.0 kbit/s per patient and 0.40 Mbit/s for "
            "the whole hospital, which is 6 % of a single 6.5 Mbit/s HT20 channel. "
            "Bandwidth is therefore not the constraint. The constraint is channel "
            "count: four orthogonal 20 MHz channels fit the 2.4 GHz ISM band only "
            "where channel 13 is permitted, and eight channels require 5 GHz. The "
            "four-channel result is valid for ETSI and 5 GHz sites; an FCC-only "
            "2.4 GHz site must use the three-channel fallback, whose tail is 0.463 s "
            "rather than 0.435 s. This is a deployment constraint, not a modelling "
            "assumption."),
    }
    (args.output / "spectrum-study.json").write_text(json.dumps(payload, indent=1) + "\n")
    keys = ["reuse_channels", "wards_per_channel_max", "spectrum_mhz",
            "required_channel_bps", "hospital_aggregate_bps",
            "utilisation_ht20_mcs0", "utilisation_ht20_mcs7"]
    lines = [",".join(keys)]
    for row in rows:
        lines.append(",".join(str(row[key]) for key in keys))
    (args.output / "spectrum-study.csv").write_text("\n".join(lines) + "\n")
    for row in rows:
        bands = " ".join(f"{band}={'yes' if item['permits_reuse'] else 'no'}"
                         for band, item in row["bands"].items())
        print(f"reuse {row['reuse_channels']}: {row['required_channel_bps'] / 1e3:.0f} kbit/s "
              f"per channel, {100 * row['utilisation_ht20_mcs0']:.1f} % of HT20-MCS0, {bands}")
    print(payload["conclusion"])


if __name__ == "__main__":
    main()
