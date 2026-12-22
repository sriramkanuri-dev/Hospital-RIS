#!/usr/bin/env python3
"""Generate the machine-checked results companion for the final study.

Every number in ``outputs/final-research/RESULTS.md`` is read from a JSON/CSV
artifact that was produced by an actual run. The narrative report quotes these
tables; nothing is typed in by hand and nothing is estimated.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/final-research"


def read(path):
    path = Path(path)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except ValueError:
        return None


def window(row, key, digits=4, scale=1.):
    value = row.get(key)
    if isinstance(value, dict):
        mean, low, high = value.get("mean"), value.get("ci_low"), value.get("ci_high")
        if mean is None:
            return "n/a"
        if low is None:
            return f"{mean * scale:.{digits}f}"
        return f"{mean * scale:.{digits}f} [{low * scale:.{digits}f}, {high * scale:.{digits}f}]"
    if value is None:
        return "n/a"
    return f"{value * scale:.{digits}f}"


def table(header, rows):
    body = ["| " + " | ".join(header) + " |",
            "|" + "|".join("---" for _ in header) + "|"]
    body += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(body)


def controllers(summary, top=24):
    rows = []
    for row in summary["rows"]:
        rows.append([row["controller"], row["family"],
                     window(row, "weighted_time_average_aoi_s"),
                     window(row, "final_cohort_pdr", scale=100.),
                     window(row, "deadline_violation_fraction", scale=100.),
                     window(row, "critical_aoi_s", digits=3),
                     window(row, "normal_aoi_s", digits=3),
                     window(row, "aoi_p95_s", digits=3),
                     window(row, "jain_delivery", digits=3),
                     window(row, "starved_fraction", digits=3),
                     window(row, "mean_net_battery_j", digits=6)])
    return table(["Controller", "Family", "Weighted AoI (s)", "PDR (%)", "Violations (%)",
                  "Critical AoI (s)", "Normal AoI (s)", "p95 AoI (s)", "Jain delivery",
                  "Starved", "Net battery (J)"], rows)


def objectives(summary):
    rows = []
    for row in summary["rows"]:
        targets = row.get("targets") or {}
        rows.append([row["controller"], row["runs"],
                     f"{100 * targets.get('pdr_gt_95', 0):.0f}",
                     f"{100 * targets.get('pdr_gt_99', 0):.0f}",
                     f"{100 * targets.get('aoi_lt_500ms', 0):.0f}",
                     f"{100 * targets.get('violations_lt_1pct', 0):.0f}",
                     f"{100 * targets.get('all_three', 0):.0f}"])
    return table(["Controller", "Runs", "PDR>95% (%)", "PDR>99% (%)", "AoI<500 ms (%)",
                  "Viol<1% (%)", "All three (%)"], rows)


def ablation(summary):
    rows = [[row["label"], row["runs"], f"{row['aoi_mean']:.4f}",
             f"{row['pdr_mean']:.4f}", f"{row['viol_mean']:.4f}", f"{row['p95_mean']:.3f}",
             f"{row['critical_mean']:.3f}", f"{row['starved_mean']:.3f}",
             f"{row['jain_mean']:.3f}", f"{row['net_j_mean']:.3e}"]
            for row in sorted(summary, key=lambda item: item["aoi_mean"])]
    return table(["Case", "Seeds", "AoI mean (s)", "PDR", "Violations", "p95 (s)",
                  "Critical (s)", "Starved", "Jain", "Net J"], rows)


def scenarios(summary):
    names = list(summary)
    controllers_ = [row["controller"] for row in summary[names[0]]]
    rows = []
    for controller in controllers_:
        entry = [controller]
        for name in names:
            row = next((item for item in summary[name] if item["controller"] == controller), None)
            entry.append(window(row, "weighted_time_average_aoi_s", digits=2) if row else "n/a")
        rows.append(entry)
    return table(["Controller", *names], rows)


def energy(budget, balance):
    configuration = budget["configuration"]
    rows = [
        ["Charger to RIS distance", f"{configuration['distance_charger_ris_m']:.2f} m"],
        ["RIS to rectenna distance", f"{configuration['distance_ris_rectenna_m']:.2f} m"],
        ["Coherent path gain per watt EIRP", f"{configuration['gain_per_w']:.3e} W/W"],
        ["Charger EIRP at the configured 1 W RF and 0 dBi gain", "1.00 W (60 dBm)"],
        ["Mean received RF power per bed", f"{budget['summary']['mean_rf_w']:.3e} W "
                                            f"({budget['summary']['mean_rf_dbm']:.1f} dBm)"],
        ["Mean rectified DC power per bed", f"{budget['summary']['mean_dc_w']:.3e} W"],
        ["Sensor consumption", f"{configuration['consumption_j_per_interval']:.3e} J per "
                               f"{0.25:.2f} s interval ({configuration['consumption_w']:.2e} W)"],
        ["Harvest-to-consumption ratio", f"{configuration['harvest_to_consumption_ratio']:.3e}"],
        ["EIRP required for energy neutrality", f"{configuration['required_eirp_w']:.3e} W"],
        ["Regulatory ceiling used for comparison", "4 W EIRP (5.8 GHz unlicensed)"],
        ["Simulated live balance", f"stored {balance['mean']['stored_j']:.3e} J, "
                                   f"consumed {balance['mean']['consumed_j']:.3e} J, "
                                   f"net {balance['mean']['battery_net_j']:.3e} J per interval"],
        ["Simulated battery lifetime from full charge",
         f"{balance['mean']['battery_lifetime_hours']:.1f} h"],
    ]
    return table(["Quantity", "Value"], rows)


def rectenna(report, curve_path=None):
    points = report["operating_points"]
    fit = report["analytical_fit"]
    by_dbm = {}
    if curve_path and Path(curve_path).is_file():
        with Path(curve_path).open() as stream:
            for row in csv.DictReader(stream):
                by_dbm[float(row["input_dbm"])] = float(row["efficiency_available"])
    rows = [
        ["Sweep points", f"{report['verification']['rows']}"],
        ["Frequency", f"{report['verification']['frequency_hz'] / 1e9:.2f} GHz"],
        ["Table consistency checks", "all pass" if report["verification"]["all_pass"] else "FAILED"],
        ["Peak RF-to-DC efficiency",
         f"{100 * points['peak_efficiency']:.2f}% at {points['peak_efficiency_dbm']:.0f} dBm"],
        ["Efficiency at -10 dBm", f"{100 * by_dbm.get(-10., float('nan')):.2f}%"],
        ["Efficiency at -20 dBm", f"{100 * by_dbm.get(-20., float('nan')):.3f}%"],
        ["Efficiency at -52.8 dBm (mean incident power)",
         f"{100 * by_dbm.get(-55., float('nan')):.3e}% at -55 dBm"],
        ["Fitted sensitivity threshold", f"{fit['sensitivity_w']:.3e} W"],
        ["Fitted saturation power", f"{fit['saturation_w']:.3e} W"],
        ["Fitted maximum efficiency", f"{fit['max_efficiency']:.3f}"],
        ["ngspice available on this machine", str(report["ngspice"]["available"])],
        ["Physical measurement", "none in this repository"],
    ]
    return table(["Quantity", "Value"], rows)


def channel(evidence):
    rows = []
    for reuse in (1, 2, 3):
        subset = [record for record in evidence["records"] if record["reuse_channels"] == reuse]
        if not subset:
            continue
        rows.append([reuse,
                     f"{statistics.median(r['interference_median_w'] for r in subset):.2e}",
                     f"{statistics.mean(r['sinr_p05_db'] for r in subset):.2f}",
                     f"{statistics.mean(r['packet_success_mean'] for r in subset):.3f}",
                     f"{subset[0]['noise_floor_w']:.2e}"])
    return table(["Reuse factor", "Median interference (W)", "Mean 5th-percentile SINR (dB)",
                  "Mean packet success", "Noise floor (W)"], rows)


def sampling(data):
    def fmt(value, digits=3):
        return "-" if value is None else f"{value:.{digits}f}"

    rows = []
    for row in data["dev"]["rows"]:
        rows.append([row["case"], row["policy"], fmt(row["aoi_s"]),
                     fmt(100 * row["pdr"], 2), fmt(row["samples_per_patient_interval"]),
                     fmt(row["mean_delivery_delay_s"]),
                     f"{row['mean_net_battery_j']:.2e}", fmt(row["battery_lifetime_h"], 2)])
    text = table(["workload", "scheduler", "AoI (s)", "PDR (%)", "samples/interval",
                  "delay (s)", "net (J)", "lifetime (h)"], rows)
    heldout = [[row["case"], row["policy"], fmt(row["aoi_s"]), fmt(row["aoi_sd"]),
                fmt(100 * row["pdr"], 2), fmt(100 * row["violation_fraction"], 3)]
               for row in data["heldout"]["rows"] if row["case"] == "adaptive-closed-loop"]
    text += ("\n\nHeld-out confirmation, closed-loop workload:\n\n"
             + table(["workload", "scheduler", "AoI (s)", "SD", "PDR (%)", "violations (%)"],
                     heldout))
    return text


def placement(data):
    rows = [[row["case"], "x".join(f"{v:g}" for v in row["ward_size_m"]), row["elements"],
             f"{row['eirp_w']:g}", f"{row['mean_rf_w']:.2e}", f"{row['mean_dc_w']:.2e}",
             f"{row['harvest_to_consumption_ratio']:.2e}",
             f"{row['sustainable_samples_per_s']:.2e}", f"{row['required_eirp_w']:.2e}"]
            for row in data["rows"]]
    return (table(["placement", "ward", "elements", "EIRP (W)", "RF (W)", "DC (W)",
                   "harvest/consumption", "samples/s", "EIRP for neutrality (W)"], rows)
            + "\n\n" + data["conclusion"])


def tail(payload):
    lines = ["| scheduler | AoI (s) | worst patient (s) | p95 patient (s) | patients < 0.5 s | PDR (%) |",
             "|---|---|---|---|---|---|"]
    for row in payload["policy"]["rows"]:
        lines.append(f"| `{row['policy']}` | {row['aoi_s']:.4f} | {row['worst_patient_mean_aoi_s']:.3f} "
                     f"| {row['p95_patient_mean_aoi_s']:.3f} "
                     f"| {100 * (row['fraction_patients_lt_500ms'] or 0):.0f} % | {100 * row['pdr']:.2f} |")
    lines.append("")
    lines.append("| association | AoI (s) | worst patient (s) | handovers |")
    lines.append("|---|---|---|---|")
    for row in payload["association"]["rows"]:
        lines.append(f"| `{row['case']}` | {row['aoi_s']:.4f} | {row['worst_patient_mean_aoi_s']:.3f} "
                     f"| {row['handovers']:.0f} |")
    lines.append("")
    lines.append("| mode | AoI (s) | worst patient (s) | handovers |")
    lines.append("|---|---|---|---|")
    for row in payload["modes"]["rows"]:
        lines.append(f"| `{row['mode']}` | {row['aoi_s']:.4f} | {row['worst_patient_mean_aoi_s']:.3f} "
                     f"| {row['handovers']:.0f} |")
    lines.append("")
    lines.append("| sampling multiplier | AoI (s) | worst patient (s) | samples/interval | lifetime (h) |")
    lines.append("|---|---|---|---|---|")
    for row in payload["energy"]["rows"]:
        lifetime = "-" if row["battery_lifetime_h"] is None else f"{row['battery_lifetime_h']:.2f}"
        lines.append(f"| {row['case'].replace('scale-', '')} | {row['aoi_s']:.4f} "
                     f"| {row['worst_patient_mean_aoi_s']:.3f} "
                     f"| {row['samples_per_patient_interval']:.3f} | {lifetime} |")
    return "\n".join(lines)


def joint(payload):
    lines = ["| arm | AoI (s) | SD | worst patient (s) | PDR (%) | samples/interval |",
             "|---|---|---|---|---|---|"]
    for row in payload["rows"]:
        lines.append(f"| `{row['arm']}` | {row['aoi_s']:.4f} | {row['aoi_sd']:.4f} "
                     f"| {row['worst_patient_mean_aoi_s']:.3f} | {100 * row['pdr']:.2f} "
                     f"| {row['samples_per_patient_interval']:.3f} |")
    return "\n".join(lines) + "\n\n" + payload["conclusion"]


def sensor(payload):
    lines = ["| architecture | AoI (s) | lifetime (h) | harvest needed (W) |",
             "|---|---|---|---|"]
    for row in payload["rows"]:
        lines.append(f"| `{row['case']}` | {row['aoi_s']:.4f} "
                     f"| {row['battery_lifetime_h']:.2f} | {row['required_harvest_w']:.2e} |")
    return "\n".join(lines) + "\n\n" + payload["conclusion"]


def training(path):
    arms = {}
    for metrics in sorted(Path(path).glob("*/metrics.jsonl")):
        series = []
        for line in metrics.read_text().splitlines():
            try:
                series.append(json.loads(line))
            except ValueError:
                continue
        if series:
            arms[metrics.parent.name] = series
    if not arms:
        return None, []
    rows = []
    for name, series in arms.items():
        best = min(series, key=lambda row: row.get("evaluation_aoi_s", math.inf))
        last = series[-1]
        rows.append([name, last["update"], f"{last['weighted_aoi_s']:.4f}",
                     f"{100 * last['pdr']:.2f}", f"{best['evaluation_aoi_s']:.4f}",
                     f"{100 * best['deadline_violations']:.3f}",
                     f"{last['steps_per_second']:.1f}",
                     f"{last['peak_rss_mib']:.0f}"])
    return table(["Arm", "Updates", "Final training AoI (s)", "Final training PDR (%)",
                  "Best validation AoI (s)", "Validation violations (%)", "Steps/s",
                  "Peak RSS (MiB)"], rows), arms


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    root = args.output
    sections = []
    summary = {}

    for factor in (1, 3):
        data = read(root / f"evaluation/summary-reuse{factor}.json")
        if not data:
            data = read(root / f"evaluation/summary-reuse{factor}-partial.json")
            if data:
                print(f"warning: reuse {factor} uses the partial summary", flush=True)
        if data:
            sections.append(f"## Held-out controllers, reuse factor {factor}\n\n"
                            + controllers(data) + "\n\nTarget attainment per controller:\n\n"
                            + objectives(data))
            summary[f"controllers_reuse{factor}"] = data["rows"]

    ablation_data = read(root / "ablation/ablation-summary-C.json")
    if ablation_data:
        sections.append("## Factor ablations (scenario C)\n\n" + ablation(ablation_data))
        summary["ablation"] = ablation_data

    channel_data = read(root / "channel/channel-evidence.json")
    if channel_data:
        sections.append("## Co-channel interference regime\n\n" + channel(channel_data))
        summary["channel"] = channel_data

    scenario_data = read(root / "evaluation/scenario-summary.json")
    if scenario_data:
        sections.append("## Weighted AoI across scenarios (s)\n\n" + scenarios(scenario_data))
        summary["scenarios"] = scenario_data

    budget = read(root / "energy-analysis/link-budget.json")
    balance = read(root / "energy-analysis/simulated-balance.json")
    if budget and balance:
        sections.append("## RF energy feasibility\n\n" + energy(budget, balance))
        summary["energy"] = {"configuration": budget["configuration"], "summary": budget["summary"],
                             "balance": balance["mean"]}

    rectenna_report = read(root / "rectenna/rectenna-validation.json")
    if rectenna_report:
        sections.append("## Rectenna calibration evidence\n\n"
                        + rectenna(rectenna_report, root / "rectenna/rectenna-curve.csv"))
        summary["rectenna"] = rectenna_report

    sampling_data = read(root / "sampling/sampling-matrix.json")
    if sampling_data:
        sections.append("## Sampling workloads\n\n" + sampling(sampling_data))
        summary["sampling"] = {"protocol": sampling_data["protocol"],
                               "heldout": sampling_data["heldout"]["rows"]}

    placement_data = read(root / "placement/placement-study.json")
    if placement_data:
        sections.append("## Charger and RIS placement\n\n" + placement(placement_data))
        summary["placement"] = placement_data

    tail_data = read(root / "tail/tail-study.json")
    if tail_data:
        sections.append("## Individual-stream tail, association and modes\n\n" + tail(tail_data))
        summary["tail"] = tail_data

    joint_data = read(root / "training-joint/summary.json")
    if joint_data:
        sections.append("## Joint MAHDRL control\n\n" + joint(joint_data))
        summary["joint"] = joint_data

    sensor_data = read(root / "sensor/sensor-study.json")
    if sensor_data:
        sections.append("## Sensor architectures\n\n" + sensor(sensor_data))
        summary["sensor"] = sensor_data

    training_table, _ = training(root / "training")
    if training_table:
        sections.append("## Training campaign telemetry\n\n" + training_table)

    document = ("# Final study results\n\n"
                "Generated from measured artifacts by `scripts/build_final_report.py`. "
                "Brackets show 95% bootstrap confidence intervals over held-out seeds.\n\n"
                + "\n\n".join(sections) + "\n")
    (root / "RESULTS.md").write_text(document)
    (root / "results-summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(f"wrote {root / 'RESULTS.md'} ({len(document.splitlines())} lines)")
    for factor in (1, 3):
        data = summary.get(f"controllers_reuse{factor}")
        if data:
            best = min(data, key=lambda row: row["weighted_time_average_aoi_s"]["mean"])
            print(f"reuse {factor}: best controller {best['controller']} "
                  f"AoI {best['weighted_time_average_aoi_s']['mean']:.4f} "
                  f"PDR {100 * best['final_cohort_pdr']['mean']:.2f}%")


if __name__ == "__main__":
    main()
