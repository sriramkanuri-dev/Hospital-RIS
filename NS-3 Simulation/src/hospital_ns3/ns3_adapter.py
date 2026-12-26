"""Pass static channel gains from the Python model to ns-3 packet scenarios."""
import argparse
import csv
import json
import math
import os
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
                                text=True, capture_output=True, timeout=max(60, duration * 3),
                                env=_subprocess_env(False))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return {"scenario": name, "propagation": mode, "ris_code": code, "selected_codes": selected_codes, "seed": seed,
            "duration_s": duration, "interval_s": interval, "realtime": realtime,
            **json.loads(result.stdout)}


def _subprocess_env(server_arp_prefill):
    """Return runtime library paths and optional managed-network settings."""
    env = os.environ.copy()
    ns_root = Path(__file__).resolve().parents[2]
    library_dirs = [ns_root / "build/recovery-library-v2/lib",
                    ns_root / "vendor/ns-3.44-src/build/lib"]
    inherited = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = ":".join(
        [str(path) for path in library_dirs if path.is_dir()] + ([inherited] if inherited else []))
    if server_arp_prefill:
        env["HOSPITAL_PREFILL_SERVER_ARP"] = "1"
    else:
        env.pop("HOSPITAL_PREFILL_SERVER_ARP", None)
    return env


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
                     control_callback=None, control_interval=1.0, tx_power_dbm=None,
                     patient_sampling_intervals=None, patient_sampling_thresholds=None,
                     patient_sampling_cooldowns=None, server_arp_prefill=False,
                     test_drop_first=0, redundant_min_rx_dbm=-79.0,
                     duplicate_icu=False, failover_icu=False,
                     failover_no_delivery_timeout_s=0.25):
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
    initial_priority_tids = {}
    initial_pending_lifetimes = {}
    if settings is not None:
        initial_sim = settings.simulation(seed)
        if simulation_config.adaptive_pending_expiry:
            initial_pending_lifetimes = {pid: simulation_config.deadlines_s[int(patient.priority)]
                                         for pid, patient in initial_sim.patients.items()}
        initial_priority_tids = {pid: (0, 4, 6)[int(patient.priority)]
                                 for pid, patient in initial_sim.patients.items()}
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
    prepared = []
    with tempfile.TemporaryDirectory() as directory:
        for channel_id in sorted(groups):
            group_sensors = [sensors[index] for index in groups[channel_id]["sensors"]]
            group_aps = [aps[index] for index in groups[channel_id]["aps"]]
            if not group_sensors or not group_aps:
                continue
            local_ap = {(ward_id, ap_id): index for index, (ward_id, ap_id, _)
                        in enumerate(group_aps)}
            geometry = Path(directory) / f"geometry-{channel_id}.txt"
            event_path = Path(directory) / f"packet-events-{channel_id}.csv"
            with geometry.open("w") as file:
                print(len(group_sensors), len(group_aps), file=file)
                for ward_id, bed_position, position in group_sensors:
                    ap_id = association[(ward_id, bed_position)]
                    enabled = int(bed_ids[(ward_id, bed_position)] not in (inactive_patients or set()))
                    patient_id = bed_ids[(ward_id, bed_position)]
                    sample_interval = (patient_sampling_intervals or {}).get(
                        patient_id, (sampling_intervals or {}).get(ward_id, interval))
                    threshold = (patient_sampling_thresholds or {}).get(patient_id, 0.)
                    cooldown = (patient_sampling_cooldowns or {}).get(patient_id, .05)
                    initial_tid = initial_priority_tids.get(patient_id, 0)
                    print(*position, local_ap[(ward_id, ap_id)], enabled, sample_interval, ward_id,
                          threshold, cooldown, initial_tid, initial_pending_lifetimes.get(patient_id, 0.), file=file)
                for ward_id, _, position in group_aps:
                    print(*position, 0, 1, interval, ward_id, file=file)
                nodes = [(ward_id, position) for ward_id, _, position in group_sensors]
                nodes += [(ward_id, position) for ward_id, _, position in group_aps]
                for source, (source_ward, point) in enumerate(nodes):
                    for target in range(source + 1, len(nodes)):
                        target_ward, endpoint = nodes[target]
                        if (source < len(group_sensors) and target >= len(group_sensors)
                                and source_ward == target_ward):
                            # Geometry code -1 is the direct path. The selected
                            # passive RIS phase is carried separately as I rows.
                            ward_id, bed_position, _ = group_sensors[source]
                            ap_index = target - len(group_sensors)
                            ap_id = group_aps[ap_index][1]
                            loss_db = -10 * np.log10(max(abs(_path(
                                point, endpoint, LIGHT_SPEED / radio.communication_hz)) ** 2, 1e-20))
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
                for ward_id in sorted({ward for ward, _, _ in group_sensors}):
                    print('I', ward_id, selected_codes[ward_id], file=file)
            configured_power_dbm=(10*np.log10(radio.sensor_power_w/1e-3) if tx_power_dbm is None else float(tx_power_dbm))
            command = [str(binary.resolve()), f"--input={geometry}",
                                     f"--profile={profile}", f"--seed={seed}",
                                     f"--duration={duration}", f"--interval={interval}",
                                     f"--bytes={simulation_config.packet_bits // 8}",
                                     f"--powerDbm={configured_power_dbm}",
                                     f"--redundantMinRxDbm={float(redundant_min_rx_dbm)}",
                                     f"--mode={'realtime' if realtime else 'offline'}",
                                     *(["--duplicateIcu=1"] if duplicate_icu else []),
                                     *(["--failoverIcu=1"] if failover_icu else []),
                                     *([f"--failoverNoDeliveryTimeout={float(failover_no_delivery_timeout_s)}"]
                                       if failover_icu else []),
                                     f"--staggerFraction={stagger_fraction}",
                                     # Adaptive samples share the Python simulator's
                                     # event-decision grid. The packet interval remains
                                     # patient-specific and is not replaced by this tick.
                                     f"--samplingQuantum={simulation_config.interval_s if control_callback is not None else 0.0}",
                                     f"--adaptiveBackpressure={int(bool(simulation_config.adaptive_backpressure))}",
                                     *([f"--testDropFirst={int(test_drop_first)}"] if test_drop_first else []),
                                     *([f"--nakagamiM={simulation_config.dynamic_nakagami_m}"]
                                       if getattr(simulation_config, "dynamic_nakagami_m", 0.) > 0 else []),
                                     *([f"--eventFile={event_path}"] if packet_event_dir is not None else [])]
            # Diagnostic hook: extra ns-3 attribute defaults (e.g. --ns3::ArpCache::DeadTimeout=1s)
            # for sensitivity studies only. Empty by default, so recorded behaviour is unchanged.
            command.extend(os.environ.get("HOSPITAL_NS3_EXTRA_ARGS", "").split())
            prepared.append((channel_id, group_sensors, group_aps, command, event_path))
            continue
        if control_callback is None:
            # Historical mode: isolated sequential runs, exactly as before.
            completed = {channel_id: subprocess.run(command, text=True, capture_output=True,
                                                    timeout=max(60, duration * 3),
                                                    env=_subprocess_env(server_arp_prefill))
                         for channel_id, _, _, command, _ in prepared}
            ticks = {}
        else:
            completed, ticks = _run_controlled_groups(prepared, control_callback, control_interval,
                                                      duration, bed_ids, association,
                                                      _subprocess_env(server_arp_prefill))
        final_association = {}
        for channel_id, group_sensors, group_aps, command, event_path in prepared:
            result = completed[channel_id]
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or result.stdout.strip())
            payload = json.loads(result.stdout)
            if packet_event_dir is not None:
                destination = packet_event_dir / (
                    f"{name}-{mode}-code{_code_label(code)}-seed{seed}-channel{channel_id}.csv")
                with event_path.open(newline="") as source, destination.open("w", newline="") as target:
                    reader = csv.DictReader(source)
                    fields = ["event", "station", "sequence", "ward", "bed_position", "patient_id",
                              "generation_s", "server_receive_s", "age_s", "tx_power_dbm",
                              "event_time_s", "leg", "ap_index", "detail"]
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
                payload["controller_ticks"] = ticks.get(channel_id, 0)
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
            payload["per_patient_radio"] = [
                {**item, "patient_id": bed_ids[(group_sensors[int(item["station"])][0],
                                                 group_sensors[int(item["station"])][1])],
                 "ward": group_sensors[int(item["station"])][0],
                 "ap_id": (group_aps[int(item["ap_index"])][1]
                           if item.get("ap_index") is not None
                           and 0 <= int(item["ap_index"]) < len(group_aps) else None)}
                for item in payload.get("per_station_radio", [])
            ]
            final_association.update({str(row["patient_id"]): int(row["ap_id"])
                                      for row in payload["per_patient_radio"] if row["ap_id"] is not None})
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
            "test_injected_drops": sum(item.get("test_injected_drops", 0) for item in results),
            "rx_sinr_samples": sum(item.get("rx_sinr_samples", 0) for item in results),
            "mean_rx_sinr_linear": (sum(item.get("mean_rx_sinr_linear", 0.) * item.get("rx_sinr_samples", 0)
                                           for item in results if item.get("mean_rx_sinr_linear") is not None)
                                      / max(1, sum(item.get("rx_sinr_samples", 0) for item in results))),
            "per_channel": results,
            "association_mode": association_mode,
            "patient_ap_association": final_association or
                {str(bed_ids[key]): value for key, value in association.items()}}


