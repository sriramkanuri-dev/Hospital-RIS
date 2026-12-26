"""Pass static channel gains from the Python model to ns-3 packet scenarios."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from .benchmark import scenario
from .radio import LIGHT_SPEED, WardRadio, _path
from .settings import HospitalSettings
from .topology import HospitalTopology


def run(name, mode, code, profile, seed, duration, interval, realtime, binary, settings=None):
    config, simulation_config, radio = ((settings.topology, settings.network, settings.radio)
                                        if settings is not None else scenario(name))
    topology = HospitalTopology(config)
    sensors = [(ward.id, bed.sensor) for ward in topology.wards for bed in ward.beds]
    aps = [(ward.id, position) for ward in topology.wards for position in ward.access_points.values()]
    nodes = sensors + aps
    edges = {}
    association = []
    selected_codes = {}
    usage = np.zeros(len(aps))
    for ward in topology.wards:
        channel = WardRadio(ward, radio)
        selected_code = code
        if code == -1:
            selected_code = channel.coverage_code(mode)
        selected_codes[ward.id] = selected_code
        if not 0 <= selected_code < len(channel.codebook):
            raise ValueError("RIS code outside selected scenario's codebook")
        gains = np.abs(channel.communication(selected_code, mode)) ** 2
        ward_aps = [i for i, item in enumerate(aps) if item[0] == ward.id]
        indices = [i for i, item in enumerate(sensors) if item[0] == ward.id]
        for index, values in zip(indices, gains):
            local = int(np.argmax(values / (1. + usage[ward_aps])))
            selected = ward_aps[local]
            usage[selected] += 1
            association.append(selected)
            for ap, gain in zip(ward_aps, values):
                edges[index, len(sensors) + ap] = float(gain)
    with tempfile.TemporaryDirectory() as directory:
        geometry = Path(directory) / "geometry.txt"
        with geometry.open("w") as file:
            print(len(sensors), len(aps), file=file)
            for index, (_, position) in enumerate(nodes):
                print(*position, association[index] if index < len(sensors) else 0, file=file)
            for source, (ward, point) in enumerate(nodes):
                for target in range(source + 1, len(nodes)):
                    target_ward, endpoint = nodes[target]
                    gain = edges.get((source, target))
                    if gain is None:
                        gain = abs(_path(point, endpoint, LIGHT_SPEED / radio.communication_hz)) ** 2
                        if ward != target_ward:
                            gain *= 10 ** (-radio.interward_wall_db / 10)
                    loss_db = -10 * np.log10(max(gain, 1e-20))
                    print(source, target, loss_db, file=file)
        result = subprocess.run([str(binary.resolve()), f"--input={geometry}", f"--profile={profile}",
                                 f"--seed={seed}", f"--duration={duration}", f"--interval={interval}",
                                 f"--bytes={simulation_config.packet_bits // 8}",
                                 f"--powerDbm={10 * np.log10(radio.sensor_power_w / 1e-3)}",
                                 f"--mode={'realtime' if realtime else 'offline'}"],
                                text=True, capture_output=True, timeout=max(60, duration * 3))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return {"scenario": name, "propagation": mode, "ris_code": code, "selected_codes": selected_codes, "seed": seed,
            "duration_s": duration, "interval_s": interval, "realtime": realtime,
            **json.loads(result.stdout)}


def run_channel_plan(name, channels, mode, code, profile, seed, duration, interval,
                     realtime, binary, settings=None, objective=None, packet_event_dir=None,
                     stagger_fraction=0.9):
    """Run the ns-3 packet scenario with one radio channel per ward group.

    The original validator puts every station on one channel, which is the
    historical single-channel model. The deployment assigns ward *w* to channel
    ``(w - 1) mod channels``, so the matched experiment partitions the wards and
    runs one isolated ns-3 instance per group. Summing the per-group counters is
    the packet-level equivalent of the channel plan.

    The traffic interval is also a protocol parameter: the measured workload
    generates about one sample per patient per 0.25 s, while the historical
    validator used 0.05 s. Running both makes the offered-load effect explicit.
    """
    config, simulation_config, radio = ((settings.topology, settings.network, settings.radio)
                                        if settings is not None else scenario(name))
    topology = HospitalTopology(config)
    bed_ids = {(ward.id, bed_position): bed.id for ward in topology.wards
               for bed_position, bed in enumerate(ward.beds)}
    if packet_event_dir is not None:
        packet_event_dir = Path(packet_event_dir)
        packet_event_dir.mkdir(parents=True, exist_ok=True)

    sensors = []   # (ward_id, bed_position, position)
    aps = []       # (ward_id, ap_id, position)
    gains = {}
    association = {}
    selected_codes = {}
    for ward in topology.wards:
        channel = WardRadio(ward, radio)
        selected = channel.coverage_code(mode, objective=objective) if code == -1 else code
        selected_codes[ward.id] = selected
        if not 0 <= selected < len(channel.codebook):
            raise ValueError("RIS code outside selected scenario's codebook")
        local_gains = np.abs(channel.communication(selected, mode)) ** 2
        usage = np.zeros(len(ward.access_points))
        ap_ids = list(ward.access_points)
        for bed_position, bed in enumerate(ward.beds):
            sensors.append((ward.id, bed_position, bed.sensor))
            local = int(np.argmax(local_gains[bed_position] / (1. + usage)))
            usage[local] += 1
            association[(ward.id, bed_position)] = ap_ids[local]
        gains[ward.id] = local_gains
        for ap_id, position in ward.access_points.items():
            aps.append((ward.id, ap_id, position))

    groups = {}
    for index, (ward_id, _, _) in enumerate(sensors):
        groups.setdefault((ward_id - 1) % channels, {"sensors": [], "aps": []})
        groups[(ward_id - 1) % channels]["sensors"].append(index)
    for index, (ward_id, _, _) in enumerate(aps):
        groups[(ward_id - 1) % channels]["aps"].append(index)

    results = []
    with tempfile.TemporaryDirectory() as directory:
        for channel_id in sorted(groups):
            group_sensors = [sensors[index] for index in groups[channel_id]["sensors"]]
            group_aps = [aps[index] for index in groups[channel_id]["aps"]]
            if not group_sensors or not group_aps:
                continue
            geometry = Path(directory) / f"geometry-{channel_id}.txt"
            event_path = Path(directory) / f"packet-events-{channel_id}.csv"
            with geometry.open("w") as file:
                print(len(group_sensors), len(group_aps), file=file)
                local_ap = {(ward_id, ap_id): index for index, (ward_id, ap_id, _)
                            in enumerate(group_aps)}
                for ward_id, bed_position, position in group_sensors:
                    ap_id = association[(ward_id, bed_position)]
                    print(*position, local_ap[(ward_id, ap_id)], file=file)
                for _, _, position in group_aps:
                    print(*position, 0, file=file)
                nodes = [(ward_id, position) for ward_id, _, position in group_sensors]
                nodes += [(ward_id, position) for ward_id, _, position in group_aps]
                for source, (source_ward, point) in enumerate(nodes):
                    for target in range(source + 1, len(nodes)):
                        target_ward, endpoint = nodes[target]
                        if (source < len(group_sensors) and target >= len(group_sensors)
                                and source_ward == target_ward):
                            # Sensor to AP inside the same ward: use the RIS gain.
                            ward_id, bed_position, _ = group_sensors[source]
                            ap_index = target - len(group_sensors)
                            ap_id = group_aps[ap_index][1]
                            gain = float(gains[ward_id][bed_position][ap_id - 1])
                        else:
                            gain = abs(_path(
                                point, endpoint, LIGHT_SPEED / radio.communication_hz)) ** 2
                            if source_ward != target_ward:
                                gain *= 10 ** (-radio.interward_wall_db / 10)
                        loss_db = -10 * np.log10(max(gain, 1e-20))
                        print(source, target, loss_db, file=file)
            result = subprocess.run([str(binary.resolve()), f"--input={geometry}",
                                     f"--profile={profile}", f"--seed={seed}",
                                     f"--duration={duration}", f"--interval={interval}",
                                     f"--bytes={simulation_config.packet_bits // 8}",
                                     f"--powerDbm={10 * np.log10(radio.sensor_power_w / 1e-3)}",
                                     f"--mode={'realtime' if realtime else 'offline'}",
                                     f"--staggerFraction={stagger_fraction}",
                                     *([f"--eventFile={event_path}"] if packet_event_dir is not None else [])],
                                    text=True, capture_output=True,
                                    timeout=max(60, duration * 3))
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or result.stdout.strip())
            payload = json.loads(result.stdout)
            if packet_event_dir is not None:
                destination = packet_event_dir / (
                    f"{name}-{mode}-code{code}-seed{seed}-channel{channel_id}.csv")
                with event_path.open(newline="") as source, destination.open("w", newline="") as target:
                    reader = csv.DictReader(source)
                    fields = ["event", "station", "sequence", "ward", "bed_position", "patient_id",
                              "generation_s", "server_receive_s", "age_s"]
                    writer = csv.DictWriter(target, fieldnames=fields)
                    writer.writeheader()
                    for row in reader:
                        station = int(row["station"])
                        ward_id, bed_position, _ = group_sensors[station]
                        row.update(ward=ward_id, bed_position=bed_position,
                                   patient_id=bed_ids[(ward_id, bed_position)])
                        writer.writerow({key: row.get(key, "") for key in fields})
                payload["packet_events_csv"] = str(destination)
            payload["channel"] = channel_id
            payload["wards"] = sorted({ward_id for ward_id, _, _ in group_sensors})
            results.append(payload)

    generated = sum(item["generated"] for item in results)
    received = sum(item["received"] for item in results)
    stations = sum(item["stations"] for item in results)
    age_integral = sum(item["mean_aoi_s"] * item["stations"] for item in results)
    delay_integral = sum(item["mean_delay_s"] * item["received"] for item in results
                         if item["mean_delay_s"] is not None)
    return {"scenario": name, "propagation": mode, "ris_code": code,
            "ris_objective": objective or radio.code_objective, "seed": seed,
            "duration_s": duration, "interval_s": interval, "realtime": realtime,
            "profile": profile, "channels": channels,
            "selected_codes": selected_codes,
            "stations": stations, "aps": sum(item["aps"] for item in results),
            "generated": generated, "received": received,
            "pdr": received / max(generated, 1),
            "goodput_bps": sum(item["goodput_bps"] for item in results),
            "mean_aoi_s": age_integral / max(stations, 1),
            "mean_delay_s": delay_integral / max(received, 1),
            "mac_failed_data_attempts": sum(item["mac_failed_data_attempts"]
                                            for item in results),
            "mac_final_data_failures": sum(item["mac_final_data_failures"]
                                           for item in results),
            "per_channel": results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="B")
    parser.add_argument("--profile", choices=("pi4", "wifi6"), default="pi4")
    parser.add_argument("--mode", choices=("direct", "blocked", "reflected", "combined"), default="reflected")
    parser.add_argument("--code", type=int, default=1)
    parser.add_argument("--seed", type=int, default=801)
    parser.add_argument("--duration", type=float, default=8.)
    parser.add_argument("--interval", type=float, default=.05)
    parser.add_argument("--realtime", action="store_true")
    parser.add_argument("--binary", type=Path, default=Path("runs/ns3/hospital-ns3"))
    parser.add_argument("--config", type=Path,
                        help="Use an explicit heterogeneous hospital configuration")
    parser.add_argument("--channels", type=int, default=0,
                        help="0 keeps the single-channel historical run; N runs the "
                             "(w-1) mod N channel plan as N isolated ns-3 instances")
    args = parser.parse_args()
    settings = HospitalSettings.load(args.config) if args.config else None
    name = "custom-config" if settings is not None else args.scenario
    if args.channels:
        payload = run_channel_plan(name, args.channels, args.mode, args.code,
                                   args.profile, args.seed, args.duration, args.interval,
                                   args.realtime, args.binary, settings)
    else:
        payload = run(name, args.mode, args.code, args.profile, args.seed,
                      args.duration, args.interval, args.realtime, args.binary, settings)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
