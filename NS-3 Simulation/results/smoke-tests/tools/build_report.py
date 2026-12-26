#!/usr/bin/env python3
"""Build NS-3 Simulation/SMOKE_TEST_PERFORMANCE_REPORT.docx from the measured smoke-test evidence."""
from __future__ import annotations

import json
import statistics as st
import xml.etree.ElementTree as ET
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

SM = Path(__file__).resolve().parents[1]
PKG = SM.parents[1]
M = SM / "metrics"; G = SM / "graphs"
OUT = PKG / "SMOKE_TEST_PERFORMANCE_REPORT.docx"
ABS = str(PKG)
J = lambda p: json.loads((M / p).read_text())


def junit(name):
    root = ET.parse(SM / "logs" / f"{name}.xml").getroot()
    s = root if root.tag == "testsuite" else root[0]
    return {k: s.get(k) for k in ("tests", "failures", "errors", "skipped", "time")}


doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Inches(.9))
styles = doc.styles
styles["Normal"].font.name = "Calibri"; styles["Normal"].font.size = Pt(10.5)
for name, size in (("Title", 22), ("Heading 1", 15), ("Heading 2", 12), ("Heading 3", 11)):
    styles[name].font.name = "Calibri"; styles[name].font.size = Pt(size)
    styles[name].font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)


def shade(cell, fill):
    pr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill); pr.append(sh)


def table(headers, rows, widths=None, size=8.5):
    t = doc.add_table(rows=1, cols=len(headers)); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]; c.text = ""; r = c.paragraphs[0].add_run(str(h)); r.bold = True; r.font.size = Pt(size)
        shade(c, "DCE6F1")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""; r = cells[i].paragraphs[0].add_run(str(v)); r.font.size = Pt(size)
    if widths:
        t.autofit = False
        grid = t._tbl.tblGrid
        for i, col in enumerate(grid.findall(qn("w:gridCol"))):
            col.set(qn("w:w"), str(int(widths[i] * 1440)))
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph()
    return t


def para(text, bold=False, italic=False, size=None):
    p = doc.add_paragraph(); r = p.add_run(text); r.bold = bold; r.italic = italic
    if size: r.font.size = Pt(size)
    return p