def _enrich_state(state, group_sensors, group_aps, bed_ids, association):
    """Map station-local ns-3 indices in a tick state to stable hospital identifiers."""
    ap_status = []
    for local, item in enumerate(group_aps):
        ward_id, ap_id, _ = item
        enabled = (bool(state.get('ap_enabled', [1] * len(group_aps))[local])
                   if local < len(state.get('ap_enabled', [])) else True)
        ap_status.append({'ward': ward_id, 'ap_id': ap_id, 'enabled': enabled})
    state['ap_status'] = ap_status
    status_by_ap = {(item['ward'], item['ap_id']): item['enabled'] for item in ap_status}
    def pid(station):
        ward_id, bed_position, _ = group_sensors[int(station)]
        return bed_ids[(ward_id, bed_position)]
    state["per_patient"] = [
        {**item, "patient_id": pid(item["station"]), "ward": group_sensors[int(item["station"])][0],
         "ap_id": (group_aps[int(item["ap_index"])][1] if item.get("ap_index") is not None
                   and 0 <= int(item["ap_index"]) < len(group_aps) else None),
         "ap_available": (status_by_ap.get((group_sensors[int(item["station"])][0],
                          group_aps[int(item["ap_index"])][1]), False)
                          if item.get("ap_index") is not None
                          and 0 <= int(item["ap_index"]) < len(group_aps) else False)}
        for item in state.get("per_station", [])]
    state["ward_ids"] = sorted({ward for ward, _, _ in group_sensors})
    for event in state.get("events", []):
        station = int(event["station"])
        ward_id, bed_position, _ = group_sensors[station]
        event.update(ward=ward_id, bed_position=bed_position, patient_id=bed_ids[(ward_id, bed_position)],
                     kind="packet", evidence="live ns-3 packet event")
    return state


