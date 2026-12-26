"""Pass static channel gains from the Python model to ns-3 packet scenarios."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import socket
import tempfile

import numpy as np

from wardrl.hospital.benchmark import scenario
from wardrl.hospital.radio import LIGHT_SPEED, WardRadio, _path
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.topology import HospitalTopology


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


def _code_label(code):
    """File-name-safe RIS code label.

    A single code keeps the historical form (``-1``, ``3``). A per-ward mapping
    used to be written as a Python dict repr (spaces, braces and colons), which
    is not portable to Windows/WSL drives; it becomes ``ward1-7_ward2-7_...``.
    """
    if isinstance(code, dict):
        return "_".join(f"ward{int(ward)}-{int(value)}" for ward, value in sorted(code.items()))
    return str(code)


def run_channel_plan(name, channels, mode, code, profile, seed, duration, interval,
                     realtime, binary, settings=None, objective=None, packet_event_dir=None,
                     stagger_fraction=0.9, association_mode="balanced", previous_association=None, inactive_patients=None, sampling_intervals=None,
                     control_callback=None, control_interval=1.0, tx_power_dbm=None):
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
    gains_by_code = {}
    association = {}
    selected_codes = {}
    for ward in topology.wards:
        channel = WardRadio(ward, radio)
        ward_code = (code.get(ward.id, -1) if isinstance(code, dict) else code)
        selected = channel.coverage_code(mode, objective=objective) if ward_code == -1 else int(ward_code)
        selected_codes[ward.id] = selected
        if not 0 <= selected < len(channel.codebook):
            raise ValueError("RIS code outside selected scenario's codebook")
        local_gains = np.abs(channel.communication(selected, mode)) ** 2
        usage = np.zeros(len(ward.access_points))
        ap_ids = list(ward.access_points)
        for bed_position, bed in enumerate(ward.beds):
            sensors.append((ward.id, bed_position, bed.sensor))
            utility = local_gains[bed_position] / (1. + usage)
            ward_assoc = association_mode.get(ward.id, "balanced") if isinstance(association_mode, dict) else association_mode
            if ward_assoc == "sinr":
                local = int(np.argmax(local_gains[bed_position] / (1. + .25 * usage)))
            elif ward_assoc == "sticky":
                local = int(np.argmax(utility))
                previous_id = (previous_association or {}).get(bed.id)
                if previous_id in ap_ids:
                    old = ap_ids.index(previous_id)
                    if utility[old] >= utility[local] * 10 ** (-3.0 / 10):
                        local = old
            else:
                local = int(np.argmax(utility))
            usage[local] += 1
            association[(ward.id, bed_position)] = ap_ids[local]
        gains[ward.id] = local_gains
        gains_by_code[ward.id] = [np.abs(channel.communication(c, mode)) ** 2
                                  for c in range(len(channel.codebook))]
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
                    enabled = int(bed_ids[(ward_id, bed_position)] not in (inactive_patients or set()))
                    sample_interval = (sampling_intervals or {}).get(ward_id, interval)
                    print(*position, local_ap[(ward_id, ap_id)], enabled, sample_interval, ward_id, file=file)
                for ward_id, _, position in group_aps:
                    print(*position, 0, 1, interval, ward_id, file=file)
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
                            selected_gain = float(gains[ward_id][bed_position][ap_id - 1])
                            loss_db = -10 * np.log10(max(selected_gain, 1e-20))
                            print(source, target, -1, loss_db, file=file)
                            for ris_code, code_gains in enumerate(gains_by_code[ward_id]):
                                code_loss = -10*np.log10(max(float(code_gains[bed_position][ap_id-1]),1e-20))
                                print(source,target,ris_code,code_loss,file=file)
                            continue
                        else:
                            gain = abs(_path(
                                point, endpoint, LIGHT_SPEED / radio.communication_hz)) ** 2
                            if source_ward != target_ward:
                                gain *= 10 ** (-radio.interward_wall_db / 10)
                        loss_db = -10 * np.log10(max(gain, 1e-20))
                        print(source, target, -1, loss_db, file=file)
            configured_power_dbm=(10*np.log10(radio.sensor_power_w/1e-3) if tx_power_dbm is None else float(tx_power_dbm))
            command = [str(binary.resolve()), f"--input={geometry}",
                                     f"--profile={profile}", f"--seed={seed}",
                                     f"--duration={duration}", f"--interval={interval}",
                                     f"--bytes={simulation_config.packet_bits // 8}",
                                     f"--powerDbm={configured_power_dbm}",
                                     f"--mode={'realtime' if realtime else 'offline'}",
                                     f"--staggerFraction={stagger_fraction}",
                                     *([f"--eventFile={event_path}"] if packet_event_dir is not None else [])]
            if control_callback is not None:
                # Keep one ns-3 process alive for the entire channel run. The
                # inherited local socket pauses simulated time only at scheduled
                # controller barriers; Wi-Fi MAC/association/queue objects persist.
                parent, child = socket.socketpair()
                controller_tick_count = 0
                command.extend([f"--controlFd={child.fileno()}",
                                f"--controlInterval={control_interval}"])
                try:
                    process = subprocess.Popen(command, text=True, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, pass_fds=(child.fileno(),))
                    child.close()
                    assert process.stdout is not None
                    while process.poll() is None:
                        # The ns-3 child uses this same full-duplex descriptor;
                        # recv a complete state line without polling experiment logs.
                        message = bytearray()
                        while not message.endswith(b"\n"):
                            raw = parent.recv(65536)
                            if not raw: break
                            message.extend(raw)
                        if message[-1:] != b"\n": break
                        state = json.loads(message.decode("utf-8"))
                        state["per_patient"] = [
                            {**item,
                             "patient_id": bed_ids[(group_sensors[int(item["station"])][0],
                                                     group_sensors[int(item["station"])][1])],
                             "ward": group_sensors[int(item["station"])][0]}
                            for item in state.get("per_station", [])
                        ]
                        state["ward_ids"] = sorted({ward for ward,_,_ in group_sensors})
                        for event in state.get("events", []):
                            station=int(event["station"])
                            ward_id,bed_position,_=group_sensors[station]
                            event.update(ward=ward_id,bed_position=bed_position,
                                patient_id=bed_ids[(ward_id,bed_position)],kind="packet",
                                evidence="live ns-3 packet event")
                        action = control_callback(state, channel_id) or {}
                        # Do not retain full per-patient snapshots here. The
                        # controller callback consumes them synchronously; raw
                        # packet CSVs and compact JSONL actions are the durable
                        # evidence. This keeps RAM independent of tick count.
                        controller_tick_count += 1
                        parent.sendall((json.dumps(action, separators=(",", ":"))+"\n").encode())
                    stdout, stderr = process.communicate(timeout=max(60, duration * 3))
                    result = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
                finally:
                    parent.close()
                    if child.fileno() >= 0: child.close()
            else:
                result = subprocess.run(command, text=True, capture_output=True,
                                        timeout=max(60, duration * 3))
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or result.stdout.strip())
            payload = json.loads(result.stdout)
            if packet_event_dir is not None:
                destination = packet_event_dir / (
                    f"{name}-{mode}-code{_code_label(code)}-seed{seed}-channel{channel_id}.csv")
                with event_path.open(newline="") as source, destination.open("w", newline="") as target:
                    reader = csv.DictReader(source)
                    fields = ["event", "station", "sequence", "ward", "bed_position", "patient_id",
                              "generation_s", "server_receive_s", "age_s", "tx_power_dbm"]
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
            if control_callback is not None:
                payload["controller_ticks"] = controller_tick_count
            payload["wards"] = sorted({ward_id for ward_id, _, _ in group_sensors})
            # Map ns-3 MonitorSnifferRx data-frame samples back to stable
            # hospital patient identifiers. The C++ trace filters to uplink
            # data frames received by each station's associated AP.
            payload["per_patient_sinr"] = [
                {"patient_id": bed_ids[(group_sensors[int(item["station"])][0],
                                         group_sensors[int(item["station"])][1])],
                 "ward": group_sensors[int(item["station"])][0],
                 "samples": int(item["samples"]),
                 "mean_linear": item["mean_linear"]}
                for item in payload.get("per_station_sinr", [])
            ]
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
            "rx_sinr_samples": sum(item.get("rx_sinr_samples", 0) for item in results),
            "mean_rx_sinr_linear": (sum(item.get("mean_rx_sinr_linear", 0.) * item.get("rx_sinr_samples", 0)
                                           for item in results if item.get("mean_rx_sinr_linear") is not None)
                                      / max(1, sum(item.get("rx_sinr_samples", 0) for item in results))),
            "per_channel": results,
            "association_mode": association_mode,
            "patient_ap_association": {str(bed_ids[key]): value for key, value in association.items()}}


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