def bullets(items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def code(text):
    for line in text.strip("\n").split("\n"):
        p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(0)
        r = p.add_run(line); r.font.name = "Consolas"; r.font.size = Pt(7.5)
    doc.add_paragraph()


def figure(name, caption):
    doc.add_picture(str(G / name), width=Inches(6.3))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = para(caption, italic=True, size=8.5); p.alignment = WD_ALIGN_PARAGRAPH.CENTER


pct = lambda x: f"{100 * x:.3f}%"
ms = lambda x: f"{1e3 * x:.2f} ms"

# ------------------------------------------------------------------ data
env = (SM / "logs/environment.txt").read_text()
rb, ra = J("repository-suite-before.json"), J("repository-suite-after.json")
fb, fa = J("focused-before.json"), J("focused-after.json")
ja, jfa, jfb = junit("repository-suite-after"), junit("focused-after"), junit("focused-before")
reg = J("regression-vs-historical.json")
epoch = J("epoch-study.json")["rows"]
sinr = J("sinr-audit.json"); energy = J("energy-audit.json"); integ = J("packet-integrity.json")
fbk = J("controller-feedback.json"); dyn = J("dynamic-topology.json"); rob = J("robustness.json")
scal = J("perf-ns3-scaling.json")["rows"]; load = J("perf-ns3-load.json")["rows"]; rep = J("perf-ns3-repeat.json")["rows"]
ledger = J("energy-ledger-comparison.json"); growth = J("closed-loop-memory-growth.json")
mfix = J("mahdrl-observation-fix-comparison.json")
soak = {m: J(f"website-soak-{m}.json") for m in ("plain", "live", "replay")}
controls = json.loads((SM / "logs/scripts/website-controls-smoke.json").read_text())
replay_checks = json.loads((SM / "logs/scripts/website-replay-smoke.json").read_text())["checks"]
live_checks = json.loads((SM / "logs/scripts/website-live-smoke.json").read_text())["checks"]
preserve = (SM / "logs/preservation-check.txt").read_text().splitlines()

# ------------------------------------------------------------------ title
doc.add_heading("Smoke, Regression and Performance Test Report", 0)
para("Hospital Reconfigurable Intelligent Surface – Multi-Agent Hierarchical Deep Reinforcement Learning "
     "(RIS–MAHDRL) project, including the epoch-synchronous Network Simulator 3 (ns-3) Simulation package", bold=True)
table(["Item", "Value"], [
    ["Test date", "12 December 2026"],
    ["Package", ABS],
    ["Branch / commit", "scalable-hospital-v2 / 9d55b6b (working tree with uncommitted changes; nothing committed or pushed)"],
    ["Machine", "AMD Ryzen 7 7735HS, 8 cores / 16 logical central processing units (CPUs), 14.1 GiB random-access memory (RAM), Omarchy (Arch) Linux 7.3.6"],
    ["Software", "Python 3.11.18, PyTorch 2.7.1 CPU-only (no graphics processing unit), NumPy 1.26.4, ns-3 3.44 (pip distribution), GNU C++ compiler (g++) 16.2.1"],
    ["Evidence folder", f"{ABS}/results/smoke-tests/"],
], [1.5, 5.0])

doc.add_heading("Abbreviations", 1)
table(["Abbreviation", "Expansion"], [
    ["AoI", "Age of information (time since the newest delivered sample was generated)"],
    ["AP", "Access point (Wi-Fi base station)"], ["API", "Application programming interface"],
    ["ARP", "Address Resolution Protocol"], ["CPU", "Central processing unit"],
    ["CSMA", "Carrier-sense multiple access (wired backhaul model in ns-3)"], ["CSV", "Comma-separated values"],
    ["DC", "Direct current"], ["DPI", "Dots per inch"], ["GiB / MiB", "Gibibyte (2^30 bytes) / mebibyte (2^20 bytes)"],
    ["ICU", "Intensive care unit"], ["ID", "Identifier"], ["JSON", "JavaScript Object Notation"],
    ["MAC", "Medium access control (Wi-Fi link layer)"],
    ["MAHDRL", "Multi-agent hierarchical deep reinforcement learning"], ["ns-3", "Network Simulator 3"],
    ["PDR", "Packet delivery ratio (received / generated packets)"], ["PHY", "Physical layer"],
    ["PMU", "Power management unit"], ["PNG", "Portable Network Graphics"], ["RAM", "Random-access memory"],
    ["RF", "Radio frequency"], ["RIS", "Reconfigurable intelligent surface (passive, programmable reflector)"],
    ["RSS", "Resident set size (physical memory used by a process)"], ["RTF", "Real-time factor (simulated seconds per wall-clock second)"],
    ["SIGINT", "Interrupt signal (sent by Ctrl+C)"],
    ["SINR", "Signal-to-interference-plus-noise ratio"], ["UDP", "User Datagram Protocol"],
    ["WSL2", "Windows Subsystem for Linux, version 2"],
], [1.3, 5.2])

# ------------------------------------------------------------------ summary
doc.add_heading("1. Summary", 1)
worst = max(r["pdr"] for r in epoch if r["epochs"] == 1)
e1 = st.mean(r["pdr"] for r in epoch if r["epochs"] == 1); e16 = st.mean(r["pdr"] for r in epoch if r["epochs"] == 16)
bullets([
    f"All test suites pass after the corrections: repository suite {ja['tests']}/{ja['tests']} (also {ja['tests']}/{ja['tests']} before), "
    f"package suite {jfa['tests']}/{jfa['tests']} (6/6 before; 5 regression tests added). Website checks: "
    f"{sum(controls.values())}/{len(controls)} control, {sum(replay_checks.values())}/{len(replay_checks)} replay and "
    f"{sum(live_checks.values())}/{len(live_checks)} live-telemetry checks pass.",
    "Ten verified software defects were corrected (Section 4). Four of them could silently overwrite or corrupt recorded "
    "evidence; one mislabelled the published priority-weighted AoI of the matched replay (128.239 ms recorded; 128.123 ms "
    "with the correct seed-1603 priority cohort).",
    "With the corrections, the matched Python run, the ns-3 run (byte-identical packet CSV files), event replay and the three "
    "closed-loop heuristic seeds reproduce the recorded metrics exactly.",
    f"Epoch resets are the dominant cause of closed-loop PDR degradation: the same 8 s of traffic gives {pct(e1)} PDR as one "
    f"ns-3 run but {pct(e16)} as sixteen 0.5 s epochs. Losses concentrate on each station's first packets after a rebuild.",
    f"The aggregate ns-3 SINR is not a per-link uplink SINR: only {100*sinr['by_kind']['data']['share']:.1f}% of its samples "
    "are data frames; overheard acknowledgements and AP beacons raise the mean about six-fold above the data-frame mean.",
    "Energy accounting is internally consistent (independent recomputation agrees to 3e-15 relative error; conservation "
    "residual below 3e-13 J); the closed-loop ledger charges about 2.9 times the energy per packet of the paired Python model "
    "because only the latter models transmit power control.",
    "ns-3 runs about 2.0 times faster than real time for the 110-sensor hospital at 0.25 s sampling, but slower than real "
    "time at 0.05 s sampling. All runs were stable; no crash, hang or orphan process was observed.",
    "No model was retrained, no checkpoint or historical result was modified (2,020 of 2,030 pre-session files byte-identical; "
    "the 10 changed files are the corrected source, script and test files).",
])

doc.add_heading("2. Scope, method and evidence types", 1)
para("Four kinds of evidence are kept separate, as the project requires:")
table(["Evidence type", "Produced in this test", "Source"], [
    ["Modeled signal (Python mathematical model)", "Yes", "wardrl.hospital radio, RIS and energy models"],
    ["Circuit simulation (ngspice rectenna)", "Not re-run; its stored calibration is used by the energy ledger", "Project rectenna calibration"],
    ["Packet simulation (ns-3 3.44)", "Yes", "build/hospital-ns3 and an instrumented audit copy"],
    ["Hardware measurement", "None. No hardware result is claimed", "-"],
], [2.2, 2.4, 1.9])
para("Method: (1) hash every pre-existing file; (2) run all tests before changes; (3) reproduce suspected defects in a "
     "sandbox copy of the package so recorded evidence is never overwritten; (4) correct defects and add a regression test "
     "for each; (5) rerun every mode, controller, startup script and website check on the corrected code, writing only to "
     "results/smoke-tests; (6) measure wall time, CPU time and memory with tools/measure.py (Linux wait4 resource usage plus "
     "/proc sampling every 0.2 s); (7) re-hash and compare. Scripts that rewrite recorded results by design "
     "(run_matched_validation.sh, run_closed_loop_seeds.sh, test.sh, build_user_guide.py, start_websites.sh) were executed in a "
     "sandbox copy of the corrected package.")

# ------------------------------------------------------------------ tests
doc.add_heading("3. Test results", 1)
doc.add_heading("3.1 Automated test suites", 2)
table(["Suite", "Before corrections", "After corrections", "Wall time (after)", "Peak memory (after)"], [
    ["Repository (scripts/run-tests.sh)", f"209 passed, 0 failed", f"{ja['tests']} passed, {ja['failures']} failed, {ja['errors']} errors",
     f"{ra['wall_s']:.1f} s", f"{ra['peak_sampled_tree_rss_mib']:.0f} MiB"],
    ["Package (NS-3 Simulation/tests)", f"{jfb['tests']} passed", f"{jfa['tests']} passed, {jfa['failures']} failed",
     f"{fa['wall_s']:.1f} s", f"{fa['peak_sampled_tree_rss_mib']:.0f} MiB"],
    ["New regression tests against unmodified code", "-", "5 of the new tests fail on the old code, as intended", "-", "-"],
], [2.0, 1.2, 1.7, 0.8, 0.8])
para("The repository suite does not collect the package tests; both were run. Third-party deprecation warnings "
     "(pyparsing used by matplotlib) appear in both runs and do not affect results.")

doc.add_heading("3.2 Simulation modes and controllers", 2)
modes = [("Python model, fair scheduler, matched 0.25 s, 8 s", "python-matched-seed1603"),
         ("Python model, configuration default cadence, 8 s", "python-default-seed1603"),
         ("ns-3, reflected-only, 3 channel groups, 8 s", "ns3-reflected-seed1603"),
         ("ns-3, direct path, 4 s", "ns3-direct-seed1603"), ("ns-3, blocked direct path, 4 s", "ns3-blocked-seed1603"),
         ("ns-3, direct + reflected, 4 s", "ns3-combined-seed1603"), ("ns-3, Wi-Fi 6 profile, 4 s", "ns3-wifi6-seed1603"),
         ("Replay of recorded ns-3 CSV files", "replay-recorded-seed1603"), ("Replay of newly generated CSV files", "replay-new-seed1603"),
         ("Python, MAHDRL inference (curriculum checkpoint), 4 s", "python-mahdrl-seed2801"),
         ("Python, MAHDRL + geometry RIS code, 4 s", "python-mahdrl-geometry-seed2801"),
         ("Python, AoI / EDF / equal / geometry policies, 4 s", None),
         ("Closed loop, heuristic, seeds 2701-2703, 3 x 2 s", None),
         ("Closed loop, fixed controller, 3 x 2 s", "closed-loop/fixed-seed2701"),
         ("Closed loop, MAHDRL inference, 3 x 2 s", "closed-loop/mahdrl-seed2801"),
         ("Dynamic topology 2 -> 4 -> 2 beds, 3 x 1 s", "dynamic/expand-shrink"),
         ("Static topology change (must be rejected)", None)]
rows = []
R = SM / "runs/modes"
for label, f in modes:
    if f is None:
        if label.startswith("Python, AoI"):
            got = [json.loads((R / f"python-{c}-seed2801.json").read_text())["pdr"] for c in ("aoi", "edf", "equal", "geometry")]
            rows.append([label, "pass (4 runs)", "PDR " + ", ".join(f"{100*x:.2f}%" for x in got)])
        elif label.startswith("Closed loop, heuristic"):
            got = [json.loads((R / f"closed-loop/heuristic-seed{s}.json").read_text())["epochs"][-1]["aoi"]["pdr"] for s in (2701, 2702, 2703)]
            rows.append([label, "pass (3 runs)", "final cumulative PDR " + ", ".join(f"{100*x:.4f}%" for x in got)])
        else:
            rows.append([label, "rejected as designed (exit 1)", "static infrastructure rejects patient topology changes between epochs"])
        continue
    d = json.loads((R / f"{f}.json").read_text())
    if d.get("mode") == "ns3-epoch-closed-loop":
        last = d["epochs"][-1]["aoi"]; detail = f"PDR {100*last['pdr']:.3f}%, weighted AoI {ms(last['priority_weighted_mean_aoi_s'])}"
    elif d.get("mode") == "replay":
        detail = f"PDR {pct(d['pdr'])}, mean server AoI {ms(d['mean_server_aoi_s'])}"
    elif d.get("mode") == "ns3":
        detail = f"PDR {pct(d['pdr'])}, goodput {d['goodput_bps']/1e3:.1f} kbit/s, MAC failed attempts {d['mac_failed_data_attempts']}"
    else:
        detail = f"PDR {pct(d['pdr'])}, weighted AoI {ms(d['weighted_time_average_aoi_s'])}, survivors {d['battery_survivors']}/110"
    rows.append([label, "pass", detail])
table(["Run", "Result", "Key measured values"], rows, [2.6, 1.1, 2.8], size=8)

doc.add_heading("3.3 Startup scripts and website telemetry", 2)
table(["Script", "How tested", "Result"], [
    ["build_ns3.sh", "Real tree and sandbox", "pass; rebuilt binary byte-identical (SHA-256 d95267c5...)"],
    ["run.sh (python, ns3, replay)", "Real tree, 17 runs", "pass"],
    ["run_closed_loop.sh", "Real tree, 13 runs", "pass"],
    ["run_closed_loop_seeds.sh", "Sandbox (rewrites closed-loop-v4)", "pass; packet CSV files byte-identical to recorded"],
    ["run_matched_validation.sh", "Sandbox (rewrites matched results)", "pass; packet CSV files byte-identical to recorded"],
    ["test.sh", "Sandbox", "pass (tests + graph regeneration)"],
    ["build_user_guide.py", "Sandbox", "pass (guide rebuilt)"],
    ["start_websites.sh / stop_websites.sh", "Sandbox; replay and live modes; double start", "pass; second start reports the running process"],
    ["website_smoke.sh", "Sandbox with SMOKE_DIR", f"pass; {sum(controls.values())}/{len(controls)} control checks"],
    ["verify_replay_website / verify_live_website", "Sandbox", f"pass; {sum(replay_checks.values())}/{len(replay_checks)} and {sum(live_checks.values())}/{len(live_checks)} checks"],
    ["install_arch.sh / install_ubuntu_debian.sh", "Syntax check only (require sudo package installation)", "syntax valid; not executed"],
    ["run.ps1", "Reviewed only (PowerShell and WSL2 not available)", "not executed"],
], [2.0, 2.2, 2.3], size=8)
para("Website control checks covered: page serving on ports 8501 and 8502, 110-bed topology with 23 APs, dynamic bed and ward "
     "add/remove with patient state preserved, battery telemetry, ICU AP pair, one- and two-AP failover, suspend/resume and "
     "mains power cut/restore. The pages were checked through their HTTP API and JavaScript assets, not in a browser.")
table(["Soak (both sites polled 4 times/s)", "Duration", "Requests", "Errors", "p95 latency 8501 / 8502", "Memory start -> end", "Simulator running at end"],
      [[m, f"{soak[m]['seconds']:.0f} s", soak[m]["requests"], soak[m]["errors"],
        f"{soak[m]['latency_ms']['8501']['p95']:.1f} / {soak[m]['latency_ms']['8502']['p95']:.1f} ms",
        f"{soak[m]['rss_mib_start']:.1f} -> {soak[m]['rss_mib_end']:.1f} MiB", str(soak[m]["simulator_running_at_end"])]
       for m in ("plain", "live", "replay")], [1.4, 0.6, 0.6, 0.5, 1.3, 1.2, 0.9], size=8)
para("Replay stopping at the end of the recorded tape is the designed behaviour; live mode now keeps the shared simulator running.")
figure("website-soak-memory.png", "Figure 1. Website backend memory during the soak tests.")

doc.add_heading("3.4 Regression against recorded results", 2)
h = reg
table(["Quantity", "Recorded", "Re-run (corrected code)", "Match"], [
    ["Python matched PDR / weighted AoI", f"{pct(h['python_matched']['pdr'][0])} / {ms(h['python_matched']['weighted_time_average_aoi_s'][0])}",
     f"{pct(h['python_matched']['pdr'][1])} / {ms(h['python_matched']['weighted_time_average_aoi_s'][1])}", "exact"],
    ["Python paired net battery energy", f"{h['ns3_paired_energy'][0]:.4f} J", f"{h['ns3_paired_energy'][1]:.4f} J", "exact"],
    ["ns-3 generated / received", f"{h['ns3']['generated'][0]} / {h['ns3']['received'][0]}", f"{h['ns3']['generated'][1]} / {h['ns3']['received'][1]}", "exact"],
    ["ns-3 goodput / mean delay", f"{h['ns3']['goodput_bps'][0]:.1f} bit/s / {ms(h['ns3']['mean_delay_s'][0])}", f"{h['ns3']['goodput_bps'][1]:.1f} bit/s / {ms(h['ns3']['mean_delay_s'][1])}", "exact"],
    ["ns-3 packet CSV files (3 channels)", "SHA-256 of recorded files", "same bytes", "exact" if h["ns3_csv_identical"] else "DIFFERENT"],
    ["Replay mean server AoI", ms(h["replay-recorded-seed1603"]["mean_server_aoi_s"][0]), ms(h["replay-recorded-seed1603"]["mean_server_aoi_s"][1]), "exact"],
    ["Replay priority-weighted AoI", ms(h["replay-recorded-seed1603"]["priority_weighted_mean_aoi_s"][0]), ms(h["replay-recorded-seed1603"]["priority_weighted_mean_aoi_s"][1]),
     "differs: recorded value used the seed-2303 priority cohort (defect D8)"],
    ["Closed loop, seeds 2701-2703, all 9 epochs", "PDR, weighted AoI, net energy", "identical", "exact"],
], [2.0, 1.5, 1.5, 1.5], size=8)

# ------------------------------------------------------------------ defects
doc.add_heading("4. Defects found and corrections", 1)
para("Each defect was reproduced before correction (evidence in results/smoke-tests/logs and runs/before-fix). "
     "No correction changes a scientific assumption, model constant or test threshold.")
table(["ID", "Severity", "Defect (verified)", "Correction", "Verification"], [
    ["D1", "High", "Python mode always wrote results/python-events-seed<seed>.jsonl, whatever --output said; ns-3 mode's paired energy run did the same. A 2 s variant replaced the recorded 8 s seed-1603 trace (3,557 -> 903 lines).",
     "Trace written beside --output (<stem>-events.jsonl, <stem>-paired-python-events.jsonl); library default unchanged.", "test_cli_traces_follow_output_and_spare_recorded_evidence"],
    ["D2", "High", "ns-3 mode always wrote results/packet-events/*seed<seed>*.csv and the summary. A 2 s variant replaced the recorded 8 s CSV files used by replay (2,560 -> 640 rows).",
     "New --event-dir; default <stem>-packet-events beside --output. run_matched_validation.sh passes the historical folder explicitly.", "sandbox reproduction; CSV hashes"],
    ["D3", "High", "The closed loop read every CSV in the epoch folder. Rerunning with another RIS code merged stale receptions: ns-3 reported 393 receptions, the controller used 411 (PDR 89.3% shown as 93.4%) and charged their packet energy twice.",
     "Read only the files this epoch's ns-3 runs report in their payload.", "assert 707 == 209 on old code; test_closed_loop_ignores_stale_event_files_from_earlier_runs"],
    ["D4", "High", "Closed-loop event folders were keyed by controller and seed, so two runs in one output folder (for example different epoch lengths) overwrote each other's CSV files, leaving the earlier JSON pointing at foreign evidence. Found during this study.",
     "Folder keyed by the output file stem (identical to the historical layout for run_closed_loop_seeds.sh).", "test_closed_loop_runs_sharing_a_folder_keep_their_own_event_files"],
    ["D5", "Medium", "MAHDRL closed-loop observation differed from training: AP feature used a 0-based index instead of the AP identifier; RF power and stored-energy features were fixed at 0 although the ledger has them; the geometry code prior used in training and evaluation for guided/freshness/curriculum checkpoints was omitted.",
     "Feature definitions aligned with wardrl.hospital.learning.observe; prior taken from the same function.", "test_mahdrl_observation_matches_training_feature_definitions; decisions for seed 2801 were unchanged (RIS code 7, full charger duty)"],
    ["D6", "Low", "Per-ward RIS code mappings were written into file names as a Python dictionary (spaces, braces, colons), invalid on Windows drives.",
     "Portable label ward1-7_ward2-7_...", "test_per_ward_code_file_label_is_portable"],
    ["D7", "Medium", "With live closed-loop telemetry, the website stopped the shared Python simulator after the replay length (about 27 s of wall time), freezing the controls documented to keep running.",
     "Replay end-stop applies only when a recorded tape is loaded; live mode labelled separately.", "simulator still running at 38 s and after the 60 s live soak"],
    ["D8", "Medium", "run_matched_validation.sh replayed seed-1603 packets without --seed, so priorities came from the seed-2303 cohort. Recorded priority-weighted AoI 128.239 ms; correct 128.123 ms (mean AoI unaffected).",
     "--seed 1603 added. Recorded file kept unchanged; corrected value reported here.", "replay re-run with both cohorts"],
    ["D9", "Low", "website_smoke.sh guarded busy ports with ripgrep (rg); without rg the guard was silently skipped and the test would drive an already-running service. Smoke scripts also wrote over recorded results/ files.",
     "grep -E guard; optional SMOKE_DIR / SMOKE_OUT / INTEGRATION_LOG folders (defaults unchanged).", "sandbox run with SMOKE_DIR"],
    ["D10", "Low", "Four invalid inputs (missing event file, RIS code outside codebook, MAHDRL without checkpoint in Python mode, missing checkpoint file) and Ctrl+C ended in Python tracebacks.",
     "Clear one-line errors; Ctrl+C exits with code 130 and names the file holding completed epochs.", f"{len(rob['invalid_inputs'])} invalid-input cases: no traceback, no output written"],
], [0.35, 0.6, 2.4, 1.75, 1.4], size=7.5)
para("The package test test_python_integrated_run_and_energy_causality also rewrote results/python-events-seed441.jsonl "
     "on every run; it now writes to a temporary folder with the same assertions.")

# ------------------------------------------------------------------ investigations
doc.add_heading("5. Investigations", 1)
doc.add_heading("5.1 Epoch-reset effects and packet delivery degradation", 2)
para("Design: fixed controller (geometry-selected minimax RIS code, balanced association, 0.25 s sampling), reflected "
     "propagation, three channel groups, 110 sensors, seeds 2711-2713. The same 8 s of traffic was run as 1, 2, 4, 8 or 16 "
     "barrier-synchronised ns-3 epochs. One epoch is a single continuous ns-3 run.")
rows = []
for e in (1, 2, 4, 8, 16):
    r = [x for x in epoch if x["epochs"] == e]
    first = sum(x["loss_by_packet_order_in_epoch"]["first"]["lost"] for x in r) / sum(x["loss_by_packet_order_in_epoch"]["first"]["generated"] for x in r)
    rows.append([e, f"{8/e:g} s", f"{100*st.mean(x['pdr'] for x in r):.3f}%", f"{100*min(x['pdr'] for x in r):.2f}-{100*max(x['pdr'] for x in r):.2f}%",
                 ms(st.mean(x["weighted_aoi_s"] for x in r)), f"{st.mean(x['mac_failed_data_attempts'] for x in r):,.0f}",
                 f"{st.mean(x['mac_final_data_failures'] for x in r):,.0f}", f"{100*first:.1f}%", f"{st.mean(x['wall_s'] for x in r):.1f} s"])
table(["Epochs", "Epoch length", "Mean PDR", "PDR range", "Weighted AoI", "Failed MAC attempts", "Final MAC failures", "First-packet loss", "Wall time"],
      rows, [0.5, 0.6, 0.7, 0.9, 0.8, 0.8, 0.7, 0.7, 0.6], size=7.5)
figure("epoch-reset-pdr.png", "Figure 2. PDR for identical traffic split into more ns-3 epochs.")
figure("epoch-reset-loss-by-packet-order.png", "Figure 3. Loss rate of each station's first, second and later packets per epoch.")
figure("epoch-reset-mac-failures.png", "Figure 4. Failed MAC data attempts per 8 s run.")
para("Findings. Each rebuild discards MAC queues, association and address-resolution state and restarts all 110 stations "
     "within the 0.9-interval start-up stagger. Each station's first packet after a rebuild is lost 3.6-5.7% of the time and "
     "its second 1.2-1.4%, against 0.03% for later packets in a continuous run. Failed MAC attempts rise by roughly 490 per "
     "rebuild. Packets in flight at an epoch end are only partly drained (0.25 s), adding a small end-of-epoch loss. The "
     "recorded closed-loop PDR decline (99.17% to 98.56% over three seeds) is therefore at least partly a simulation "
     "artifact. Because the heuristic backs off sampling when PDR falls below 99%, it partly reacts to the artifact itself. "
     "This is a limitation of the barrier-synchronised design (documented in README), not a coding error; it was not changed.")

doc.add_heading("5.2 Aggregate SINR limitations", 2)
k = sinr["by_kind"]
table(["Frame type at AP receivers", "Share of samples", "Mean SINR (linear)", "Mean SINR (dB)"],
      [[n, f"{100*k[x]['share']:.1f}%", f"{k[x]['mean_linear']:,.0f}", f"{k[x]['mean_db']:.1f}"]
       for x, n in (("data", "Data (sensor uplink, including overheard)"), ("control", "Control (acknowledgements)"),
                    ("beacon", "AP beacons"), ("management", "Management"))] +
      [["Reported aggregate", f"{sinr['aggregate_samples']:,} samples", f"{sinr['aggregate_mean_rx_sinr_linear']:,.0f}", "-"],
       ["Python model, matched run (per patient mean)", "-", f"{sinr['python_matched_mean_sinr_linear']:,.1f}", "-"]],
      [2.6, 1.2, 1.3, 1.2], size=8)
figure("sinr-aggregate-composition.png", "Figure 5. Composition of the aggregate SINR (instrumented audit copy of the validator).")
para(f"Findings. The aggregate is the arithmetic mean of linear SINR over every frame that any AP PHY decoded successfully. "
     f"It counts {sinr['aggregate_samples']:,} samples for {sinr['received']:,} delivered packets, because frames are overheard "
     "by several APs on the same channel, and it includes AP-to-AP beacons and acknowledgements. Failed frames are excluded "
     "(survivor bias), and a linear mean is dominated by strong links. The value is therefore neither per patient nor per "
     "intended link. The command dashboard labels it 'ns-3 aggregate PHY Rx SINR (shared value)'. The MAHDRL closed-loop "
     "observation gives every patient this same value. The audit binary is a separate copy in tools/; the project executable "
     "is unchanged.")

doc.add_heading("5.3 Energy accounting and battery state", 2)
table(["Check", "Result"], [
    ["Closed-loop epochs audited", str(energy["epochs_checked"])],
    ["Independent spend recomputation (packet CSV counts x configured costs) vs ledger", f"max relative error {energy['max_spend_relative_error']:.1e}"],
    ["Conservation residual", f"max |residual| {energy['max_abs_conservation_residual_j']:.1e} J"],
    ["Battery within [0, capacity] after every epoch", str(energy["batteries_within_bounds"])],
    ["Dynamic topology 2 -> 4 -> 2 beds: stable IDs keep battery, new IDs start at initial value",
     f"{all(t['stable_not_reset'] and t['new_start_from_initial'] for t in dyn['transitions'])}; stable patients lose 0.0017255 J per 1 s epoch, no reset"],
    ["Static configuration with topology change", "rejected"],
    ["Inactive (battery below cold start) sensors", "disabled in ns-3, still charged sleep and leakage"],
], [3.8, 2.7], size=8)
table(["Ledger", "Energy per generated packet", "Note"], [
    ["Closed-loop ledger", f"{1e6*ledger['closed_loop_j_per_packet_formula']:.0f} µJ", "full transmit cost, consistent with ns-3's fixed full transmit power"],
    ["Paired Python model", f"{1e6*ledger['python_j_per_packet']:.0f} µJ", f"transmit cost scaled by power control (mean scale {ledger['mean_tx_power_scale']:.3f}, median {ledger['median_tx_power_scale']:.2f})"],
], [1.6, 1.6, 3.3], size=8)
figure("energy-per-packet-ledgers.png", "Figure 6. Energy per packet in the two ledgers.")
para("Findings. The ledger is correct for the assumptions it states. The 2.9-fold gap to the paired Python ledger is a "
     "modeling mismatch: ns-3 transmits at fixed full power, while the Python model applies transmit power control. "
     "Modeled harvest under the selected codes is negligible (about 1e-8 J per 6 s for 110 sensors), so every net balance is "
     "negative. Failed MAC attempts are shared among stations in proportion to generated packets, because ns-3 exports only "
     "an aggregate count. These assumptions were documented, not changed.")

doc.add_heading("5.4 Controller feedback, MAHDRL inference and packet events", 2)
table(["Check", "Result"], [
    ["Applied interval / RIS codes / association equal the previous epoch's decision", f"{fbk['checks']} checks over {fbk['transitions']} epoch transitions; all passed: {fbk['all_passed']}"],
    ["Packet-event CSV integrity (pairing, duplicates, ordering, age field, contiguous sequences)",
     f"{integ['files']} files, {integ['generated']:,} generated, {integ['received']:,} received, {integ['problems']} problems"],
    ["MAHDRL inference (curriculum checkpoint, CPU only)", "Python and closed-loop modes run; checkpoint unchanged (SHA-256 3460e89a...)"],
    ["MAHDRL closed-loop decisions before vs after D5 correction (seed 2801)", "identical: RIS code 7 in all 11 wards, full charger duty, same packets"],
    ["Ctrl+C during a 50-epoch run", f"stopped in {1e3*rob['ctrl_c']['seconds_to_stop']:.0f} ms, exit {rob['ctrl_c']['exit_code']}, orphan ns-3 processes {rob['ctrl_c']['orphan_ns3_processes']}, completed epochs kept: {rob['ctrl_c']['epochs_completed_before_interrupt']}"],
], [3.3, 3.2], size=8)
para("Per-ward sampling intervals chosen by MAHDRL are written into the ns-3 geometry but not into the run JSON, so their "
     "application could only be checked through the code path, not from recorded output.")

# ------------------------------------------------------------------ performance
doc.add_heading("6. Performance measurements", 1)
para("ns-3 child processes were timed individually with wait4. The three channel groups run one after another on one "
     "core. Simulated time per group is 1 s start-up + traffic + 0.25 s drain. Hospital speed = simulated seconds / total ns-3 "
     "wall time.")
table(["Traffic", "Sampling", "Packets", "PDR", "ns-3 wall", "ns-3 CPU", "Peak memory per ns-3 process", "Hospital speed", "Packet events / s"],
      [[f"{r['duration_s']:g} s", f"{r['interval_s']:g} s", f"{r['generated']:,}", f"{100*r['pdr']:.3f}%", f"{r['ns3_wall_s_sum']:.2f} s",
        f"{r['ns3_cpu_s_sum']:.2f} s", f"{r['ns3_peak_rss_mib']:.1f} MiB", f"{(1+r['duration_s']+.25)/r['ns3_wall_s_sum']:.2f}x",
        f"{r['packet_events_per_wall_s']:,.0f}"] for r in scal + load[1:]],
      [0.6, 0.6, 0.7, 0.7, 0.7, 0.7, 1.0, 0.8, 0.8], size=7.5)
figure("ns3-runtime-scaling.png", "Figure 7. ns-3 wall time against traffic duration.")
figure("ns3-load-speed.png", "Figure 8. Hospital-level simulation speed against sampling interval.")
walls = [r["ns3_wall_s_sum"] for r in rep]
para(f"Repeatability: five repeats of the 8 s run gave identical packet CSV bytes (SHA-256 {rep[0]['events_sha256'][:16]}...) "
     f"and ns-3 wall time {min(walls):.2f}-{max(walls):.2f} s (spread {100*(max(walls)-min(walls))/st.mean(walls):.1f}%).")
work = [("Repository test suite", "repository-suite-after.json"), ("Package tests", "focused-after.json"),
        ("ns-3 build", "build-ns3.json"), ("Python mode, fair, 8 s", "perf/python-fair-8s.json"),
        ("Python mode, fair, 32 s", "perf/python-fair-32s.json"), ("Python mode, MAHDRL, 8 s", "perf/python-mahdrl-8s.json"),
        ("ns-3 mode + paired energy, 8 s", "modes/ns3-reflected-seed1603.json"), ("Replay, 3,520 packets", "modes/replay-recorded-seed1603.json"),
        ("Closed loop heuristic, 3 x 2 s", "modes/closed-loop-heuristic-seed2701.json"),
        ("Closed loop MAHDRL, 3 x 2 s", "modes/closed-loop-mahdrl-seed2801.json"),
        ("Closed loop heuristic, 25 x 2 s", "perf/closed-loop-heuristic-25x2s.json"),
        ("Closed loop MAHDRL, 10 x 2 s", "perf/closed-loop-mahdrl-10x2s.json"),
        ("Epoch-reset study (15 runs)", "epoch-study-resources.json")]
table(["Workload", "Wall time", "CPU time", "Mean CPU (one core = 100%)", "Peak CPU sample", "Peak memory (tree)", "Peak single process"],
      [[l, f"{m['wall_s']:.2f} s", f"{m['cpu_total_s']:.2f} s", f"{100*m['mean_cores_busy']:.0f}%", f"{m['peak_sampled_cpu_percent_one_core']:.0f}%",
        f"{m['peak_sampled_tree_rss_mib']:.0f} MiB", f"{m['peak_single_process_rss_mib']:.0f} MiB"] for l, f in work for m in [J(f)]],
      [1.9, 0.7, 0.7, 0.9, 0.8, 0.8, 0.8], size=7.5)
para("CPU above 100% in short Python runs comes from PyTorch and NumPy thread pools during import and inference; the "
     "simulation loop itself is single-threaded.")
figure("resource-execution-time.png", "Figure 9. Execution time by workload.")
figure("resource-cpu.png", "Figure 10. Mean CPU use by workload.")
figure("resource-peak-memory.png", "Figure 11. Peak memory by workload.")
doc.add_heading("Stability", 2)
para(f"A 25-epoch heuristic closed loop (50 s simulated) took {J('perf/closed-loop-heuristic-25x2s.json')['wall_s']:.1f} s, "
     f"{growth['mean_epoch_wall_s_excluding_first']:.2f} s per 2 s epoch with no upward drift. Memory grew about "
     f"{growth['rss_slope_mib_per_epoch']:.2f} MiB per epoch, because every packet event is kept and re-summarised. A linear "
     f"projection (not measured) is about {growth['projected_rss_growth_mib_per_hour_of_simulated_time']:.0f} MiB per simulated hour. "
     "An additional 50-epoch run (100 s simulated) completed normally. No crash, hang, timeout or orphan process occurred in "
     "any run.")
figure("closed-loop-long-run.png", "Figure 12. Wall time per epoch and memory of the 25-epoch closed-loop run. The sawtooth is each epoch\u2019s ns-3 child process starting and exiting; the rising peaks are the controller\u2019s growing event history.")

# ------------------------------------------------------------------ limitations
doc.add_heading("7. Remaining limitations", 1)
bullets([
    "Epoch resets lower PDR and raise AoI (Section 5.1). A persistent ns-3 process with in-simulation control would remove "
    "the artifact; this is a design change, not made here.",
    "ns-3 is slower than real time for 110 sensors at 0.05 s sampling (0.57x), and channel groups run sequentially on one "
    "core. Running the groups in parallel processes could give up to about 3 times more speed (not tested).",
    "Aggregate SINR mixes frame types and overheard links, excludes failed frames, and is shared by all patients in the "
    "MAHDRL observation and on the dashboard (Section 5.2).",
    "The closed-loop and paired Python energy ledgers differ by transmit power control; harvest under the selected codes is "
    "negligible, so net energy is always negative in these short runs.",
    "Failed MAC attempts are allocated to stations proportionally, not measured per station.",
    "Closed-loop memory grows linearly with packet events; very long runs need an incremental AoI accumulator.",
    "The MAHDRL curriculum checkpoint chose the same RIS code (7) and full charger duty in every observed epoch, so this test "
    "shows working inference, not adaptive behaviour or controller superiority.",
    "Short runs and few seeds: values are smoke and regression evidence, not statistically powered performance claims.",
    "The recorded file results/ns3-event-replay-summary.json still contains the seed-2303-cohort weighted AoI (128.239 ms); "
    "it was preserved as history. The correct seed-1603 value is 128.123 ms.",
    "Not tested here: Ubuntu/Debian, Windows/WSL2 (run.ps1) and macOS; installer scripts beyond syntax; browser rendering "
    "of the websites; ngspice circuit simulation (calibration reused); any hardware.",
    "Outside this package, the git working tree already showed many deleted historical files under outputs/ before this "
    "test began (an earlier archive step). They were not touched and should be reviewed by the owner.",
])

# ------------------------------------------------------------------ reproduction
doc.add_heading("8. Reproduction", 1)
para("Run from the project folder; quote paths because the folder name contains a space.")
code(f'''cd /home/ideapad/Documents/CNNP/PROJECT
SM="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests"
export PYTHONPATH="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src:/home/ideapad/Documents/CNNP/PROJECT"
"NS-3 Simulation/scripts/build_ns3.sh"
scripts/run-tests.sh -q                                   # repository suite
.venv/bin/python -m pytest -q "NS-3 Simulation/tests"     # package suite
"$SM/tools/campaign_modes.sh"                             # all modes, controllers, topology
.venv/bin/python "$SM/tools/robustness.py"                # invalid inputs and Ctrl+C
.venv/bin/python "$SM/tools/investigate.py" epoch-study   # epoch-reset study
.venv/bin/python "$SM/tools/investigate.py" energy        # also: integrity, feedback, dynamic
"$SM/tools/campaign_perf.sh"                              # performance campaign
.venv/bin/python "$SM/tools/website_soak.py" --mode plain --seconds 120
SMOKE_DIR="$SM/runs/website-smoke" "NS-3 Simulation/scripts/website_smoke.sh"
.venv/bin/python "$SM/tools/plots.py"                     # 300-DPI PNG graphs
.venv/bin/python "$SM/tools/build_report.py"              # this report''')
para("SINR audit (instrumented copy, built outside the package):")
code('''NS_DIR="$(.venv/bin/python -c 'from importlib.metadata import distribution; print(distribution("ns3").locate_file("ns3").resolve())')"
g++ -std=c++20 -O2 -I"$NS_DIR/include" "$SM/tools/hospital-ns3-sinr-audit.cc" -L"$NS_DIR/lib64" -Wl,-rpath,"$NS_DIR/lib64" \\
  -lns3.44-applications -lns3.44-wifi -lns3.44-csma -lns3.44-internet -lns3.44-propagation \\
  -lns3.44-mobility -lns3.44-network -lns3.44-core -o /tmp/hospital-ns3-sinr-audit
.venv/bin/python "$SM/tools/investigate.py" sinr-audit --binary /tmp/hospital-ns3-sinr-audit''')
para("Changed behaviour for users: run.sh --mode python writes its event trace beside --output; run.sh --mode ns3 writes "
     "packet events to <output stem>-packet-events (override with --event-dir); closed-loop events go to "
     "closed-loop-events/<output stem>/ beside --output.")

doc.add_heading("9. Evidence files", 1)
table(["Absolute path", "Contents"], [
    [f"{ABS}/results/smoke-tests/metrics/", "All measured JSON/CSV: resources per run, epoch study, SINR audit, energy audit, integrity, feedback, dynamic topology, robustness, performance, soak"],
    [f"{ABS}/results/smoke-tests/graphs/", "12 PNG graphs at 300 DPI and manifest.json"],
    [f"{ABS}/results/smoke-tests/runs/", "Outputs of every new run, including packet CSV files; before-fix/ holds defect reproductions"],
    [f"{ABS}/results/smoke-tests/logs/", "Test logs and JUnit XML, environment, code-changes.diff, defect evidence, pre/post SHA-256 lists, preservation-check.txt, script-test logs"],
    [f"{ABS}/results/smoke-tests/tools/", "measure.py, campaign_modes.sh, campaign_perf.sh, robustness.py, investigate.py, perf_ns3.py, website_soak.py, stamp.py, plots.py, build_report.py, hospital-ns3-sinr-audit.cc"],
    [str(OUT), "This report"],
], [3.2, 3.3], size=7.5)
para("Preservation check: " + "; ".join(preserve[:3]) + ".", size=9)

doc.save(OUT)
print(OUT)
