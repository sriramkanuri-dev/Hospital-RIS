"""Rectenna calibration validation and analytical refit.

Evidence classes are kept separate:
  * ``simulation`` - ngspice transient circuit sweep stored in the calibration CSV
  * ``measurement`` - physical hardware measurements (none in this repository)
  * ``model`` - the analytic sensitivity/saturation curve used by the simulator

The module never invents hardware data. When ngspice is unavailable it verifies
the preserved calibration table and records why the sweep was not repeated.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

from .calibrate import DEFAULT_TABLE, CalibratedRectenna


def load_rows(path=DEFAULT_TABLE):
    with Path(path).open(newline="") as stream:
        return list(csv.DictReader(stream))


def verify(rows):
    available = np.asarray([float(row["available_w"]) for row in rows])
    absorbed = np.asarray([float(row["absorbed_w"]) for row in rows])
    dc = np.asarray([float(row["dc_w"]) for row in rows])
    voltage = np.asarray([float(row["output_v"]) for row in rows])
    checks = {
        "rows": len(rows),
        "strictly_increasing_input": bool((np.diff(available) > 0).all()),
        "dc_not_above_absorbed": bool((dc <= absorbed * (1 + 1e-9)).all()),
        "absorbed_not_above_available": bool((absorbed <= available * 1.005).all()),
        "dc_monotone_nondecreasing": bool((np.diff(dc) >= -1e-30).all()),
        "voltage_monotone_nondecreasing": bool((np.diff(voltage) >= -1e-12).all()),
        "energy_conservation_violations": int((dc > absorbed * (1 + 1e-9)).sum()),
        "single_frequency": len({float(row["frequency_hz"]) for row in rows}) == 1,
        "frequency_hz": float(rows[0]["frequency_hz"]),
    }
    checks["all_pass"] = all(value for key, value in checks.items()
                             if isinstance(value, bool))
    return checks, available, absorbed, dc, voltage


def analytical_fit(available, dc):
    """Least-squares fit of the simulator's analytic rectenna curve."""
    from scipy.optimize import curve_fit

    def model(p_rf, sensitivity, saturation, efficiency):
        delta = np.maximum(p_rf - sensitivity, 0.)
        return efficiency * delta / (1. + delta / saturation)

    guess = [float(available[0]), 1e-3, .3]
    bounds = ([0., 1e-9, 0.], [float(available[-1]), 1., 1.])
    parameters, _ = curve_fit(model, available, dc, p0=guess, bounds=bounds, maxfev=200000)
    predicted = model(available, *parameters)
    residual = float(np.sqrt(np.mean((predicted - dc) ** 2)))
    relative = float(np.mean(np.abs(predicted - dc) / np.maximum(dc, 1e-30)))
    return {"sensitivity_w": float(parameters[0]),
            "saturation_w": float(parameters[1]),
            "max_efficiency": float(parameters[2]),
            "rmse_w": residual, "mean_relative_error": relative}


def operating_points(rows):
    points = {}
    for threshold in (0.001, 0.005, 0.01, 0.05, 0.10, 0.20):
        eligible = [row for row in rows if float(row["efficiency_available"]) >= threshold]
        if eligible:
            points[f"dbm_at_{threshold*100:g}pct_efficiency"] = float(eligible[0]["input_dbm"])
    peak = max(rows, key=lambda row: float(row["efficiency_available"]))
    points["peak_efficiency"] = float(peak["efficiency_available"])
    points["peak_efficiency_dbm"] = float(peak["input_dbm"])
    points["peak_dc_w"] = float(peak["dc_w"])
    points["peak_output_v"] = float(peak["output_v"])
    points["output_v_at_minus_20dbm"] = next(
        (float(row["output_v"]) for row in rows if float(row["input_dbm"]) == -20), None)
    return points


def ngspice_status(executable="ngspice"):
    path = shutil.which(executable)
    return {"available": bool(path), "path": path,
            "version": (subprocess.run([path, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
                        if path else None)}


def write(output=Path("outputs/final-research/rectenna"), table=DEFAULT_TABLE, rerun=False):
    output = Path(output)
    # Accept an explicit report filename as well as the usual output directory.
    if output.suffix.lower() == ".json":
        output = output.parent
    output.mkdir(parents=True, exist_ok=True)
    rows = load_rows(table)
    checks, available, absorbed, dc, voltage = verify(rows)
    fit = analytical_fit(available[available > 0], np.maximum(dc[available > 0], 1e-30))
    points = operating_points(rows)
    status = ngspice_status()
    rerun_evidence = None
    if rerun and status["available"]:
        from .calibrate import sweep
        target = output / "rectenna-rerun-5p8ghz.csv"
        levels = [float(row["input_dbm"]) for row in rows]
        sweep(status["path"], Path("validation/rectenna.cir"), target, float(rows[0]["frequency_hz"]), levels)
        rerun_evidence = str(target)
    report = {
        "table": str(table),
        "evidence": {"circuit_simulation": "ngspice transient sweep (calibration CSV)",
                     "hardware_measurement": "none",
                     "analytical_refit": "least squares on the calibrated table"},
        "verification": checks,
        "operating_points": points,
        "analytical_fit": fit,
        "ngspice": status,
        "rerun": rerun_evidence,
        "note": ("The preserved table is the authoritative circuit evidence. "
                 "It was generated with the netlist in validation/rectenna.cir. "
                 "No physical rectenna was measured for this study."),
    }
    (output / "rectenna-validation.json").write_text(json.dumps(report, indent=2) + "\n")
    with (output / "rectenna-curve.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["input_dbm", "available_w", "absorbed_w", "output_v", "dc_w",
                         "efficiency_available", "efficiency_absorbed"])
        for row in rows:
            writer.writerow([row["input_dbm"], row["available_w"], row["absorbed_w"], row["output_v"],
                             row["dc_w"], row["efficiency_available"], row["efficiency_absorbed"]])
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/rectenna"))
    parser.add_argument("--table", type=Path, default=DEFAULT_TABLE)
    parser.add_argument("--rerun", action="store_true", help="Repeat the ngspice sweep when available")
    args = parser.parse_args()
    report = write(args.output, args.table, args.rerun)
    checks = report["verification"]
    print(f"table rows {checks['rows']} all_pass={checks['all_pass']} frequency={checks['frequency_hz']:.3e} Hz")
    print(f"peak efficiency {100*report['operating_points']['peak_efficiency']:.2f}% at "
          f"{report['operating_points']['peak_efficiency_dbm']:.0f} dBm")
    print(f"fitted sensitivity {report['analytical_fit']['sensitivity_w']:.3e} W, "
          f"saturation {report['analytical_fit']['saturation_w']:.3e} W, "
          f"max efficiency {report['analytical_fit']['max_efficiency']:.3f}")
    print(f"ngspice available: {report['ngspice']['available']}")


if __name__ == "__main__":
    main()