def _station_action(action, group_sensors, group_aps, bed_ids):
    """Translate patient-keyed controls into this group's station-local maps."""
    action = dict(action or {})
    station_of = {bed_ids[(ward_id, bed_position)]: index
                  for index, (ward_id, bed_position, _) in enumerate(group_sensors)}
    for source, target in (("patient_tx_power_dbm", "station_tx_power_dbm"),
                           ("patient_enabled", "station_enabled"),
                           ("patient_reassociate", "station_reassociate"),
                           ("patient_sampling_intervals_s", "station_sampling_intervals_s"),
                           ("patient_sampling_thresholds_s", "station_sampling_thresholds_s"),
                           ("patient_sampling_cooldowns_s", "station_sampling_cooldowns_s"),
                           ("patient_pending_lifetimes_s", "station_pending_lifetimes_s"),
                           ("patient_packet_caps", "station_packet_caps"),
                           ("patient_service_bps", "station_service_bps"),
                           ("patient_service_queue_limits", "station_service_queue_limits"),
                           ("patient_priority_tids", "station_priority_tids")):
        values = action.pop(source, None)
        if values:
            mapped = {}
            for key, value in values.items():
                patient_id = int(key)
                if patient_id not in station_of:
                    continue
                numeric = float(value)
                if source == "patient_packet_caps" and (
                        not math.isfinite(numeric) or numeric < 0 or numeric > 1_000_000
                        or not numeric.is_integer()):
                    raise ValueError("patient packet caps must be finite nonnegative integers")
                mapped[str(station_of[patient_id])] = numeric
            if mapped:
                action[target] = mapped
    ap_index_of = {(ward_id, ap_id): index for index, (ward_id, ap_id, _) in enumerate(group_aps)}
    shadowing = action.pop("patient_link_shadowing_db", None)
    if shadowing:
        # Dynamic scenario: "patient:ap" -> station*1000 + group-local AP index.
        encoded = {}
        for key, value in shadowing.items():
            patient_id, ap_id = (int(part) for part in key.split(":"))
            if patient_id not in station_of:
                continue
            ward_id = group_sensors[station_of[patient_id]][0]
            local = ap_index_of.get((ward_id, ap_id))
            if local is not None:
                encoded[str(station_of[patient_id] * 1000 + local)] = round(float(value), 3)
        if encoded:
            action["link_shadowing_gain_db"] = encoded
    availability = action.pop("hospital_ap_enabled", None)
    if availability:
        local_enabled = {}
        for key, value in availability.items():
            ward_id, ap_id = (int(part) for part in key.split(":"))
            local = ap_index_of.get((ward_id, ap_id))
            if local is not None:
                local_enabled[str(local)] = 1. if value else 0.
        if local_enabled:
            action["ap_enabled"] = local_enabled
    requested = action.pop("patient_ap_association", None)
    if requested:
        station_targets = {}
        ap_index = {(ward_id, ap_id): index for index, (ward_id, ap_id, _)
                    in enumerate(group_aps)}
        for patient_id, ap_id in requested.items():
            patient_id = int(patient_id)
            if patient_id not in station_of:
                continue
            ward_id = group_sensors[station_of[patient_id]][0]
            target = ap_index.get((ward_id, int(ap_id)))
            if target is not None:
                station_targets[str(station_of[patient_id])] = target
        if station_targets:
            action["station_ap_association"] = station_targets
    return action


