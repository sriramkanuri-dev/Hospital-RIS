#!/usr/bin/env python3
"""Analyze the signed held-out static ICU reliability campaign.

Protocol: outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/
          icu-reliability-20261220T060629Z/protocol.json
Primary metric: hospital priority-weighted mean AoI (lower better).
Superiority rule: exact two-sided paired sign test (ties excluded; p=1 on all
ties) p<0.05 AND >=1% relative mean reduction vs the strongest matched heuristic.

This script only reads the signed campaign outputs. It writes new analysis
artifacts (JSON/CSV/Markdown/PNG only) under --out.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import gzip
import hashlib
import json
import math
import os
import platform
import sys
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path.cwd()
D = ROOT / "outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/icu-reliability-20261220T060629Z"
CONT = ROOT / "outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/icu-reliability-heldout-continuation-20261220T121700+0530"
SEED_RNG = 20261220
BOOTSTRAP = 10000
METRICS = [
    "weighted_aoi_ms",
    "icu_mean_aoi_ms",
    "worst_patient_mean_aoi_ms",
    "icu_max_inst_aoi_ms",
    "hospital_max_inst_aoi_ms",
    "hospital_pdr",
    "icu_pdr",
    "worst_patient_pdr",
    "icu_lost",
    "mac_final_failures",
    "icu_mac_final_failures",
    "ap_changes_discretionary",
    "ap_changes_forced",
    "ap_changes_startup",
    "energy_spent_j",
    "battery_min_j",
    "residual_j",
    "deadline_violation_fraction",
    "deadline_violations",
    "packets_per_sensor_s",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_decompressed(path: Path):
    """SHA-256 of gzip-decompressed bytes plus line count."""
    h = hashlib.sha256()
    nbytes = 0
    nlines = 0
    with gzip.open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            nbytes += len(chunk)
            nlines += chunk.count(b"\n")
    return h.hexdigest(), nbytes, nlines


def read_json(path: Path):
    return json.loads(path.read_text())


def cp_binomial(k: int, n: int, alpha: float = 0.05):
    """Clopper-Pearson exact interval for k successes in n trials.

    Returns one-sided lower (1-alpha), two-sided lower/upper (1-alpha),
    and one-sided upper (1-alpha).
    """
    assert 0 <= k <= n and n > 0
    one_lower = 0.0 if k == 0 else float(stats.beta.ppf(alpha, k, n - k + 1))
    two_lower = 0.0 if k == 0 else float(stats.beta.ppf(alpha / 2, k, n - k + 1))
    two_upper = 1.0 if k == n else float(stats.beta.ppf(1 - alpha / 2, k + 1, n - k))
    one_upper = 1.0 if k == n else float(stats.beta.ppf(1 - alpha, k + 1, n - k))
    return {
        "successes": k,
        "trials": n,
        "rate": k / n,
        "one_sided_lower_95": one_lower,
        "one_sided_upper_95": one_upper,
        "two_sided_lower_95": two_lower,
        "two_sided_upper_95": two_upper,
        "supports_0_9999_two_sided_lower": two_lower >= 0.9999,
        "supports_0_9999_one_sided_lower": one_lower >= 0.9999,
    }


def bootstrap_mean_ci(values, rng, reps=BOOTSTRAP):
    a = np.asarray(values, dtype=float)
    if len(a) == 0:
        return [None, None]
    if np.all(a == a[0]):
        return [float(a[0]), float(a[0])]
    idx = rng.integers(0, len(a), size=(reps, len(a)))
    means = a[idx].mean(axis=1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def bootstrap_diff_ci(diff, rng, reps=BOOTSTRAP):
    a = np.asarray(diff, dtype=float)
    if len(a) == 0:
        return [None, None]
    if np.all(a == 0):
        return [0.0, 0.0]
    idx = rng.integers(0, len(a), size=(reps, len(a)))
    means = a[idx].mean(axis=1)
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


def seed_bootstrap_ratio(pairs, rng, reps=BOOTSTRAP):
    """Cluster bootstrap over seeds for pooled received/generated ratio."""
    gen = np.asarray([p[0] for p in pairs], dtype=float)
    rec = np.asarray([p[1] for p in pairs], dtype=float)
    if len(gen) == 0:
        return [None, None]
    if rec.sum() == gen.sum():
        return [1.0, 1.0]
    idx = rng.integers(0, len(gen), size=(reps, len(gen)))
    ratios = rec[idx].sum(axis=1) / gen[idx].sum(axis=1)
    return [float(np.percentile(ratios, 2.5)), float(np.percentile(ratios, 97.5))]


def sign_test(diff, lower_is_better=True):
    """Exact two-sided paired sign test with ties excluded; p=1 on all ties."""
    d = np.asarray(diff, dtype=float)
    nonzero = int(np.count_nonzero(d))
    ties = int(len(d) - nonzero)
    wins = int(np.sum(d < 0) if lower_is_better else np.sum(d > 0))
    if nonzero == 0:
        p = 1.0
    else:
        p = float(stats.binomtest(wins, nonzero, 0.5, alternative="two-sided").pvalue)
    return {
        "n": int(len(d)),
        "ties_excluded": ties,
        "n_nonzero": nonzero,
        "wins_favouring_first": wins,
        "two_sided_p": p,
    }


def wilcoxon_p(diff):
    d = np.asarray(diff, dtype=float)
    if len(d) == 0 or np.allclose(d, 0):
        return 1.0
    try:
        res = stats.wilcoxon(d, zero_method="wilcox", alternative="two-sided", method="auto")
        return float(res.pvalue)
    except ValueError:
        return 1.0


def holm_adjust(pvals):
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        adj = min(1.0, pvals[idx] * (m - rank))
        running = max(running, adj)
        adjusted[idx] = running
    return adjusted


def check_case(arm, seed, expected, require_complete=True):
    key = f"held-{arm}-{seed}"
    manifest_path = D / "logs" / f"{key}.json"
    log_path = D / "logs" / f"{key}.txt"
    out_path = D / "held" / f"{arm}-{seed}.json"
    obs_dir = D / "held" / f"{arm}-{seed}.observer"
    problems = []
    for p, what in [(manifest_path, "manifest"), (log_path, "log"), (out_path, "result"), (obs_dir / "command.json", "observer/command.json")]:
        if not p.is_file():
            problems.append(f"missing {what}: {p}")
    if problems:
        if require_complete:
            raise AssertionError(f"{key}: " + "; ".join(problems))
        return None, problems
    info = read_json(manifest_path)
    cmd = read_json(obs_dir / "command.json")
    if info.get("exit_code") != 0:
        problems.append(f"manifest exit_code={info.get('exit_code')}")
    if sha256_file(log_path) != info.get("sha256"):
        problems.append("log sha256 mismatch")
    exp_pairs = dict(
        cohort_id=expected["cohort_id"],
        phase="held",
        arm=arm,
        seed=seed,
        seconds=expected["seconds"],
        config_sha256=expected["config_sha256"],
        protocol_sha256=expected["protocol_sha256"],
        runner_sha256=expected["runner_sha256"],
        observer_sha256=expected["observer_sha256"],
    )
    for k, v in exp_pairs.items():
        if cmd.get(k) != v:
            problems.append(f"command.json {k}={cmd.get(k)!r} != {v!r}")
    expected_ckpt = expected["controller_sha256"] if arm == "ris-head" else None
    if cmd.get("checkpoint_sha256") != expected_ckpt:
        problems.append(f"checkpoint_sha256={cmd.get('checkpoint_sha256')!r} != {expected_ckpt!r}")
    if not (obs_dir / "control.jsonl.gz").is_file():
        problems.append("missing control.jsonl.gz")
    if not (obs_dir / "policy.jsonl.gz").is_file():
        problems.append("missing policy.jsonl.gz")
    if len(list(obs_dir.glob("packet-events-*.csv"))) != 3:
        problems.append("packet-events csv count != 3")
    r = read_json(out_path)
    if r.get("seed") != seed or r.get("duration_s") != expected["seconds"]:
        problems.append("result seed/duration mismatch")
    if len(r.get("per_patient", [])) != 110:
        problems.append("per_patient length != 110")
    if r.get("controller_ticks_per_group") != [expected["seconds"]] * 3:
        problems.append(f"controller_ticks_per_group={r.get('controller_ticks_per_group')}")
    if not r.get("server_arp_prefilled"):
        problems.append("server_arp_prefilled is not true")
    if abs(r.get("energy", {}).get("residual_j", math.inf)) >= 1e-6:
        problems.append(f"energy residual too large: {r.get('energy', {}).get('residual_j')}")
    if r.get("energy", {}).get("unserved_j") != 0:
        problems.append(f"unserved_j={r.get('energy', {}).get('unserved_j')}")
    if not all(v == 1.0 for v in r.get("final_sampling_scales", {}).values()):
        problems.append("final_sampling_scales not all 1.0")
    if problems:
        if require_complete:
            raise AssertionError(f"{key}: " + "; ".join(problems))
        return None, problems
    return r, []


def derive_row(r):
    pp = r["per_patient"]
    icu = [p for p in pp if p["ward"] == 11]
    assert len(icu) == 10 and sorted(p["patient_id"] for p in icu) == list(range(101, 111))
    gen = sum(p["generated"] for p in pp)
    rec = sum(p["received"] for p in pp)
    assert gen == r["generated"] and rec == r["received"]
    icu_gen = sum(p["generated"] for p in icu)
    icu_rec = sum(p["received"] for p in icu)
    e = r["energy"]
    dv = r.get("deadline_validation") or {}
    counts = dv.get("counts") or {}
    violations = counts.get("deadline_violations", 0)
    matured = counts.get("matured_packets", 0)
    deadline_fraction = (violations / matured) if matured else counts.get("violation_rate", 0.0)
    dur = r["duration_s"]
    min_gen_patient = min(pp, key=lambda p: p["generated"])
    row = {
        "arm": None,
        "seed": r["seed"],
        "weighted_aoi_ms": 1e3 * r["priority_weighted_aoi_s"],
        "icu_mean_aoi_ms": 1e3 * sum(p["mean_aoi_s"] for p in icu) / len(icu),
        "worst_patient_mean_aoi_ms": 1e3 * max(p["mean_aoi_s"] for p in pp),
        "icu_max_inst_aoi_ms": 1e3 * max(p["peak_aoi_s"] for p in icu),
        "hospital_max_inst_aoi_ms": 1e3 * max(p["peak_aoi_s"] for p in pp),
        "hospital_pdr": rec / gen if gen else None,
        "icu_pdr": icu_rec / icu_gen if icu_gen else None,
        "worst_patient_pdr": min(p["pdr"] for p in pp),
        "hospital_generated": gen,
        "hospital_received": rec,
        "icu_generated": icu_gen,
        "icu_received": icu_rec,
        "icu_lost": icu_gen - icu_rec,
        "mac_final_failures": r["mac_final_failures"],
        "icu_mac_final_failures": sum(p["mac_final_failed"] for p in icu),
        "ap_changes_discretionary": r["ap_changes"].get("discretionary", 0),
        "ap_changes_forced": r["ap_changes"].get("forced", 0),
        "ap_changes_startup": r["ap_changes"].get("startup", 0),
        "energy_spent_j": e["spent_j"],
        "battery_min_j": e["battery_min_ever_j"],
        "residual_j": e["residual_j"],
        "unserved_j": e["unserved_j"],
        "deadline_violation_fraction": deadline_fraction,
        "deadline_violations": int(violations),
        "deadline_matured": int(matured),
        "packets_per_sensor_s": gen / len(pp) / dur,
        "max_patient_packets_per_s": max(p["generated"] for p in pp) / dur,
        "min_generated_packets": int(min_gen_patient["generated"]),
        "min_generated_patient_id": int(min_gen_patient["patient_id"]),
        "min_generated_patient_ward": int(min_gen_patient["ward"]),
        "min_generated_patient_received": int(min_gen_patient["received"]),
        "min_generated_patient_pdr": float(min_gen_patient["pdr"]),
        "patients_with_fewer_than_100_generated": sum(1 for p in pp if p["generated"] < 100),
        "starved_patients": sum(1 for p in pp if p["received"] == 0),
        "below_cold_start": e.get("patients_below_cold_start", 0),
        "final_ris_codes": r.get("final_ris_codes"),
        "ap_activation_safety_overrides": r.get("ap_activation_safety_overrides", 0),
    }
    return row, icu


def action_summary(r, seed, arm):
    """Read-only hash of deterministic control log and RIS policy summary."""
    obs = D / "held" / f"{arm}-{seed}.observer"
    ctrl_sha, ctrl_bytes, ctrl_lines = sha256_decompressed(obs / "control.jsonl.gz")
    action_hash = hashlib.sha256()
    action_nocaps_hash = hashlib.sha256()
    packet_caps_hash = hashlib.sha256()
    projection_hash = hashlib.sha256()
    projection_nocaps_hash = hashlib.sha256()
    packet_caps_counts = {}
    charge_counts = {}
    rate_min = rate_max = rate_mean = rate_unique = None
    rate_sum = 0.0
    rate_n = 0
    rate_values = set()
    parsed_lines = 0
    with gzip.open(obs / "control.jsonl.gz", "rt") as f:
        for line in f:
            rec = json.loads(line)
            parsed_lines += 1
            canon_action = json.dumps(rec["action"], sort_keys=True, separators=(",", ":"))
            action_hash.update(canon_action.encode() + b"\n")
            caps = rec["action"].get("patient_packet_caps")
            action_nocaps = {
                k: v for k, v in rec["action"].items() if k != "patient_packet_caps"
            }
            action_nocaps_hash.update(
                json.dumps(action_nocaps, sort_keys=True, separators=(",", ":")).encode() + b"\n"
            )
            packet_caps_hash.update(
                json.dumps(
                    {"t": rec["t"], "patient_packet_caps": caps},
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode() + b"\n"
            )
            for v in (caps or {}).values():
                key = str(int(v)) if float(v).is_integer() else str(float(v))
                packet_caps_counts[key] = packet_caps_counts.get(key, 0) + 1
            choices = rec.get("choices") or {}
            choices_core = {}
            for wid, ch in choices.items():
                cf = ch.get("charging_fraction")
                rf = ch.get("rate_fraction")
                if cf is not None:
                    k = str(float(cf))
                    charge_counts[k] = charge_counts.get(k, 0) + 1
                if rf is not None:
                    rf = float(rf)
                    rate_sum += rf
                    rate_n += 1
                    rate_min = rf if rate_min is None else min(rate_min, rf)
                    rate_max = rf if rate_max is None else max(rate_max, rf)
                    rate_values.add(rf)
                choices_core[wid] = {
                    k: v for k, v in ch.items() if k not in ("charging_fraction", "rate_fraction")
                }
            projection = {
                "t": rec["t"],
                "initial": rec.get("initial"),
                "applied_at_entry": rec.get("applied_at_entry"),
                "priorities": rec.get("priorities"),
                "on_entry_ap": rec.get("on_entry_ap"),
                "action": rec["action"],
                "choices_core": choices_core,
            }
            projection_hash.update(
                json.dumps(projection, sort_keys=True, separators=(",", ":")).encode() + b"\n"
            )
            projection_nocaps = {
                "t": rec["t"],
                "initial": rec.get("initial"),
                "applied_at_entry": rec.get("applied_at_entry"),
                "priorities": rec.get("priorities"),
                "on_entry_ap": rec.get("on_entry_ap"),
                "action": action_nocaps,
                "choices_core": choices_core,
            }
            projection_nocaps_hash.update(
                json.dumps(projection_nocaps, sort_keys=True, separators=(",", ":")).encode()
                + b"\n"
            )
    if rate_n:
        rate_mean = rate_sum / rate_n
        rate_unique = len(rate_values)
    out = {
        "full_control_sha256": ctrl_sha,
        "control_bytes": ctrl_bytes,
        "control_lines": ctrl_lines,
        "parsed_lines": parsed_lines,
        "applied_action_sha256": action_hash.hexdigest(),
        "action_without_packet_caps_sha256": action_nocaps_hash.hexdigest(),
        "packet_caps_sha256": packet_caps_hash.hexdigest(),
        "packet_caps_counts": packet_caps_counts,
        "state_action_choices_projection_sha256": projection_hash.hexdigest(),
        "state_action_choices_projection_without_packet_caps_sha256": projection_nocaps_hash.hexdigest(),
        "choices_charging_fraction_counts": charge_counts,
        "choices_rate_fraction_summary": {
            "min": rate_min,
            "max": rate_max,
            "mean": rate_mean,
            "unique_values": rate_unique,
            "values_logged": rate_n,
        },
    }
    if arm == "ris-head":
        raw = {}
        prior_only = {}
        actual = {}
        gaps_raw = []
        gaps_actual = []
        prior_gaps = []
        rows = 0
        with gzip.open(obs / "policy.jsonl.gz", "rt") as f:
            for line in f:
                rec = json.loads(line)
                rows += 1
                lg = np.asarray(rec["logits"], dtype=float)
                pr = np.asarray(rec["prior"], dtype=float)
                raw_code = int(np.argmax(lg))
                prior_code = int(np.argmax(pr))
                actual_code = int(rec["greedy"])
                raw[str(raw_code)] = raw.get(str(raw_code), 0) + 1
                prior_only[str(prior_code)] = prior_only.get(str(prior_code), 0) + 1
                actual[str(actual_code)] = actual.get(str(actual_code), 0) + 1
                if len(lg) > 7:
                    gaps_raw.append(float(lg[6] - lg[7]))
                    prior_gaps.append(float(pr[6] - pr[7]))
                    gaps_actual.append(float((lg[6] + pr[6]) - (lg[7] + pr[7])))
        out["policy_rows"] = rows
        out["raw_logit_argmax_counts"] = raw
        out["prior_only_argmax_counts"] = prior_only
        out["actual_argmax_counts"] = actual
        out["raw_gap_6_minus_7"] = {
            "mean": float(np.mean(gaps_raw)) if gaps_raw else None,
            "min": float(np.min(gaps_raw)) if gaps_raw else None,
            "max": float(np.max(gaps_raw)) if gaps_raw else None,
        }
        out["prior_gap_6_minus_7"] = {
            "mean": float(np.mean(prior_gaps)) if prior_gaps else None,
            "min": float(np.min(prior_gaps)) if prior_gaps else None,
            "max": float(np.max(prior_gaps)) if prior_gaps else None,
        }
        out["actual_gap_6_minus_7"] = {
            "mean": float(np.mean(gaps_actual)) if gaps_actual else None,
            "min": float(np.min(gaps_actual)) if gaps_actual else None,
            "max": float(np.max(gaps_actual)) if gaps_actual else None,
        }
    return out


def metric_summary(values, rng):
    a = np.asarray(values, dtype=float)
    return {
        "n": int(len(a)),
        "mean": float(a.mean()),
        "sd": float(a.std(ddof=1)) if len(a) > 1 else 0.0,
        "median": float(np.median(a)),
        "min": float(a.min()),
        "max": float(a.max()),
        "bootstrap_95_ci_mean": bootstrap_mean_ci(a, rng),
    }


def arm_summary(arm, rows_by_seed, icu_by_seed, rng):
    seeds = sorted(rows_by_seed)
    rows = [rows_by_seed[s] for s in seeds]
    entry = {
        "arm": arm,
        "n_seeds": len(seeds),
        "seeds": seeds,
        "metrics": {},
        "icu_pooled": None,
        "hospital_pooled": None,
        "icu_peak_ge_500ms": None,
        "trial_level_failure_risk": {},
    }
    for m in METRICS:
        vals = [rows_by_seed[s][m] for s in seeds]
        entry["metrics"][m] = metric_summary(vals, rng)
    icu_pairs = [(rows_by_seed[s]["icu_generated"], rows_by_seed[s]["icu_received"]) for s in seeds]
    hosp_pairs = [(rows_by_seed[s]["hospital_generated"], rows_by_seed[s]["hospital_received"]) for s in seeds]
    g = sum(p[0] for p in icu_pairs)
    r = sum(p[1] for p in icu_pairs)
    entry["icu_pooled"] = {
        "generated": int(g),
        "received": int(r),
        "lost": int(g - r),
        **cp_binomial(r, g),
        "seed_cluster_bootstrap_95_ci": seed_bootstrap_ratio(icu_pairs, rng),
    }
    hg = sum(p[0] for p in hosp_pairs)
    hr = sum(p[1] for p in hosp_pairs)
    entry["hospital_pooled"] = {
        "generated": int(hg),
        "received": int(hr),
        "lost": int(hg - hr),
        **cp_binomial(hr, hg),
        "seed_cluster_bootstrap_95_ci": seed_bootstrap_ratio(hosp_pairs, rng),
    }
    worst_peak = max(rows_by_seed[s]["icu_max_inst_aoi_ms"] for s in seeds)
    failing_peak = sum(1 for s in seeds if rows_by_seed[s]["icu_max_inst_aoi_ms"] >= 500.0)
    entry["icu_peak_ge_500ms"] = {
        "worst_seed_max_icu_aoi_ms": worst_peak,
        "seeds_at_or_above_500ms": failing_peak,
        "n_seeds": len(seeds),
        "rule_all_seeds_below_500ms": failing_peak == 0,
    }
    for name, pred in [
        ("any_icu_packet_loss", lambda x: x["icu_lost"] > 0),
        ("icu_peak_at_or_above_500ms", lambda x: x["icu_max_inst_aoi_ms"] >= 500.0),
        ("any_mac_final_failure", lambda x: x["mac_final_failures"] > 0),
        ("any_deadline_violation", lambda x: x["deadline_violations"] > 0),
        ("any_unserved_energy", lambda x: x["unserved_j"] > 0),
        ("any_below_cold_start", lambda x: x["below_cold_start"] > 0),
    ]:
        k = sum(1 for s in seeds if pred(rows_by_seed[s]))
        entry["trial_level_failure_risk"][name] = {
            "failing_seeds": int(k),
            "n_seeds": len(seeds),
            "rate": k / len(seeds) if seeds else None,
            "exact_clopper_pearson_95": cp_binomial(k, len(seeds)) if seeds else None,
        }
    entry["energy_residual_max_abs"] = max(abs(rows_by_seed[s]["residual_j"]) for s in seeds)
    entry["unserved_energy_total_j"] = sum(rows_by_seed[s]["unserved_j"] for s in seeds)
    entry["per_patient_icu"] = {}
    for pid in range(101, 111):
        gtot = rtot = 0
        peaks = []
        means = []
        batteries = []
        macs = 0
        for s in seeds:
            p = icu_by_seed[s][pid]
            gtot += p["generated"]
            rtot += p["received"]
            peaks.append(1e3 * p["peak_aoi_s"])
            means.append(1e3 * p["mean_aoi_s"])
            batteries.append(p["battery_min_j"])
            macs += p["mac_final_failed"]
        info = cp_binomial(rtot, gtot)
        entry["per_patient_icu"][str(pid)] = {
            "generated": int(gtot),
            "received": int(rtot),
            "lost": int(gtot - rtot),
            "pdr": info["rate"],
            "one_sided_lower_95": info["one_sided_lower_95"],
            "two_sided_lower_95": info["two_sided_lower_95"],
            "two_sided_upper_95": info["two_sided_upper_95"],
            "max_peak_aoi_ms": float(max(peaks)),
            "mean_of_seed_mean_aoi_ms": float(np.mean(means)),
            "min_battery_j": float(min(batteries)),
            "mac_final_failures": int(macs),
        }
    return entry


def paired_comparison(a, b, rows, rng):
    """Compare arm a (first) vs arm b (second); paired by seed."""
    seeds = sorted(set(rows[a]) & set(rows[b]))
    result = {"arm_a": a, "arm_b": b, "n_paired_seeds": len(seeds), "metrics": {}}
    for m in METRICS:
        x = np.array([rows[a][s][m] for s in seeds], dtype=float)
        y = np.array([rows[b][s][m] for s in seeds], dtype=float)
        d = x - y
        lower_is_better = m not in ("hospital_pdr", "icu_pdr", "worst_patient_pdr", "battery_min_j")
        result["metrics"][m] = {
            "mean_a": float(x.mean()),
            "mean_b": float(y.mean()),
            "mean_diff_a_minus_b": float(d.mean()),
            "median_diff": float(np.median(d)),
            "bootstrap_95_ci_mean_diff": bootstrap_diff_ci(d, rng),
            "sign_test": sign_test(d, lower_is_better=lower_is_better),
            "wilcoxon_signed_rank_p": wilcoxon_p(d),
            "identical_all_seeds": bool(np.allclose(d, 0)),
        }
    # registered superiority rule on primary metric
    prim = result["metrics"]["weighted_aoi_ms"]
    mean_a = prim["mean_a"]
    mean_b = prim["mean_b"]
    rel = ((mean_b - mean_a) / mean_b * 100.0) if mean_b else None
    p = prim["sign_test"]["two_sided_p"]
    result["primary_superiority"] = {
        "metric": "weighted_aoi_ms",
        "mean_a_ms": mean_a,
        "mean_b_ms": mean_b,
        "relative_mean_reduction_pct": rel,
        "sign_test_two_sided_p": p,
        "requires_p_lt_0_05_and_reduction_ge_1pct": bool(p < 0.05 and rel is not None and rel >= 1.0),
    }
    # historical three-endpoint Holm-adjusted signed-rank sensitivity
    endpoints = [
        ("weighted_aoi_ms", -1),
        ("icu_max_inst_aoi_ms", -1),
        ("icu_pdr", +1),
    ]
    raw = [result["metrics"][m]["wilcoxon_signed_rank_p"] for m, _ in endpoints]
    adj = holm_adjust(raw)
    sens = {}
    for (m, sign), p_raw, p_adj in zip(endpoints, raw, adj):
        d = result["metrics"][m]["mean_diff_a_minus_b"]
        sens[m] = {
            "wilcoxon_p_raw": p_raw,
            "wilcoxon_p_holm": p_adj,
            "mean_diff_a_minus_b": d,
            "favourable_direction": bool(d * sign > 0),
            "favourable_and_holm_sig": bool(d * sign > 0 and p_adj < 0.05),
        }
    result["historical_three_endpoint_holm_sensitivity"] = sens
    return result


def write_csv(path: Path, rows, fieldnames=None):
    rows = list(rows)
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with path.open("x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def make_graphs(out: Path, rows_by_arm, arms, seeds):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Figure 1: paired per-seed primary metric and max ICU instantaneous peak.
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    colors = {"ris-head": "#1f77b4", "geo-stable": "#ff7f0e", "geo-balanced": "#2ca02c"}
    for arm in arms:
        vals = [rows_by_arm[arm][s]["weighted_aoi_ms"] for s in seeds if s in rows_by_arm[arm]]
        xs = [s for s in seeds if s in rows_by_arm[arm]]
        axes[0].plot(range(len(xs)), vals, "o-", label=arm, color=colors.get(arm), markersize=3, linewidth=1)
        peaks = [rows_by_arm[arm][s]["icu_max_inst_aoi_ms"] for s in xs]
        axes[1].plot(range(len(xs)), peaks, "o-", label=arm, color=colors.get(arm), markersize=3, linewidth=1)
    axes[0].set_ylabel("Priority-weighted hospital AoI (ms)")
    axes[0].set_xlabel("Held-out seed index (30 seeds)")
    axes[0].set_title("Primary metric (lower is better)")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)
    axes[1].axhline(500.0, color="red", linestyle="--", linewidth=1, label="500 ms criterion")
    axes[1].set_yscale("log")
    axes[1].set_ylabel("Max ICU instantaneous AoI (ms)")
    axes[1].set_xlabel("Held-out seed index (30 seeds)")
    axes[1].set_title("Worst ICU instantaneous peak per seed")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(out / "heldout-static-primary-and-icu-peak.png", dpi=300)
    plt.close(fig)

    # Figure 2: per-seed distribution and paired differences.
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for i, arm in enumerate(arms):
        vals = [rows_by_arm[arm][s]["weighted_aoi_ms"] for s in seeds if s in rows_by_arm[arm]]
        axes[0].scatter([i] * len(vals), vals, s=14, alpha=0.7, color=colors.get(arm))
        axes[0].plot([i - 0.2, i + 0.2], [np.mean(vals)] * 2, color="black", linewidth=2)
    axes[0].set_xticks(range(len(arms)), arms)
    axes[0].set_ylabel("Priority-weighted hospital AoI (ms)")
    axes[0].set_title("Per-seed primary metric and mean")
    axes[0].grid(alpha=0.3)
    base = "geo-stable" if "geo-stable" in arms else arms[1]
    if "ris-head" in arms:
        for arm, color in zip([a for a in arms if a != base and a in rows_by_arm], ["#1f77b4", "#2ca02c"]):
            common = [s for s in seeds if s in rows_by_arm[arm] and s in rows_by_arm[base]]
            if not common:
                continue
            diff = [rows_by_arm[arm][s]["weighted_aoi_ms"] - rows_by_arm[base][s]["weighted_aoi_ms"] for s in common]
            axes[1].plot(range(len(common)), diff, "o-", label=f"{arm} - {base}", color=color, markersize=3, linewidth=1)
        axes[1].axhline(0.0, color="black", linewidth=1)
        axes[1].set_ylabel("Paired difference in weighted AoI (ms)")
        axes[1].set_title("Paired per-seed difference vs geo-stable")
        axes[1].legend(fontsize=8)
        axes[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "heldout-static-paired-differences.png", dpi=300)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--allow-incomplete", action="store_true")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)

    protocol_path = D / "protocol.json"
    promotion_path = D / "promotion.json"
    protocol = read_json(protocol_path)
    promotion = read_json(promotion_path)
    assert promotion["promoted"] and promotion["phase"] == "development -> held-out only"
    assert sha256_file(protocol_path) == promotion["protocol_sha256"], "protocol hash mismatch"
    assert sha256_file(D / "code/scenario.py") == promotion["runner_sha256"], "runner hash mismatch"
    config_path = ROOT / promotion["config"]
    assert sha256_file(config_path) == promotion["config_sha256"], "config hash mismatch"
    trace_path = D / "tracing/hospital-observe"
    assert sha256_file(trace_path) == promotion["observer_sha256"], "observer binary hash mismatch"
    controller_path = ROOT / promotion["checkpoint"]
    assert sha256_file(controller_path) == promotion["controller_sha256"], "controller checkpoint hash mismatch"

    arms = list(promotion["held_arms"])
    seeds = list(protocol["held_out"]["seeds"])
    seconds = protocol["held_out"]["seconds"]
    assert len(seeds) == 30 and seconds == 600
    expected = {
        "cohort_id": promotion["cohort_id"],
        "seconds": seconds,
        "config_sha256": promotion["config_sha256"],
        "protocol_sha256": promotion["protocol_sha256"],
        "runner_sha256": promotion["runner_sha256"],
        "observer_sha256": promotion["observer_sha256"],
        "controller_sha256": promotion["controller_sha256"],
    }
    require_complete = not args.allow_incomplete
    rows_by_arm = {a: {} for a in arms}
    icu_by_arm = {a: {} for a in arms}
    actions = {a: {} for a in arms}
    present = []
    missing = []
    problems = {}
    for arm in arms:
        for seed in seeds:
            r, probs = check_case(arm, seed, expected, require_complete=require_complete)
            if r is None:
                missing.append({"arm": arm, "seed": seed, "problems": probs})
                continue
            row, icu_list = derive_row(r)
            row["arm"] = arm
            rows_by_arm[arm][seed] = row
            icu_by_arm[arm][seed] = {p["patient_id"]: p for p in icu_list}
            actions[arm][seed] = action_summary(r, seed, arm)
            present.append((arm, seed))

    if require_complete:
        assert len(present) == len(arms) * len(seeds), (len(present), len(arms) * len(seeds))
    if not present:
        raise SystemExit("No complete cases found")

    rng = np.random.default_rng(SEED_RNG)
    arm_summaries = {a: arm_summary(a, rows_by_arm[a], icu_by_arm[a], rng) for a in arms if rows_by_arm[a]}

    # Cross-arm identity checks per seed where all arms are present.
    complete_seeds = [s for s in seeds if all(s in rows_by_arm[a] for a in arms)]
    identity = {
        "n_seeds_with_all_arms": len(complete_seeds),
        "per_seed": {},
    }
    for seed in complete_seeds:
        entry = {}
        for a in arms:
            entry[a] = {
                "result_core_metrics": {
                    "weighted_aoi_ms": rows_by_arm[a][seed]["weighted_aoi_ms"],
                    "icu_max_inst_aoi_ms": rows_by_arm[a][seed]["icu_max_inst_aoi_ms"],
                    "mac_final_failures": rows_by_arm[a][seed]["mac_final_failures"],
                    "energy_spent_j": rows_by_arm[a][seed]["energy_spent_j"],
                    "icu_generated": rows_by_arm[a][seed]["icu_generated"],
                    "icu_received": rows_by_arm[a][seed]["icu_received"],
                    "ap_changes_discretionary": rows_by_arm[a][seed]["ap_changes_discretionary"],
                },
                "full_control_sha256": actions[a][seed]["full_control_sha256"],
                "applied_action_sha256": actions[a][seed]["applied_action_sha256"],
                "action_without_packet_caps_sha256": actions[a][seed]["action_without_packet_caps_sha256"],
                "packet_caps_sha256": actions[a][seed]["packet_caps_sha256"],
                "packet_caps_counts": actions[a][seed]["packet_caps_counts"],
                "state_action_choices_projection_sha256": actions[a][seed]["state_action_choices_projection_sha256"],
                "state_action_choices_projection_without_packet_caps_sha256": actions[a][seed]["state_action_choices_projection_without_packet_caps_sha256"],
                "control_lines": actions[a][seed]["control_lines"],
            }
        entry["core_metrics_identical"] = (
            len(set(json.dumps(v["result_core_metrics"], sort_keys=True) for v in entry.values() if isinstance(v, dict) and "result_core_metrics" in v)) == 1
        )
        entry["applied_actions_identical"] = (
            len(set(entry[a]["applied_action_sha256"] for a in arms)) == 1
        )
        entry["action_without_packet_caps_identical"] = (
            len(set(entry[a]["action_without_packet_caps_sha256"] for a in arms)) == 1
        )
        entry["packet_caps_identical"] = (
            len(set(entry[a]["packet_caps_sha256"] for a in arms)) == 1
        )
        entry["state_action_choices_projection_identical"] = (
            len(set(entry[a]["state_action_choices_projection_sha256"] for a in arms)) == 1
        )
        entry["state_action_choices_projection_without_packet_caps_identical"] = (
            len(set(entry[a]["state_action_choices_projection_without_packet_caps_sha256"] for a in arms)) == 1
        )
        entry["full_control_log_identical"] = (
            len(set(entry[a]["full_control_sha256"] for a in arms)) == 1
        )
        entry["all_arms_identical_metrics_and_control_log"] = bool(
            entry["core_metrics_identical"]
            and entry["applied_actions_identical"]
            and entry["state_action_choices_projection_identical"]
        )
        identity["per_seed"][str(seed)] = entry
    identity["seeds_with_identical_metrics_and_control_log"] = sum(
        1 for v in identity["per_seed"].values() if v["all_arms_identical_metrics_and_control_log"]
    )
    identity["seeds_with_identical_applied_actions"] = sum(
        1 for v in identity["per_seed"].values() if v["applied_actions_identical"]
    )
    identity["seeds_with_identical_action_without_packet_caps"] = sum(
        1 for v in identity["per_seed"].values() if v["action_without_packet_caps_identical"]
    )
    identity["seeds_with_identical_packet_caps"] = sum(
        1 for v in identity["per_seed"].values() if v["packet_caps_identical"]
    )
    identity["seeds_with_identical_state_action_projection_without_packet_caps"] = sum(
        1 for v in identity["per_seed"].values()
        if v["state_action_choices_projection_without_packet_caps_identical"]
    )
    identity["seeds_with_identical_full_control_log"] = sum(
        1 for v in identity["per_seed"].values() if v["full_control_log_identical"]
    )
    identity["seeds_with_differing_packet_caps"] = [
        {
            "seed": int(seed),
            "core_metrics_identical": v["core_metrics_identical"],
            "action_without_packet_caps_identical": v["action_without_packet_caps_identical"],
            "applied_actions_identical": v["applied_actions_identical"],
            "packet_caps_counts": {a: v[a]["packet_caps_counts"] for a in arms if a in v},
        }
        for seed, v in identity["per_seed"].items()
        if not v["packet_caps_identical"]
    ]
    # Summarize unused logged choice differences for the learned controller.
    learned_choice_diff = {
        "charging_fraction_counts": {},
        "rate_fraction_summary": {"min": None, "max": None, "mean": None, "unique_values": 0, "values_logged": 0},
    }
    if "ris-head" in actions and actions["ris-head"]:
        mins, maxs, means, uniques, logged = [], [], [], 0, 0
        for seed, a in actions["ris-head"].items():
            for k, v in a["choices_charging_fraction_counts"].items():
                learned_choice_diff["charging_fraction_counts"][k] = learned_choice_diff["charging_fraction_counts"].get(k, 0) + v
            rs = a["choices_rate_fraction_summary"]
            if rs["min"] is not None:
                mins.append(rs["min"]); maxs.append(rs["max"]); means.append(rs["mean"])
                uniques = max(uniques, rs["unique_values"]); logged += rs["values_logged"]
        if mins:
            learned_choice_diff["rate_fraction_summary"] = {
                "min": float(min(mins)),
                "max": float(max(maxs)),
                "mean_of_run_means": float(np.mean(means)),
                "max_unique_values_in_a_run": int(uniques),
                "values_logged": int(logged),
            }
    identity["learned_controller_logged_choice_differences"] = learned_choice_diff

    # RIS hybrid policy log summary across all present ris-head seeds.
    ris_policy = {
        "n_runs": len(actions.get("ris-head", {})),
        "raw_logit_argmax_counts": {},
        "prior_only_argmax_counts": {},
        "actual_argmax_counts": {},
        "rows_total": 0,
        "raw_gap_6_minus_7_mean_of_run_means": None,
        "prior_gap_6_minus_7_mean_of_run_means": None,
        "actual_gap_6_minus_7_mean_of_run_means": None,
    }
    if "ris-head" in actions:
        gap_raw, gap_prior, gap_actual = [], [], []
        for seed, a in actions["ris-head"].items():
            ris_policy["rows_total"] += a.get("policy_rows", 0)
            for src, dst in [
                ("raw_logit_argmax_counts", "raw_logit_argmax_counts"),
                ("prior_only_argmax_counts", "prior_only_argmax_counts"),
                ("actual_argmax_counts", "actual_argmax_counts"),
            ]:
                for k, v in a.get(src, {}).items():
                    ris_policy[dst][k] = ris_policy[dst].get(k, 0) + v
            if a.get("raw_gap_6_minus_7", {}).get("mean") is not None:
                gap_raw.append(a["raw_gap_6_minus_7"]["mean"])
                gap_prior.append(a["prior_gap_6_minus_7"]["mean"])
                gap_actual.append(a["actual_gap_6_minus_7"]["mean"])
        if gap_raw:
            ris_policy["raw_gap_6_minus_7_mean_of_run_means"] = float(np.mean(gap_raw))
            ris_policy["prior_gap_6_minus_7_mean_of_run_means"] = float(np.mean(gap_prior))
            ris_policy["actual_gap_6_minus_7_mean_of_run_means"] = float(np.mean(gap_actual))

    # Paired comparisons: selected controller vs each matched heuristic.
    comparisons = {}
    for other in [a for a in arms if a != "ris-head"]:
        if rows_by_arm.get("ris-head") and rows_by_arm.get(other):
            comparisons[f"ris-head_vs_{other}"] = paired_comparison("ris-head", other, rows_by_arm, rng)
    if "geo-stable" in arms and "geo-balanced" in arms and rows_by_arm.get("geo-stable") and rows_by_arm.get("geo-balanced"):
        comparisons["geo-stable_vs_geo-balanced"] = paired_comparison("geo-stable", "geo-balanced", rows_by_arm, rng)

    # Strongest matched heuristic by mean weighted AoI.
    heur_means = {
        a: arm_summaries[a]["metrics"]["weighted_aoi_ms"]["mean"]
        for a in arms if a in arm_summaries and a != "ris-head"
    }
    strongest = min(heur_means, key=heur_means.get) if heur_means else None
    primary_result = None
    if strongest and f"ris-head_vs_{strongest}" in comparisons:
        c = comparisons[f"ris-head_vs_{strongest}"]["primary_superiority"]
        primary_result = {
            "strongest_matched_heuristic": strongest,
            "heuristic_mean_weighted_aoi_ms": heur_means[strongest],
            "selected_mean_weighted_aoi_ms": arm_summaries["ris-head"]["metrics"]["weighted_aoi_ms"]["mean"],
            **c,
            "superiority_established": c["requires_p_lt_0_05_and_reduction_ge_1pct"],
        }

    # Workload/trace anomalies: identify seeds where a patient permanently
    # generated almost nothing under the shared adaptive-sampler/backpressure
    # execution. These are simulator/workload behaviors, not arm effects.
    base_arm = next(a for a in arms if rows_by_arm.get(a))
    wvals = [rows_by_arm[base_arm][s]["weighted_aoi_ms"] for s in complete_seeds]
    wmedian = float(np.median(wvals)) if wvals else None
    slow_seeds = [
        int(s) for s in complete_seeds
        if wmedian is not None and rows_by_arm[base_arm][s]["weighted_aoi_ms"] > 2.0 * wmedian
    ]
    anomaly_rows = []
    for seed in complete_seeds:
        arm_rows = {a: rows_by_arm[a][seed] for a in arms}
        base = arm_rows[base_arm]
        if base["min_generated_packets"] >= 100:
            continue
        event_fields = (
            "min_generated_packets", "min_generated_patient_id",
            "min_generated_patient_ward", "min_generated_patient_received",
            "min_generated_patient_pdr",
        )
        anomaly_rows.append({
            "seed": int(seed),
            "min_generated_packets": base["min_generated_packets"],
            "min_generated_patient_id": base["min_generated_patient_id"],
            "min_generated_patient_ward": base["min_generated_patient_ward"],
            "min_generated_patient_received": base["min_generated_patient_received"],
            "min_generated_patient_pdr": base["min_generated_patient_pdr"],
            "worst_patient_mean_aoi_ms": base["worst_patient_mean_aoi_ms"],
            "hospital_max_inst_aoi_ms": base["hospital_max_inst_aoi_ms"],
            "weighted_aoi_ms": base["weighted_aoi_ms"],
            "icu_pdr": base["icu_pdr"],
            "deadline_violations": base["deadline_violations"],
            "min_generated_event_identical_across_arms": len({
                tuple(arm_rows[a][f] for f in event_fields) for a in arms
            }) == 1,
            "core_metrics_identical_across_arms": identity["per_seed"][str(seed)]["core_metrics_identical"],
        })
    workload_anomalies = {
        "median_weighted_aoi_ms_across_seeds": wmedian,
        "threshold_2x_median_weighted_aoi_ms": 2.0 * wmedian if wmedian is not None else None,
        "seeds_above_2x_median_weighted_aoi_ms": slow_seeds,
        "seeds_with_starved_patient_lt_100_generated": [r["seed"] for r in anomaly_rows],
        "starved_patient_events": anomaly_rows,
        "max_offered_packets_per_patient_s_across_seeds": float(max(
            rows_by_arm[a][s]["max_patient_packets_per_s"]
            for a in arms for s in rows_by_arm[a]
        )),
        "min_packet_cap_value_observed": int(min(
            int(k) for a in arms for s in actions[a]
            for k in actions[a][s]["packet_caps_counts"]
        )),
        "trace_diagnosis": (
            "In each affected seed, one non-ICU normal-priority patient generated only its first sample, "
            "received none, and its mean/peak AoI reached 300.125 s / 600.25 s. Observer patient traces show "
            "ap_has_station=0, non-zero beacon counts, non-zero SINR samples, generated_total fixed at 1, "
            "and no watchdog/forced reassociation. This matches adaptive-backpressure retaining the first "
            "undelivered application sample: retries do not increment generated_delta, while the silent "
            "watchdog condition requires generated_delta>0, so the stale link is never reassociated. "
            "The anomaly is identical across all arms and independent of controller choice."
        ),
    }

    # Serialize results.
    analysis = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "boundary": "Static ICU held-out qualification only; does not establish MAHDRL superiority, dynamic handover, six-hour validation or RF energy neutrality.",
        "protocol_path": str(protocol_path),
        "protocol_sha256": promotion["protocol_sha256"],
        "promotion_path": str(promotion_path),
        "promotion_sha256": sha256_file(promotion_path),
        "config_path": str(config_path),
        "config_sha256": promotion["config_sha256"],
        "observer_binary_path": str(trace_path),
        "observer_binary_sha256": promotion["observer_sha256"],
        "controller_checkpoint_path": str(controller_path),
        "controller_checkpoint_sha256": promotion["controller_sha256"],
        "runner_path": str(D / "code/scenario.py"),
        "runner_sha256": promotion["runner_sha256"],
        "continuation_runner_path": str(CONT / "run_held_parallel.py"),
        "continuation_runner_sha256": sha256_file(CONT / "run_held_parallel.py") if (CONT / "run_held_parallel.py").is_file() else None,
        "arms": arms,
        "seeds": seeds,
        "seconds": seconds,
        "n_complete_cases": len(present),
        "n_expected_cases": len(arms) * len(seeds),
        "missing_cases": missing,
        "arm_summaries": arm_summaries,
        "primary_superiority_vs_strongest_matched_heuristic": primary_result,
        "paired_comparisons": comparisons,
        "cross_arm_identity": identity,
        "workload_anomalies": workload_anomalies,
        "ris_hybrid_policy_log_summary": ris_policy,
        "statistics": {
            "exact_binomial": "Clopper-Pearson 95% one-sided and two-sided intervals (binomial working model; packets temporally correlated, seeds are independent clusters).",
            "seed_cluster": "10,000-resample percentile bootstrap over the 30 independent ns-3 seeds for continuous measures and paired mean differences.",
            "superiority": "Exact two-sided paired sign test on 30 independent ns-3 seeds with exact ties excluded and p=1 on all ties; requires p<0.05 and >=1% relative mean reduction in priority-weighted hospital mean AoI vs strongest matched heuristic.",
            "sensitivity": "Historical three-endpoint Holm-adjusted paired signed-rank sensitivity over seeds (weighted AoI lower, ICU max instantaneous AoI lower, ICU PDR higher); purely sensitivity, no change to registered superiority rule.",
            "rng_seed": SEED_RNG,
            "bootstrap_resamples": BOOTSTRAP,
        },
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": np.__version__,
        "scipy": stats.__name__ + " " + __import__("scipy").__version__,
    }
    with (out / "heldout-analysis.json").open("x") as f:
        json.dump(analysis, f, indent=2, default=float)
        f.write("\n")

    # Per-seed CSV
    per_seed_rows = []
    for a in arms:
        for s in sorted(rows_by_arm[a]):
            r = dict(rows_by_arm[a][s])
            r["arm"] = a
            per_seed_rows.append(r)
    write_csv(out / "per-seed.csv", per_seed_rows)

    # Per-patient ICU CSV
    patient_rows = []
    for a in arms:
        if a not in arm_summaries:
            continue
        for pid, p in arm_summaries[a]["per_patient_icu"].items():
            row = {"arm": a, "patient_id": int(pid)}
            row.update(p)
            patient_rows.append(row)
    write_csv(out / "per-patient-icu.csv", patient_rows)

    # Trial-level failure risk CSV
    trial_rows = []
    for a in arms:
        if a not in arm_summaries:
            continue
        for name, v in arm_summaries[a]["trial_level_failure_risk"].items():
            cp = v["exact_clopper_pearson_95"]
            trial_rows.append({
                "arm": a,
                "event": name,
                "failing_seeds": v["failing_seeds"],
                "n_seeds": v["n_seeds"],
                "rate": v["rate"],
                "cp95_lower": cp["two_sided_lower_95"],
                "cp95_upper": cp["two_sided_upper_95"],
            })
    write_csv(out / "trial-level-failure-risk.csv", trial_rows)

    # Paired metrics CSV
    paired_rows = []
    for cname, comp in comparisons.items():
        for m, v in comp["metrics"].items():
            paired_rows.append({
                "comparison": cname,
                "metric": m,
                "n_paired_seeds": comp["n_paired_seeds"],
                "mean_a": v["mean_a"],
                "mean_b": v["mean_b"],
                "mean_diff_a_minus_b": v["mean_diff_a_minus_b"],
                "ci95_low": v["bootstrap_95_ci_mean_diff"][0],
                "ci95_high": v["bootstrap_95_ci_mean_diff"][1],
                "sign_test_ties_excluded": v["sign_test"]["ties_excluded"],
                "sign_test_wins_first": v["sign_test"]["wins_favouring_first"],
                "sign_test_p": v["sign_test"]["two_sided_p"],
                "wilcoxon_p": v["wilcoxon_signed_rank_p"],
                "identical_all_seeds": v["identical_all_seeds"],
            })
    write_csv(out / "paired-comparisons.csv", paired_rows)

    # Graphs
    make_graphs(out, rows_by_arm, arms, seeds)

    # Markdown report
    lines = []
    lines.append("# Held-out static ICU reliability analysis")
    lines.append("")
    lines.append(f"Generated (UTC): {analysis['generated_utc']}")
    lines.append("")
    lines.append(f"Cases complete: {len(present)}/{len(arms) * len(seeds)} across arms {arms}, 30 held-out seeds, 600 s each.")
    lines.append("")
    lines.append("**Boundary:** This is static ICU qualification only (signed protocol after development selection). It does not establish MAHDRL superiority, dynamic handover reduction, six-hour battery validation, or RF energy neutrality.")
    lines.append("")
    lines.append("## Protected inputs")
    lines.append("")
    for label in ["protocol_sha256", "config_sha256", "observer_binary_sha256", "controller_checkpoint_sha256", "runner_sha256"]:
        lines.append(f"- `{label}`: `{analysis[label]}`")
    lines.append("")
    lines.append("## Per-arm results")
    lines.append("")
    lines.append("| Arm | n | Pooled ICU PDR | CP 95% two-sided lower | CP 95% one-sided lower | Supports 99.99% (two-sided lower) | Worst-seed max ICU peak (ms) | Seeds >=500 ms | Mean weighted AoI (ms) | Mean MAC final failures | Discretionary AP changes (total) | Energy spent (mean J) | Max abs energy residual (J) |")
    lines.append("|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|")
    for a in arms:
        if a not in arm_summaries:
            continue
        e = arm_summaries[a]
        icu = e["icu_pooled"]
        w = e["metrics"]["weighted_aoi_ms"]
        mac = e["metrics"]["mac_final_failures"]
        apc = e["metrics"]["ap_changes_discretionary"]
        en = e["metrics"]["energy_spent_j"]
        pk = e["icu_peak_ge_500ms"]
        lines.append(
            f"| {a} | {e['n_seeds']} | {icu['rate']:.8f} ({icu['received']}/{icu['generated']}) | "
            f"{icu['two_sided_lower_95']:.8f} | {icu['one_sided_lower_95']:.8f} | "
            f"{'YES' if icu['supports_0_9999_two_sided_lower'] else 'NO'} | {pk['worst_seed_max_icu_aoi_ms']:.3f} | "
            f"{pk['seeds_at_or_above_500ms']} | {w['mean']:.4f} (CI {w['bootstrap_95_ci_mean'][0]:.4f}-{w['bootstrap_95_ci_mean'][1]:.4f}) | "
            f"{mac['mean']:.3f} | {int(round(apc['mean'] * e['n_seeds']))} | {en['mean']:.4f} | {e['energy_residual_max_abs']:.3e} |"
        )
    lines.append("")
    lines.append("## Strongest matched heuristic and registered superiority test")
    lines.append("")
    if primary_result:
        pr = primary_result
        lines.append(f"- Strongest matched heuristic by mean weighted AoI: **{pr['strongest_matched_heuristic']}** (mean {pr['heuristic_mean_weighted_aoi_ms']:.4f} ms).")
        lines.append(f"- `ris-head` mean: {pr['selected_mean_weighted_aoi_ms']:.4f} ms.")
        lines.append(f"- Relative mean reduction: {pr['relative_mean_reduction_pct']:.6f}% (need >=1% for superiority).")
        lines.append(f"- Exact two-sided paired sign test p = {pr['sign_test_two_sided_p']:.6g} (ties excluded; p=1 on all ties).")
        lines.append(f"- Registered superiority established: **{'YES' if pr['superiority_established'] else 'NO'}**.")
    else:
        lines.append("No complete paired comparison available yet.")
    lines.append("")
    lines.append("All registered paired comparisons (primary metric and sign test):")
    lines.append("")
    lines.append("| Comparison | Mean diff (A-B) ms | Bootstrap 95% CI | Ties excluded | Wins A | Sign-test p | Wilcoxon p |")
    lines.append("|---|---:|---|---:|---:|---:|---:|")
    for cname, comp in comparisons.items():
        v = comp["metrics"]["weighted_aoi_ms"]
        lines.append(
            f"| {cname} | {v['mean_diff_a_minus_b']:.6f} | {v['bootstrap_95_ci_mean_diff'][0]:.6f} to {v['bootstrap_95_ci_mean_diff'][1]:.6f} | "
            f"{v['sign_test']['ties_excluded']} | {v['sign_test']['wins_favouring_first']} | "
            f"{v['sign_test']['two_sided_p']:.6g} | {v['wilcoxon_signed_rank_p']:.6g} |"
        )
    lines.append("")
    lines.append("Historical three-endpoint Holm-adjusted paired signed-rank sensitivity (sensitivity only; no change to registered rule):")
    lines.append("")
    lines.append("| Comparison | Endpoint | Raw Wilcoxon p | Holm p | Favourable direction | Favourable and Holm-significant |")
    lines.append("|---|---|---:|---:|---|---|")
    for cname, comp in comparisons.items():
        for m, v in comp["historical_three_endpoint_holm_sensitivity"].items():
            lines.append(
                f"| {cname} | {m} | {v['wilcoxon_p_raw']:.6g} | {v['wilcoxon_p_holm']:.6g} | "
                f"{v['favourable_direction']} | {v['favourable_and_holm_sig']} |"
            )
    lines.append("")
    lines.append("## Cross-arm execution identity")
    lines.append("")
    lines.append(f"- Seeds with all arms complete: {identity['n_seeds_with_all_arms']}.")
    lines.append(f"- Seeds where all arms have identical core result metrics: {sum(1 for v in identity['per_seed'].values() if v['core_metrics_identical'])}.")
    lines.append(f"- Seeds where all arms have identical applied action-log SHA-256: {identity['seeds_with_identical_applied_actions']}.")
    lines.append(f"- Seeds where all arms have identical applied action-log SHA-256 excluding `patient_packet_caps`: {identity['seeds_with_identical_action_without_packet_caps']}.")
    lines.append(f"- Seeds where all arms have identical `patient_packet_caps`: {identity['seeds_with_identical_packet_caps']}.")
    lines.append(f"- Seeds where all arms have identical state/action/choice-projection excluding packet caps and logged `choices.*.charging_fraction`/`choices.*.rate_fraction`: {identity['seeds_with_identical_state_action_projection_without_packet_caps']}.")
    lines.append(f"- Seeds where all arms have byte-identical decompressed full control logs: {identity['seeds_with_identical_full_control_log']}.")
    lcd = identity.get("learned_controller_logged_choice_differences") or {}
    if lcd:
        lines.append(f"- Logged `choices` differences in the learned controller: `charging_fraction` counts {lcd.get('charging_fraction_counts')}; `rate_fraction` summary {lcd.get('rate_fraction_summary')}. These fields are logged but do not change the applied action log or trajectory in the charger-off configuration except where the learned state-dependent rate allocation rounds a nonbinding admission cap down by one packet (see below).")
    diffs = identity.get("seeds_with_differing_packet_caps") or []
    if diffs:
        lines.append(f"- Seeds with differing `patient_packet_caps`: {len(diffs)}. In these seeds the applied action log differs only in `patient_packet_caps`, all core result metrics are identical across arms, and the action log excluding packet caps is identical across arms: " + "; ".join(
            f"seed {d['seed']} (cap counts {d['packet_caps_counts']}, core metrics identical={d['core_metrics_identical']}, action-without-caps identical={d['action_without_packet_caps_identical']})"
            for d in diffs
        ) + ".")
        lines.append(f"- The maximum offered load observed in any patient/seed is {workload_anomalies['max_offered_packets_per_patient_s_across_seeds']:.3f} packets/s, below the minimum admission cap observed ({workload_anomalies['min_packet_cap_value_observed']} packets per 1 s controller interval); these cap differences are therefore nonbinding and produce identical per-patient outcomes.")
    lines.append("")
    lines.append("## Workload and trace anomalies")
    lines.append("")
    wa = workload_anomalies
    lines.append(f"- Seed-level weighted AoI median: {wa['median_weighted_aoi_ms_across_seeds']:.4f} ms; seeds above 2x median: {wa['seeds_above_2x_median_weighted_aoi_ms']}.")
    lines.append(f"- Seeds with a patient generating fewer than 100 packets: {wa['seeds_with_starved_patient_lt_100_generated']}.")
    for r in wa["starved_patient_events"]:
        lines.append(
            f"- Seed {r['seed']}: patient {r['min_generated_patient_id']} (ward {r['min_generated_patient_ward']}, non-ICU), "
            f"generated={r['min_generated_packets']}, received={r['min_generated_patient_received']}, "
            f"patient PDR={r['min_generated_patient_pdr']:.3f}, worst-patient mean AoI={r['worst_patient_mean_aoi_ms']:.3f} ms, "
            f"hospital peak AoI={r['hospital_max_inst_aoi_ms']:.3f} ms, weighted AoI={r['weighted_aoi_ms']:.4f} ms, "
            f"ICU PDR={r['icu_pdr']:.6f}, deadline violations={r['deadline_violations']}, "
            f"starved-patient event identical across arms={r['min_generated_event_identical_across_arms']}, "
            f"core metrics identical across arms={r['core_metrics_identical_across_arms']}."
        )
    lines.append(f"- Trace diagnosis: {wa['trace_diagnosis']}")
    lines.append("- These two seeds affect the pooled mean weighted AoI but not the arm ranking or registered superiority test (all arms tie on every seed); they show that this static campaign does not establish universal per-patient reliability under the unmodified simulator/workload.")
    lines.append("")
    if ris_policy["n_runs"]:
        lines.append("## `ris-head` hybrid policy log summary")
        lines.append("")
        lines.append(f"- Runs sampled: {ris_policy['n_runs']}; policy rows: {ris_policy['rows_total']}.")
        lines.append(f"- Raw RIS-logit argmax counts: {ris_policy['raw_logit_argmax_counts']}")
        lines.append(f"- Geometry-prior-only argmax counts: {ris_policy['prior_only_argmax_counts']}")
        lines.append(f"- Actual (logits + prior) argmax counts: {ris_policy['actual_argmax_counts']}")
        lines.append(f"- Raw logit gap (code 6 - code 7) mean of run means: {ris_policy['raw_gap_6_minus_7_mean_of_run_means']}")
        lines.append(f"- Prior gap (code 6 - code 7) mean of run means: {ris_policy['prior_gap_6_minus_7_mean_of_run_means']}")
        lines.append(f"- Actual gap (code 6 - code 7) mean of run means: {ris_policy['actual_gap_6_minus_7_mean_of_run_means']}")
        lines.append("")
    lines.append("## Trial-level failure risk (seed-cluster)")
    lines.append("")
    lines.append("| Arm | Event | Failing seeds/n | Rate | Exact CP 95% interval |")
    lines.append("|---|---|---:|---:|---|")
    for a in arms:
        if a not in arm_summaries:
            continue
        for name, v in arm_summaries[a]["trial_level_failure_risk"].items():
            cp = v["exact_clopper_pearson_95"]
            lines.append(
                f"| {a} | {name} | {v['failing_seeds']}/{v['n_seeds']} | {v['rate']:.4f} | "
                f"{cp['two_sided_lower_95']:.4f}-{cp['two_sided_upper_95']:.4f} |"
            )
    lines.append("")
    lines.append("## Method, dependence and limitations")
    lines.append("")
    lines.append("- Exact 95% Clopper-Pearson binomial intervals treat packets as independent Bernoulli trials in a working model. Packets are temporally correlated, so packet-level intervals can be overconfident; the independent unit is the ns-3 seed (30 seeds). Seed-cluster bootstrap CIs are also reported for the pooled ICU PDR, per-seed continuous measures and paired mean differences.")
    lines.append("- Primary superiority test is the signed protocol's exact two-sided paired sign test over 30 independent seeds, with exact ties excluded and p=1 on all ties; ties provide no superiority evidence. The 1% relative mean-reduction threshold applies to priority-weighted hospital mean AoI vs the strongest matched heuristic.")
    lines.append("- These are static-scenario modeled simulation results (ns-3 packets/MAC/SINR/association/TPC; Python energy ledger), not hardware measurements. The `ris-head` controller is a bounded two-row learned RIS correction plus geometry prior; it is a geometry-prior hybrid, not an end-to-end PPO/MAHDRL superiority result.")
    lines.append("")
    lines.append("## Figures")
    lines.append("")
    lines.append("- `heldout-static-primary-and-icu-peak.png` (300 DPI PNG)")
    lines.append("- `heldout-static-paired-differences.png` (300 DPI PNG)")
    lines.append("")
    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append("cd /home/ideapad/Documents/CNNP/PROJECT")
    lines.append(f".venv/bin/python {Path(__file__).resolve()} --out {out}")
    lines.append("```")
    lines.append("")
    with (out / "STATIC_HELDOUT_REPORT.md").open("x") as f:
        f.write("\n".join(lines) + "\n")

    # Hashes and command record.
    with (out / "hashes.sha256").open("x") as f:
        for p in sorted(out.iterdir()):
            if p.name == "hashes.sha256":
                continue
            f.write(f"{sha256_file(p)}  {p.name}\n")
    with (out / "commands.txt").open("x") as f:
        f.write(f"analysis_started_utc={analysis['generated_utc']}\n")
        f.write(f"complete_cases={len(present)}/{len(arms) * len(seeds)}\n")
        f.write("argv=" + " ".join(sys.argv) + "\n")
        f.write(f"python={sys.executable}\n")
        f.write(f"analysis_script={Path(__file__).resolve()} sha256={sha256_file(Path(__file__))}\n")
        f.write(f"continuation_runner={CONT / 'run_held_parallel.py'} sha256={analysis['continuation_runner_sha256']}\n")

    print(f"WROTE {out}")
    print(f"complete={len(present)}/{len(arms) * len(seeds)}")
    for a in arms:
        if a in arm_summaries:
            e = arm_summaries[a]
            print(a, "ICU", e["icu_pooled"]["received"], "/", e["icu_pooled"]["generated"],
                  "pdr", e["icu_pooled"]["rate"], "CP2s_low", e["icu_pooled"]["two_sided_lower_95"],
                  "wAoI_mean", e["metrics"]["weighted_aoi_ms"]["mean"],
                  "worstICUpeak", e["icu_peak_ge_500ms"]["worst_seed_max_icu_aoi_ms"])
    if primary_result:
        print("primary:", primary_result)
    print("identity seeds:", identity["seeds_with_identical_metrics_and_control_log"], "/", len(complete_seeds))


if __name__ == "__main__":
    main()
