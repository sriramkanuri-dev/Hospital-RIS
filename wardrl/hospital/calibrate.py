"""Run an offline ngspice sweep and read bounded rectenna calibration tables."""
import argparse
import csv
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np

DEFAULT_TABLE = Path(__file__).with_name("data") / "rectenna-5p8ghz.csv"
MEASUREMENT = re.compile(r"^(absorbed_w|output_v)\s*=\s*([-+.\deE]+)", re.MULTILINE)


@dataclass(frozen=True)
class CalibratedRectenna:
    available_w: np.ndarray
    dc_w: np.ndarray
    frequency_hz: float

    @classmethod
    def load(cls, path, frequency_hz):
        with Path(path).open(newline="") as stream:
            table = list(csv.DictReader(stream))
        frequencies = {float(row["frequency_hz"]) for row in table}
        points = np.asarray([(float(row["available_w"]), float(row["dc_w"])) for row in table])
        if (not len(points) or frequencies != {frequency_hz} or not np.isfinite(points).all()
                or (np.diff(points[:, 0]) <= 0).any() or (points <= 0).any()
                or (points[:, 1] > points[:, 0]).any()):
            raise ValueError("Invalid rectenna calibration data")
        return cls(points[:, 0], points[:, 1], frequency_hz)

    def dc_power_w(self, power_w):
        return min(float(power_w), float(np.interp(power_w, self.available_w, self.dc_w,
                                                   left=0., right=self.dc_w[-1])))


def sweep(executable, template, output, frequency_hz, levels_dbm):
    circuit = Path(template).read_text()
    rows = []
    for dbm in sorted(set(levels_dbm)):
        available = 1e-3 * 10 ** (dbm / 10)
        period = 1 / frequency_hz
        start_cycle = max(400, int(30e-9 / period))
        tokens = {"VPEAK": sqrt(8 * 50 * available), "FREQ": frequency_hz, "STEP": period / 64,
                  "FROM": start_cycle * period, "STOP": (start_cycle + 128) * period}
        deck = circuit
        for key, value in tokens.items():
            deck = deck.replace("@" + key + "@", format(value, ".12g"))
        with tempfile.TemporaryDirectory() as directory:
            netlist = Path(directory) / "rectenna.cir"
            netlist.write_text(deck)
            run = subprocess.run([executable, "-b", str(netlist)], text=True, capture_output=True,
                                 check=True, timeout=90)
        measured = {key: float(value) for key, value in MEASUREMENT.findall(run.stdout)}
        if measured.keys() != {"output_v", "absorbed_w"}:
            raise RuntimeError(run.stdout + run.stderr)
        dc = measured["output_v"] ** 2 / 1000
        absorbed = measured["absorbed_w"]
        if not 0 < dc <= absorbed <= available * 1.005:
            raise RuntimeError(f"Power conservation failed at {dbm} dBm")
        rows.append({"frequency_hz": frequency_hz, "input_dbm": dbm, "available_w": available,
                     "absorbed_w": absorbed, "output_v": measured["output_v"], "dc_w": dc,
                     "efficiency_available": dc / available, "efficiency_absorbed": dc / absorbed})
    output = Path(output)
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument("--template", type=Path, default=Path("validation/rectenna.cir"))
    parser.add_argument("--output", type=Path, default=DEFAULT_TABLE)
    parser.add_argument("--frequency", type=float, default=5.8e9)
    parser.add_argument("--levels", type=float, nargs="+", default=list(range(-95, 11, 5)))
    args = parser.parse_args()
    sweep(args.ngspice, args.template, args.output, args.frequency, args.levels)


if __name__ == "__main__":
    main()