def _validate_channel_barrier(expected_channels, states):
    """Reject partial or time-skewed hospital controller observations."""
    missing = set(expected_channels) - set(states)
    if missing:
        raise RuntimeError(f"channel-group barrier missing groups: {sorted(missing)}")
    times = {round(float(state["time_s"]), 9) for state in states.values()}
    if len(times) != 1:
        raise RuntimeError(f"channel groups lost tick synchronization: {sorted(times)}")


def ns3_attribute_args():
    """Optional ns-3 global attribute overrides (e.g. RTS/CTS threshold, MAC retry limit).

    Read from ``HOSPITAL_NS3_ATTRIBUTES`` (whitespace-separated ``ns3::Class::Attribute=value``).
    Empty by default, so the historical MAC configuration is unchanged.
    """
    values = os.environ.get("HOSPITAL_NS3_ATTRIBUTES", "").split()
    for value in values:
        if not value.startswith("ns3::") or "=" not in value:
            raise ValueError(f"invalid ns-3 attribute override: {value!r}")
    return [f"--{value}" for value in values]


def _die_with_parent():
    """Linux: deliver SIGKILL to an ns-3 child if its controller process dies."""
    try:
        import ctypes, signal
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass



def _read_control(sock):
    """Read from the controller socketpair with read(2), not recv(2).

    Identical on a connected stream socket; seccomp sandboxes that filter socket
    syscalls (Codex workspace-write returned EPERM for send/recv) permit it.
    """
    while True:
        try:
            return os.read(sock.fileno(), 1 << 20)
        except InterruptedError:
            continue


def _write_control(sock, data):
    view = memoryview(data)
    while view:
        try:
            written = os.write(sock.fileno(), view)
        except InterruptedError:
            continue
        view = view[written:]

def _run_controlled_groups(prepared, control_callback, control_interval, duration, bed_ids, association,
                           env=None):
    """Run every channel group as one persistent ns-3 process, concurrently.

    All groups tick at the same simulated times. At each tick the adapter waits
    until every live group has reported (a barrier), then calls the controller
    once per group with ``state["hospital_states"]`` holding all groups' states,
    so a hospital-wide controller (e.g. MAHDRL) observes every ward at the same
    instant. Wi-Fi MAC, queues and associations persist inside each process.
    """
    procs = {}
    try:
        for channel_id, group_sensors, group_aps, command, _ in prepared:
            parent, child = socket.socketpair()
            full = command + ns3_attribute_args() + [f"--controlFd={child.fileno()}",
                                                     f"--controlInterval={control_interval}"]
            # The final per-station JSON can exceed the OS pipe buffer. A child
            # blocked writing stdout cannot close its control socket, so the
            # final barrier would otherwise wait forever. Keep stdout in a
            # temporary file and read it after the child exits.
            stdout_file = tempfile.TemporaryFile(mode="w+t")
            try:
                process = subprocess.Popen(full, text=True, stdout=stdout_file, stderr=subprocess.PIPE,
                                           pass_fds=(child.fileno(),), preexec_fn=_die_with_parent, env=env)
            except BaseException:
                stdout_file.close()
                raise
            child.close()
            procs[channel_id] = {"process": process, "socket": parent, "sensors": group_sensors,
                                 "aps": group_aps,
                                 "command": full, "buffer": bytearray(), "ticks": 0, "eof": False,
                                 "stdout_file": stdout_file}
        live = set(procs)
        while live:
            states = {}
            for channel_id in sorted(live):
                item = procs[channel_id]
                while b"\n" not in item["buffer"]:
                    raw = _read_control(item["socket"])
                    if not raw:
                        item["eof"] = True
                        break
                    item["buffer"].extend(raw)
                if b"\n" not in item["buffer"]:
                    continue
                line, _, rest = bytes(item["buffer"]).partition(b"\n")
                item["buffer"] = bytearray(rest)
                states[channel_id] = _enrich_state(json.loads(line.decode("utf-8")), item["sensors"],
                                                   item["aps"], bed_ids, association)
            # Clean completion occurs after all processes have crossed the
            # same final barrier and then reach Simulator::Stop.  EOF is
            # acceptable only when every child exited successfully and
            # reported the same number of controller ticks.
            if not states and all(item["eof"] for item in procs.values()):
                for item in procs.values():
                    item["process"].wait(timeout=max(60, duration * 3))
                exits = {item["process"].returncode for item in procs.values()}
                tick_counts = {item["ticks"] for item in procs.values()}
                if exits == {0} and len(tick_counts) == 1:
                    break
            # A barrier is valid only if every configured channel group reports
            # this tick.  Silently shrinking ``live`` after a child exits would
            # let the remaining groups advance without hospital-wide state.
            try:
                _validate_channel_barrier(procs, states)
            except RuntimeError as error:
                details = []
                for channel_id in sorted(set(procs) - set(states)):
                    item = procs[channel_id]
                    code = item["process"].poll()
                    detail = f"group {channel_id}: exit={code}, ticks={item['ticks']}"
                    if code is not None and item["process"].stderr:
                        diagnostic = item["process"].stderr.read().strip()
                        if diagnostic:
                            detail += f", stderr={diagnostic[-800:]}"
                    details.append(detail)
                suffix = ("; " + "; ".join(details)) if details else ""
                raise RuntimeError(f"channel-group barrier rejected: {error}{suffix}") from error
            live = set(states)
            for channel_id in sorted(states):
                state = states[channel_id]
                state["hospital_states"] = states
                action = _station_action(control_callback(state, channel_id), procs[channel_id]["sensors"],
                                         procs[channel_id]["aps"], bed_ids)
                procs[channel_id]["ticks"] += 1
                _write_control(procs[channel_id]["socket"],
                               (json.dumps(action, separators=(",", ":")) + "\n").encode())
            # Break the states <-> state["hospital_states"] reference cycle and drop the
            # event batches now that every controller call for this tick has returned.
            # Left in place, each tick's parsed state (about 4.6 MiB for 110 sensors at a
            # 10 s tick) survived until a rare full GC and memory grew linearly.
            for state in states.values():
                state.pop("hospital_states", None)
                state.pop("events", None)
            states = None
        completed = {}
        for channel_id, item in procs.items():
            _, stderr = item["process"].communicate(timeout=max(60, duration * 3))
            item["stdout_file"].seek(0)
            stdout = item["stdout_file"].read()
            completed[channel_id] = subprocess.CompletedProcess(item["command"], item["process"].returncode,
                                                                stdout, stderr)
        return completed, {channel_id: item["ticks"] for channel_id, item in procs.items()}
    finally:
        for item in procs.values():
            item["socket"].close()
            if item["process"].poll() is None:
                item["process"].kill()
                item["process"].wait()
            item["stdout_file"].close()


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
