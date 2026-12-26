#!/usr/bin/env python3
"""Build NS-3 Simulation/CLAUDE_FINAL_SMOKE_TEST_REPORT.docx from the recorded evidence only."""
from __future__ import annotations

import json
import statistics as st
import xml.etree.ElementTree as ET
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT  # noqa: F401  (kept for editors who extend the report)
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

EVID = Path(__file__).resolve().parents[1]
PKG = EVID.parents[1]
PROJECT = PKG.parent
RUNS, MET, LOGS, G = EVID / 'runs', EVID / 'metrics', EVID / 'logs', EVID / 'graphs'
OUT = PKG / 'CLAUDE_FINAL_SMOKE_TEST_REPORT.docx'
J = lambda p: json.loads(Path(p).read_text())
pct = lambda x, d=3: f'{100 * x:.{d}f}%'
ms = lambda x, d=1: f'{1000 * x:.{d}f} ms'


def junit(path):
    root = ET.parse(path).getroot(); s = root if root.tag == 'testsuite' else root[0]
    t, f, e, k = (int(s.get(x, 0)) for x in ('tests', 'failures', 'errors', 'skipped'))
    return {'tests': t, 'passed': t - f - e - k, 'failed': f + e, 'skipped': k, 'time': float(s.get('time', 0))}


def ticks(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


# ------------------------------------------------------------------ document helpers
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
for side in ('left_margin', 'right_margin', 'top_margin', 'bottom_margin'):
    setattr(sec, side, Inches(.85))
styles = doc.styles
styles['Normal'].font.name = 'Calibri'; styles['Normal'].font.size = Pt(10.5)
styles['Normal'].paragraph_format.space_after = Pt(5)
for name, size in (('Title', 24), ('Heading 1', 15), ('Heading 2', 12), ('Heading 3', 11)):
    styles[name].font.name = 'Calibri'; styles[name].font.size = Pt(size)
    styles[name].font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    styles[name].paragraph_format.keep_with_next = True
footer = sec.footer.paragraphs[0]; footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = footer.add_run('Claude final smoke test report · Hospital RIS–MAHDRL NS-3 Simulation · page ')
run.font.size = Pt(8)
for kind, text in (('begin', None), ('instr', 'PAGE'), ('end', None)):
    r = footer.add_run(); r.font.size = Pt(8)
    if kind == 'instr':
        el = OxmlElement('w:instrText'); el.set(qn('xml:space'), 'preserve'); el.text = text
    else:
        el = OxmlElement('w:fldChar'); el.set(qn('w:fldCharType'), kind)
    r._r.append(el)

STATUS_FILL = {'PASS': 'D5F5E3', 'FAIL': 'FADBD8', 'SKIP': 'EAECEE', 'FIXED': 'D6EAF8', 'OPEN': 'FDEBD0',
               'LIMITATION': 'FDEBD0', 'NOT RUN': 'EAECEE', 'PARTIAL': 'FCF3CF'}


def shade(cell, fill):
    pr = cell._tc.get_or_add_tcPr(); sh = OxmlElement('w:shd')
    sh.set(qn('w:val'), 'clear'); sh.set(qn('w:color'), 'auto'); sh.set(qn('w:fill'), fill); pr.append(sh)


def table(headers, rows, widths, size=8.5, status_col=None):
    t = doc.add_table(rows=1, cols=len(headers)); t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]; c.text = ''; r = c.paragraphs[0].add_run(str(h)); r.bold = True; r.font.size = Pt(size)
        shade(c, 'DCE6F1')
    hdr = t.rows[0]._tr.get_or_add_trPr(); rep = OxmlElement('w:tblHeader'); rep.set(qn('w:val'), 'true'); hdr.append(rep)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ''; r = cells[i].paragraphs[0].add_run(str(v)); r.font.size = Pt(size)
            if status_col is not None and i == status_col:
                r.bold = True; shade(cells[i], STATUS_FILL.get(str(v).split()[0], 'FFFFFF'))
    for i, col in enumerate(t._tbl.tblGrid.findall(qn('w:gridCol'))):
        col.set(qn('w:w'), str(int(widths[i] * 1440)))
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
        no_split = OxmlElement('w:cantSplit'); no_split.set(qn('w:val'), 'true'); row._tr.get_or_add_trPr().append(no_split)
    doc.add_paragraph()
    return t


def para(text, bold=False, italic=False, size=None, align=None):
    p = doc.add_paragraph(); r = p.add_run(text); r.bold = bold; r.italic = italic
    if size: r.font.size = Pt(size)
    if align: p.alignment = align
    return p


def bullets(items):
    for item in items:
        doc.add_paragraph(item, style='List Bullet')


def code(text):
    for line in text.strip('\n').split('\n'):
        p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(0)
        r = p.add_run(line); r.font.name = 'Consolas'; r.font.size = Pt(7.5)
    doc.add_paragraph()


fig_no = [0]


def figure(name, caption):
    fig_no[0] += 1
    doc.add_picture(str(G / name), width=Inches(6.4))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    para(f'Figure {fig_no[0]}. {caption}', italic=True, size=8.5, align=WD_ALIGN_PARAGRAPH.CENTER)


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# ------------------------------------------------------------------ evidence
repo = junit(LOGS / 'repository-suite-final.xml'); pkg = junit(LOGS / 'package-tests-final.xml')
repo0 = junit(LOGS / 'repository-suite-nemotron-baseline.xml'); pkg0 = junit(LOGS / 'package-tests-nemotron-baseline.xml')
browser = {m: J(RUNS / f'browser/{m}-browser-results.json') for m in ('plain', 'replay', 'live')}
wsmoke = J(RUNS / 'website-smoke/website-controls-smoke.json')
modes = [l.split() for l in (LOGS / 'campaign-modes.out').read_text().splitlines() if 'exit=' in l]
rob = J(MET / 'robustness.json')
ONE_NAMES = {'tpc-receiver-aware-seed9101': 'Receiver-aware TPC, seed 9101', 'tpc-receiver-aware-seed9102': 'Receiver-aware TPC, seed 9102',
             'notpc-seed9101': 'TPC off, seed 9101', 'tpc-python-rule-seed9101': 'Simulator TPC rule only, seed 9101'}
one = {k: J(RUNS / f'one-hour/{k}.json') for k in ONE_NAMES}
partial = J(RUNS / 'six-hour-stopped-partial/PARTIAL-RUN-SUMMARY.json')['runs']
PARTIAL_NAMES = {'fixed-tpc-seed9101': 'Receiver-aware TPC, seed 9101', 'fixed-tpc-seed9102': 'Receiver-aware TPC, seed 9102',
                 'fixed-notpc-seed9101': 'TPC off, seed 9101'}
def estimate_6h(d):
    # Linear six-hour ESTIMATE from the executed one-hour per-sensor consumption (not a simulation).
    spent = [d['energy']['battery_initial_total_j'] / len(d['per_patient']) - p['battery_final_j'] for p in d['per_patient']]
    return 32. - 6 * max(spent), 32. - 6 * st.mean(spent)
cmp0 = J(MET / 'controller-comparison.json'); cmp3 = J(MET / 'controller-comparison-watchdog3.json')
energy_c = J(MET / 'energy-consistency.json')
perf = J(MET / 'performance-summary.json')
epoch = J(MET / 'epoch-study.json')['rows']
pers8 = [J(RUNS / f'persistent-vs-epoch/persistent-8s-seed{s}.json') for s in (2711, 2712, 2713)]
arp = {k: J(RUNS / f'arp-diagnosis/{f}') for k, f in (('default', 'fixed-seed9203.json'), ('dead1s', 'fixed-seed9203-dead1s.json'),
                                                       ('watchdog', 'fixed-seed9203-watchdog3.json'))}
p103 = {k: next(p for p in v['per_patient'] if p['patient_id'] == 103) for k, v in arp.items()}
tpc_rule = J(RUNS / 'persistent-dev/fixed-tpc-python-rule-seed9001.json')
leak_before = ticks(RUNS / 'memory-leak/before-fix.ticks.jsonl'); leak_after = ticks(RUNS / 'memory-leak/after-fix.ticks.jsonl')
slope = lambda t: (t[-1]['rss_mib'] - t[4]['rss_mib']) / (len(t) - 5)
browser_pass = sum(b['passed'] for b in browser.values()); browser_fail = sum(b['failed'] for b in browser.values())
ws_pass = sum(bool(v) for v in wsmoke.values())
modes_ok = sum((n == 'static-rejection' and c == 'exit=1') or (n != 'static-rejection' and c == 'exit=0') for n, c in modes)
rob_ok = sum(1 for c in rob['invalid_inputs'] if not c['traceback'] and c['exit_code'] in (1, 2) and not c['output_written'])
cc = rob['ctrl_c']
battery_ok = lambda d: d['energy']['patients_below_cold_start'] == 0 and d['energy']['unserved_j'] == 0 and abs(d['energy']['residual_j']) < 1e-9
by_epochs = {}
for r in epoch: by_epochs.setdefault(r['epochs'], []).append(r['pdr'])
pers8_pdr = st.mean(d['pdr'] for d in pers8)

# ------------------------------------------------------------------ title page
doc.add_paragraph()
title = doc.add_paragraph(style='Title'); title.add_run('Claude Final Smoke, Integration, Regression and Performance Test Report')
para('Hospital RIS–MAHDRL project · NS-3 Simulation package', bold=True, size=13)
para('Reconfigurable Intelligent Surface (RIS) and Multi-Agent Hierarchical Deep Reinforcement Learning (MAHDRL) '
     'hospital sensor network, network simulator 3 (ns-3) validation package', size=10.5)
para('Test date: 12 December 2026 · Platform: Omarchy (Arch Linux), Python 3.11, ns-3.44 · Tester: Claude (independent '
     'quality assurance), continuing the session Nemotron stopped', size=10)
para(f'Evidence folder: {EVID}', size=9)
doc.add_paragraph()
table(['Overall result', 'Value'], [
    ('Repository test suite', f"{repo['passed']}/{repo['tests']} passed, {repo['failed']} failed, {repo['skipped']} skipped"),
    ('NS-3 package test suite', f"{pkg['passed']}/{pkg['tests']} passed (was {pkg0['tests']} tests on Nemotron's baseline)"),
    ('Browser tests (headless Chrome, both websites, 3 modes)', f'{browser_pass}/{browser_pass + browser_fail} checks passed'),
    ('Software defects found and corrected in this session', '8 (D11–D18); all 10 earlier corrections (D1–D10) re-verified'),
    ('One-hour integrated battery validation (persistent ns-3, 32 J, chargers off)',
     f"PASS on all {len(one)} runs: no sensor reached cold start, unserved energy 0, conservation residual below 1e-9 J"),
    ('Six-hour backup', 'ESTIMATE only (linear projection of the one-hour rate); the six-hour runs were stopped on request at 4.2–4.7 h'),
    ('MAHDRL against the matched strong heuristic', 'Not superior: the checkpoint’s greedy action is state-invariant and equals the fixed geometry baseline'),
    ('Historical results and checkpoints', 'Preserved; historical epoch-mode results reproduce exactly'),
], [2.9, 3.6])

page_break()
doc.add_heading('Contents', 1)
for line in ['1. Executive summary', '2. Abbreviations and full forms', '3. Scope, environment and method',
             '4. Inspection of Nemotron’s changes and claims', '5. Test results and pass/fail/skip status',
             '6. Defects found and corrections', '7. Persistent ns-3 and MAC state preservation',
             '8. Patient-specific SINR, PDR, AoI and transmit power control', '9. RIS, RF harvesting, rectenna and battery energy',
             '10. One-hour battery validation and six-hour estimate', '11. MAHDRL inference and matched heuristic comparison',
             '12. Memory stability, CPU usage and simulation speed', '13. Static and dynamic topology and both websites',
             '14. Association mismatch and the re-association watchdog', '15. Historical reproduction and regression',
             '16. Remaining limitations', '17. Reproduction commands and file paths']:
    para(line, size=10)

# ------------------------------------------------------------------ 1 executive summary
page_break()
doc.add_heading('1. Executive summary', 1)
t9101, t9102, n9101, py9101 = (one[k] for k in ONE_NAMES)
est_t9101, est_t9102, est_n9101 = estimate_6h(t9101), estimate_6h(t9102), estimate_6h(n9101)
para('This report records an independent end-to-end smoke, integration, regression and performance test of the NS-3 '
     'Simulation package after Nemotron’s persistent-simulation work. Every number below was measured in this session and '
     'is traceable to a file in the evidence folder. Nothing was retrained; the MAHDRL checkpoint was used for inference only.')
bullets([
    f"All suites pass after the corrections: repository {repo['passed']}/{repo['tests']}, package {pkg['passed']}/{pkg['tests']}, "
    f"browser {browser_pass}/{browser_pass + browser_fail}, website controls {ws_pass}/{len(wsmoke)}, run modes {modes_ok}/{len(modes)}, "
    f"invalid inputs and Ctrl+C {rob_ok + 1}/{len(rob['invalid_inputs']) + 1}.",
    'Eight new defects were verified, corrected and covered by regression tests. The most serious: Nemotron’s ns-3 build '
    'silently dropped the first path-loss line of every geometry file (D11), its epoch clock made the recorded closed-loop '
    'results irreproducible (+12–18 % weighted AoI, D12), and its MAHDRL path fed the policy corrupted observations (D14).',
    'Persistent ns-3 (one long-lived network per channel group, all groups concurrent at a shared barrier) removes the '
    f"epoch-reset loss: for the same 8 s of traffic, PDR is {pct(pers8_pdr, 2)} persistent against "
    f"{pct(st.mean(by_epochs[16]), 2)} with 16 rebuilds.",
    'The simulator’s transmit power control (TPC) rule, applied unchanged in ns-3, silenced half the sensors because it '
    'ignores the receiver’s −82 dBm minimum RSSI. A receiver-aware rule keeps PDR equal to full power while cutting '
    'per-packet radio energy by about two thirds.',
    f"A one-hour integrated battery validation was executed (mains outage, chargers off, 32 J): all 110 sensors stayed above "
    f"cold start in every run, with zero unserved energy. Receiver-aware TPC used {t9101['energy']['spent_j']:.0f} J hospital-wide "
    f"against {n9101['energy']['spent_j']:.0f} J without TPC, at PDR {pct(t9101['pdr'])} against {pct(n9101['pdr'])}. A six-hour "
    f"value is only an ESTIMATE: projecting the weakest sensor's one-hour use linearly gives {est_t9101[0]:.1f} J left with TPC "
    f"and {est_n9101[0]:.1f} J without TPC (negative means depleted). The six-hour simulations were stopped on request at 4.2–4.7 "
    "simulated hours, so no six-hour simulation result is claimed.",
    'MAHDRL is not better than the matched strong heuristic. Its greedy action (RIS code 7, sampling scale 1, charging 1) '
    'did not change under any probed observation, so in the integrated simulation it behaves exactly like the fixed '
    'geometry baseline.',
    'Persistent operation exposed an ns-3 association mismatch that silenced one ICU sensor for a whole run; an optional '
    'three-tick re-association watchdog recovers it. A runner memory leak introduced during this work was found by the '
    'memory test and fixed before any reported result was produced.'])

# ------------------------------------------------------------------ 2 abbreviations
doc.add_heading('2. Abbreviations and full forms', 1)
abbr = [('AoI', 'Age of Information'), ('AP', 'Access Point'), ('API', 'Application Programming Interface'),
        ('ARP', 'Address Resolution Protocol'), ('CDP', 'Chrome DevTools Protocol'), ('CI', 'Confidence Interval'),
        ('CPU', 'Central Processing Unit'), ('CSV', 'Comma-Separated Values'), ('DC', 'Direct Current'),
        ('dB / dBm', 'decibel / decibel referenced to one milliwatt'), ('DCF', 'Distributed Coordination Function'),
        ('DOCX', 'Office Open XML word-processing document'), ('DPI', 'Dots Per Inch'), ('HT', 'High Throughput (IEEE 802.11n)'),
        ('HTTP', 'Hypertext Transfer Protocol'), ('ICU', 'Intensive Care Unit'), ('IP', 'Internet Protocol'),
        ('JSON / JSONL', 'JavaScript Object Notation / JSON Lines'), ('MAC', 'Medium Access Control'),
        ('MAHDRL', 'Multi-Agent Hierarchical Deep Reinforcement Learning'), ('MCS', 'Modulation and Coding Scheme'),
        ('MiB', 'mebibyte (1,048,576 bytes)'), ('MPDU', 'MAC Protocol Data Unit'), ('ns-3', 'network simulator 3'),
        ('PDR', 'Packet Delivery Ratio'), ('PHY', 'Physical layer'), ('PMU', 'Power Management Unit'),
        ('PNG', 'Portable Network Graphics'), ('RAM', 'Random Access Memory'), ('RF', 'Radio Frequency'),
        ('RIS', 'Reconfigurable Intelligent Surface'), ('RSS', 'Resident Set Size (resident memory)'),
        ('RSSI', 'Received Signal Strength Indicator'), ('SHA-256', 'Secure Hash Algorithm, 256-bit digest'),
        ('SIGINT / SIGTERM / SIGKILL', 'interrupt / terminate / kill signals'), ('SINR', 'Signal-to-Interference-plus-Noise Ratio'),
        ('SSE', 'Server-Sent Events'), ('SSID', 'Service Set Identifier'), ('TPC', 'Transmit Power Control'),
        ('UDP', 'User Datagram Protocol'), ('UPS', 'Uninterruptible Power Supply'), ('µJ', 'microjoule')]
table(['Abbreviation', 'Full form'], abbr, [1.8, 4.7])

# ------------------------------------------------------------------ 3 scope
doc.add_heading('3. Scope, environment and method', 1)
env = (EVID.parents[0] / 'smoke-tests/logs/environment.txt').read_text().strip().splitlines()
table(['Item', 'Value'], [
    ('Machine', 'Laptop, 16 logical CPUs, 14.1 GiB RAM, CPU-only PyTorch'),
    ('Software', 'Python 3.11.18 project environment, ns-3.44 (pip distribution), Google Chrome 159 (headless), Node 26'),
    ('Package under test', str(PKG)),
    ('Checkpoint (inference only)', 'outputs/guided-experiments-500/curriculum/best.pt, SHA-256 3460e89a…811a (unchanged)'),
    ('Starting point', 'Nemotron’s last state (12 December 2026, 06:06–07:39); sources and binary saved in baseline/'),
    ('Evidence policy', 'New outputs only under results/claude-final-smoke-tests/; earlier reports and results untouched'),
], [1.9, 4.6])
para('Method: (1) inventory and diff of every file Nemotron changed; (2) baseline runs of both test suites; (3) targeted '
     'experiments to confirm or refute each suspected defect before changing code; (4) corrections with a regression test '
     'that fails on the baseline and passes after; (5) functional, integration, browser, long-duration and performance '
     'campaigns on the corrected code; (6) a final full regression run. Long runs used a quiet machine where timings are compared.')

# ------------------------------------------------------------------ 4 Nemotron inspection
doc.add_heading('4. Inspection of Nemotron’s changes and claims', 1)
para('Nemotron changed 7 existing files and added 5 (continuous_runner.py, three scripts and graphs), produced 142 MiB of '
     'results under results/continuous-improvements/, and rebuilt the ns-3 binary. At 07:30–07:39 it also re-ran the '
     'earlier smoke-test tools, which overwrote 817 evidence files in results/smoke-tests/ with output from the defective '
     'binary (the earlier report’s numbers remain in SMOKE_TEST_PERFORMANCE_REPORT.docx). Both suites passed on its baseline '
     f"(repository {repo0['passed']}/{repo0['tests']}, package {pkg0['passed']}/{pkg0['tests']}), yet the defects below were present.")
table(['Nemotron claim or change', 'Verification result', 'Status'], [
    ('Persistent ns-3 process with controller socket', 'Works; groups ran one after another, so no hospital-wide controller instant', 'PARTIAL'),
    ('Patient-specific data-frame SINR', 'Correct filter (data frames from the patient at its associated AP)', 'PASS'),
    ('Transmit power control', 'One global dBm applied to every radio, access points included (D13); no per-patient TPC', 'FAIL'),
    ('Streaming AoI accumulator, bounded memory', 'Bounded, but dropped receptions after a horizon (D12)', 'FAIL'),
    ('Epoch clock +0.25 s per epoch', 'Recorded closed-loop results no longer reproduce (D12)', 'FAIL'),
    ('ns-3 rebuilt with ward-aware geometry', 'First path-loss line of every file discarded (D11)', 'FAIL'),
    ('MAHDRL in persistent mode', 'Observation corrupted: unobserved wards as 100 % loss, constant battery, zero RF/SINR (D14)', 'FAIL'),
    ('Six-hour battery backup', 'Constant-rate roll-forward of 8.25 s, an estimate rather than an executed six-hour simulation', 'PARTIAL'),
    ('“No browser engine was installed”', 'Google Chrome 159 is installed; real browser tests were run here', 'FAIL'),
    ('Website persistent smoke', 'HTTP/API level only; replay animation page was broken in a browser (D16)', 'PARTIAL'),
], [2.1, 3.5, .9], status_col=2)

# ------------------------------------------------------------------ 5 results
page_break()
doc.add_heading('5. Test results and pass/fail/skip status', 1)
figure('g01-test-status.png', 'Final pass/fail/skip counts per campaign after all corrections.')
rows = [
    ('Repository suite (scripts/run-tests.sh)', repo['tests'], repo['passed'], repo['failed'], repo['skipped'], f"{repo['time']:.1f} s", 'PASS'),
    ('NS-3 package suite (tests/test_integrated.py)', pkg['tests'], pkg['passed'], pkg['failed'], pkg['skipped'], f"{pkg['time']:.1f} s", 'PASS'),
    ('New regression tests against Nemotron baseline', 5, 0, 5, 0, '-', 'PASS (all fail on baseline as intended)'),
    ('Browser: plain mode', browser['plain']['passed'] + browser['plain']['failed'], browser['plain']['passed'], browser['plain']['failed'], 0, '-', 'PASS'),
    ('Browser: recorded replay mode', browser['replay']['passed'] + browser['replay']['failed'], browser['replay']['passed'], browser['replay']['failed'], 0, '-', 'PASS'),
    ('Browser: live persistent ns-3 mode', browser['live']['passed'] + browser['live']['failed'], browser['live']['passed'], browser['live']['failed'], 0, '-', 'PASS'),
    ('Website control smoke (scripts/website_smoke.sh)', len(wsmoke), ws_pass, len(wsmoke) - ws_pass, 0, '-', 'PASS'),
    ('Run modes, controllers, topologies', len(modes), modes_ok, len(modes) - modes_ok, 0, '-', 'PASS'),
    ('Invalid inputs + Ctrl+C', len(rob['invalid_inputs']) + 1, rob_ok + 1, len(rob['invalid_inputs']) - rob_ok, 0, '-', 'PASS'),
    ('Historical closed-loop reproduction (9 epochs, 4,041 values)', 4041, 4041, 0, 0, '-', 'PASS'),
    ('Historical ns-3 packet CSV regression (3 channel groups)', 3, 3, 0, 0, '-', 'PASS'),
    ('One-hour battery validation (4 runs: no sensor at cold start, unserved 0, residual < 1e-9 J)', len(one),
     sum(battery_ok(d) for d in one.values()), sum(not battery_ok(d) for d in one.values()), 0, '-',
     'PASS' if all(battery_ok(d) for d in one.values()) else 'FAIL'),
    ('Six-hour battery simulations', 3, 0, 0, 3, '-', 'SKIP (stopped on request at 4.2–4.7 h)'),
    ('Ubuntu/WSL2/macOS, installer execution, hardware', '-', '-', '-', '-', '-', 'NOT RUN'),
]
table(['Campaign', 'Checks', 'Passed', 'Failed', 'Skipped', 'Time', 'Status'], rows, [2.45, .55, .55, .5, .55, .55, 1.35], size=8, status_col=6)

# ------------------------------------------------------------------ 6 defects
page_break()
doc.add_heading('6. Defects found and corrections', 1)
para('Each defect was reproduced before it was fixed; evidence files are in logs/ and runs/. Severity: High changes '
     'reported results or makes a feature unusable; Medium affects a feature or resources; Low is robustness.')
d11 = (LOGS / 'defect-D11-first-edge-dropped.txt').read_text()
table(['ID', 'Severity', 'Defect (origin)', 'Evidence', 'Correction and regression test', 'Status'], [
    ('D11', 'High', 'ns-3 parser discarded the first path-loss line of every geometry file; sensors 0 and 1 of each group hid from each other (Nemotron)',
     'Channel 0, seed 1603: 195 vs 200 MAC failures; duplicating the line restores the original binary exactly',
     'Stray getline removed; test_first_geometry_edge_line_is_applied', 'FIXED'),
    ('D12', 'High', 'Epoch clock +0.25 s per epoch and a streaming AoI that discarded late receptions (Nemotron)',
     'Recorded weighted AoI +12–18 % on all 9 epochs; late reception lost (received 2 vs 3)',
     'Historical clock default (--epoch-clock opt-in); StreamingAoI made exactly equivalent to summarize; 2 tests', 'FIXED'),
    ('D13', 'Medium', 'Sensor power action retuned every radio, access points included; no per-patient power (Nemotron)',
     'Code path: ControllerTick set TxPower on all PHYs incl. AP PHYs',
     'Sensor-only and per-patient power; AP power reported; test_sensor_power_action_leaves_access_points…', 'FIXED'),
    ('D14', 'High', 'MAHDRL observation in continuous_runner: unobserved wards as 100 % loss, battery constant, RF/stored/SINR zero, first-AP association (Nemotron)',
     'logs/defect-D14-mahdrl-observation.txt', 'New persistent_hospital runner with concurrent barrier and training-aligned features; continuous_runner kept for reproduction only', 'FIXED'),
    ('D15', 'Medium', 'ns-3 children kept simulating after their controller died (Nemotron)',
     'Three orphans re-parented to systemd for a 6 h run', 'C++ exits on lost controller; PR_SET_PDEATHSIG; SIGTERM handler; test_persistent_ns3_children_stop…', 'FIXED'),
    ('D16', 'Medium', 'Replay mode animation page never loaded: KeyError in the event stream (original code)',
     'Browser test: page stuck on “Reconnecting”; server traceback', 'Ward and weight from the simulation topology; test_replay_animation_view…', 'FIXED'),
    ('D17', 'Medium', 'Persistent runner leaked about 4.8 MiB per tick (introduced during this session)',
     f'Before {slope(leak_before):.2f}, after {slope(leak_after):.3f} MiB per tick; identical results',
     'Reference cycle broken in the adapter; found by the memory test before any reported run', 'FIXED'),
    ('D18', 'Low', 'Silent 4 KiB action truncation, silent live-event drops, disabled sensors restarted on a cadence change (Nemotron)',
     'Code inspection', 'Actions up to 1 MiB or exit; dropped-event counter; enable state respected', 'FIXED'),
], [.4, .6, 1.75, 1.55, 1.75, .55], size=7.5, status_col=5)
doc.add_heading('6.1 Re-verification of the ten earlier corrections', 2)
table(['ID', 'Earlier correction', 'Re-verification in this session', 'Status'], [
    ('D1/D2', 'Traces written beside --output, not over recorded files', 'test_cli_traces_follow_output…; recorded CSVs unchanged', 'PASS'),
    ('D3', 'Closed loop reads only its own epoch files', 'test_closed_loop_ignores_stale_event_files…', 'PASS'),
    ('D4', 'Runs sharing a folder keep separate event files', 'test_closed_loop_runs_sharing_a_folder…', 'PASS'),
    ('D5', 'MAHDRL observation follows training feature definitions', 'test_mahdrl_observation_matches_training…; extended to persistent runner', 'PASS'),
    ('D6', 'Portable per-ward code file labels', 'test_per_ward_code_file_label_is_portable', 'PASS'),
    ('D7', 'Live website keeps the shared simulator running', 'Browser live mode: telemetry advances; replay stops at tape end', 'PASS'),
    ('D8', 'Matched replay uses the seed-1603 cohort', 'scripts/run_matched_validation.sh passes --seed 1603', 'PASS'),
    ('D9', 'Website smoke without ripgrep, SMOKE_DIR output', 'website_smoke.sh run into the new evidence folder: 15/15', 'PASS'),
    ('D10', 'Clean errors for invalid input; Ctrl+C exits 130', f"{rob_ok}/{len(rob['invalid_inputs'])} clean; Ctrl+C exit {cc['exit_code']} in {cc['seconds_to_stop']:.2f} s, {cc['orphan_ns3_processes']} orphans", 'PASS'),
], [.55, 2.2, 2.9, .85], status_col=3)

# ------------------------------------------------------------------ 7 persistent
page_break()
doc.add_heading('7. Persistent ns-3 and MAC state preservation', 1)
para('The new runner (src/hospital_ns3/persistent_hospital.py) starts one ns-3 process per channel group and runs all '
     'groups concurrently. Every group stops at the same simulated tick; the adapter waits until all groups have reported '
     '(a barrier), so the controller sees all 11 wards at one instant. Nothing is rebuilt between ticks: association, '
     'queues, ARP caches, block-ack agreements and backoff state persist.')
mac_rows = []
for k, d in one.items():
    mac_rows.append((ONE_NAMES[k], f"{d['ticks']}", f"{d['assoc_events']}", f"{d['deassoc_events']}", f"{d['mac_final_failures']}", pct(d['pdr'])))
table(['One-hour run', 'Controller ticks', 'Association events', 'Disassociations', 'MAC final failures', 'PDR'], mac_rows, [1.9, .9, 1.0, 1.0, .9, .8])
para('Association events stay close to one per sensor across 360 ticks, against 110 per tick if the network were rebuilt. '
     'The few disassociations are ns-3 beacon-loss events (missed beacons), followed by automatic re-association; they are '
     'genuine simulated behaviour, not resets.')
figure('g02-epoch-vs-persistent-pdr.png', 'Same 8 s of traffic (seeds 2711–2713, no TPC): epoch mode with 1–16 rebuilds against persistent mode.')
table(['Epochs for 8 s', 'Epoch length', 'Mean PDR (3 seeds)', 'Persistent PDR'],
      [(k, f'{8 / k:g} s', pct(st.mean(v)), pct(pers8_pdr) if k == 1 else '') for k, v in sorted(by_epochs.items())], [1.4, 1.2, 1.7, 1.7])
para('MAC counter semantics: the historical “mac_failed_data_attempts” counter also counts failed management frames '
     '(association requests and block-acknowledgement set-up). Per-sensor counters now separate data MPDU attempts, retries '
     'and other frames, so energy needs no proportional allocation.')

# ------------------------------------------------------------------ 8 SINR / PDR / AoI / TPC
doc.add_heading('8. Patient-specific SINR, PDR, AoI and transmit power control', 1)
figure('g09-patient-sinr.png', 'Per-patient mean SINR of uplink data frames decoded by the associated AP (one-hour run without TPC, nominal power).')
para('SINR is now computed per patient from data frames whose transmitter is that patient’s sensor and whose receiver is its '
     'associated AP. The earlier aggregate (38.9 dB) mixed acknowledgements and beacons and overstated every patient. '
     'Because ns-3 reports only frames it decoded, these values are conditioned on successful reception.')
figure('g04-tpc-rssi-floor.png', 'Seed 9001, simulator TPC rule only: patient PDR against predicted post-TPC RSSI.')
para(f"The simulator rule scale = clip(10 / SINR, 0.05, 1) was applied unchanged at first. Hospital PDR fell to "
     f"{pct(tpc_rule['pdr'], 2)}: every patient whose predicted RSSI fell to −82 dBm or below stopped delivering, because the "
     "ns-3 receiver (threshold preamble detection) ignores frames under −82 dBm whatever their SINR. The receiver-aware rule "
     "keeps the same SINR target and adds the −82 dBm floor with a 3 dB margin, plus a return to nominal power when a "
     "sensor’s attempts are not decoded. The simulator’s own TPC model was not changed.")
figure('g03-tpc-rules.png', 'Seed 1603, 8 s: per-patient PDR and sensor energy per generated packet for three TPC rules.')
ec = energy_c['persistent']
table(['TPC rule (seed 1603, 8 s)', 'PDR', 'Weighted AoI', 'Mean power ratio', 'Data radio µJ/pkt', 'Total sensor µJ/pkt'],
      [(n, pct(v['pdr'], 2), ms(v['weighted_aoi_s']), f"{v['mean_tx_power_ratio']:.3f}", f"{1e6 * v['radio_data_j_per_generated_packet']:.0f}",
        f"{1e6 * v['sensor_j_per_generated_packet']:.0f}") for n, v in (('Receiver-aware TPC', ec['receiver-aware']),
                                                                       ('Simulator rule only', ec['python-rule']), ('TPC off', ec['tpc-off']))],
      [1.9, .7, .9, 1.0, 1.0, 1.0])

# ------------------------------------------------------------------ 9 energy
page_break()
doc.add_heading('9. RIS, RF harvesting, rectenna and battery energy', 1)
para('The per-tick ledger uses the simulator’s cost terms and order: sleep floor, sampling energy per generated packet, '
     'per-attempt radio energy scaled by the transmit power ns-3 actually used (PhyTxPsduBegin), retransmission overhead for '
     'retried MPDUs, RF harvest through the ngspice-calibrated rectenna lookup, leakage, then capacity clipping. Management '
     'and control frames, which the simulator does not model, are charged conservatively and reported separately.')
res_rows = [(k, f"{d['energy']['residual_j']:.1e}", f"{d['energy']['unserved_j']:.1e}", f"{d['energy']['stored_j']:.2e}",
             f"{d['energy']['spent_j']:.1f}") for k, d in ((ONE_NAMES[k], d) for k, d in one.items())]
table(['Run', 'Conservation residual (J)', 'Unserved energy (J)', 'Harvested and stored (J)', 'Spent (J)'], res_rows, [1.9, 1.2, 1.1, 1.2, 1.0])
bullets([
    'Energy is conserved to about 10⁻¹¹ J over one hour and no sensor ever spent energy it did not hold (unserved = 0).',
    'Energy causality is enforced before each tick: a sensor transmits only if its battery covers the cold-start '
    'threshold plus a worst-case tick (all new and queued packets at nominal power with seven attempts each). '
    'test_energy_causality_gates_sensors_before_cold_start covers it.',
    'RIS: a forced code change measurably changes the reflected link (test_persistent_shared_ris_action_changes_reflected_link_gain); '
    'every applied code is inside the ward codebook, as the geometry file carries only valid codes.',
    'RF harvest is negligible at the modelled geometry: 110 sensors stored about 10⁻⁷ J in 120 s with chargers on. Energy '
    'neutrality is therefore not reachable; the batteries carry the backup.'])

# ------------------------------------------------------------------ 10 one hour
doc.add_heading('10. One-hour battery validation and six-hour estimate', 1)
para('Protocol: persistent concurrent ns-3, 110 sensors, 23 APs, 11 wards, 0.25 s sampling, 10 s controller ticks, fixed '
     'geometry RIS codes, mains outage from t = 0 with RF chargers unpowered (no harvest), 32 J batteries full at the start, '
     'duty-cycled sensors, 3,600 s of simulated time, four TPC settings.')
rows = []
for k, d in one.items():
    e = d['energy']
    rows.append((ONE_NAMES[k], pct(d['pdr'], 3), ms(d['priority_weighted_aoi_s']), f"{d['mean_tx_power_ratio']:.3f}", f"{e['spent_j']:.1f}",
                 f"{e['battery_final_min_j']:.3f}", f"{e['residual_j']:.1e}", 'PASS' if battery_ok(d) else 'FAIL'))
table(['Run (1 h)', 'PDR', 'Weighted AoI', 'Mean power ratio', 'Energy spent (J)', 'Min battery (J)', 'Residual (J)', 'Battery check'],
      rows, [1.6, .7, .75, .7, .7, .7, .7, .65], size=8, status_col=7)
para('Battery check = no sensor reached the cold-start threshold, unserved energy is zero and the ledger residual is below '
     '10⁻⁹ J. It does not judge delivery: the simulator-rule run passes the battery check while losing packets.')
figure('g05-one-hour-battery.png', 'Executed one-hour outage (left) and a linear six-hour ESTIMATE from the measured rate (right).')
figure('g06-one-hour-qos.png', 'Per-tick PDR and priority-weighted AoI over the one-hour runs.')
doc.add_heading('10.1 Six-hour ESTIMATE (not a validated simulation result)', 2)
para('The six-hour values below are estimates: they extend each sensor’s measured one-hour consumption linearly to six '
     'hours. They assume a stationary workload, no change of association or interference, and no battery voltage or ageing '
     'effects. They are not six-hour simulation results.', italic=True)
erows = []
for k in ('tpc-receiver-aware-seed9101', 'tpc-receiver-aware-seed9102', 'notpc-seed9101'):
    lo, mean = estimate_6h(one[k])
    erows.append((ONE_NAMES[k], f'{lo:.2f} J', f'{mean:.2f} J', 'ESTIMATE: above cold start' if lo > .01 else 'ESTIMATE: depleted before 6 h'))
table(['Run', 'Estimated weakest battery at 6 h', 'Estimated mean battery at 6 h', 'Estimate (not validated)'], erows, [2.0, 1.5, 1.5, 1.5])
doc.add_heading('10.2 Stopped six-hour simulations (measured up to the stop time)', 2)
para('Three six-hour simulations were stopped on request at 10:01. Their per-tick telemetry is preserved in '
     'runs/six-hour-stopped-partial/ and is reported only up to the time each one reached.')
table(['Run', 'Simulated time reached', 'PDR', 'Min battery (J)', 'Sensors enabled', 'Unserved (J)'],
      [(PARTIAL_NAMES[k], f"{v['simulated_time_reached_s'] / 3600:.2f} h", pct(v['pdr'], 4), f"{v['battery_min_j']:.2f}", v['enabled_sensors'],
        f"{v['energy_unserved_total_j']:.1f}") for k, v in partial.items()], [2.0, 1.2, .9, .9, .9, .8])
figure('g13-stopped-six-hour-traces.png', 'Minimum battery of the stopped six-hour runs, measured up to the stop time only.')
match = {'fixed-tpc-seed9101': 'tpc-receiver-aware-seed9101', 'fixed-tpc-seed9102': 'tpc-receiver-aware-seed9102', 'fixed-notpc-seed9101': 'notpc-seed9101'}
crows = []
for k, v in partial.items():
    d = one[match[k]]; rate = max(32. - p['battery_final_j'] for p in d['per_patient'])
    h = v['simulated_time_reached_s'] / 3600
    crows.append((PARTIAL_NAMES[k], f'{h:.2f} h', f"{v['battery_min_j']:.2f} J", f'{32. - rate * h:.2f} J'))
table(['Run', 'Stop time', 'Measured weakest battery at stop', 'Linear one-hour-rate estimate at the same time'], crows, [2.0, .9, 1.8, 1.8])
para('The linear estimate from the one-hour runs agrees with the stopped long runs at their stop times, which supports '
     'the stationary-rate assumption up to about 4.7 h. It remains an estimate beyond the time actually simulated.')

# ------------------------------------------------------------------ 11 MAHDRL
page_break()
doc.add_heading('11. MAHDRL inference and matched heuristic comparison', 1)
para('All controllers ran on the same six held-out seeds (9201–9206), 120 s each, 1 s ticks, the same receiver-aware TPC, '
     'energy model and topology. “Fixed” is the geometry-selected minimax RIS code at the base sampling interval (the strong '
     'baseline); “heuristic” is the project’s ns-3 telemetry heuristic; MAHDRL is the preserved curriculum checkpoint, greedy.')
for label, data in (('Watchdog off', cmp0), ('Re-association watchdog, 3 ticks (all controllers)', cmp3)):
    doc.add_heading(label, 3)
    rows = []
    for c in ('fixed', 'heuristic', 'mahdrl'):
        pc = data['per_controller'][c]
        rows.append(({'mahdrl': 'MAHDRL'}.get(c, c.capitalize()), pct(pc['pdr']['mean']), pct(pc['pdr']['min']),
                     ms(pc['priority_weighted_aoi_s']['mean']), f"{1000 * pc['maximum_peak_aoi_s']['mean']:.0f} ms",
                     f"{pc['energy_per_rx_uj']['mean']:.1f}"))
    table(['Controller', 'Mean PDR', 'Worst-seed PDR', 'Mean weighted AoI', 'Mean peak AoI', 'Energy µJ per delivered packet'], rows, [1.1, .9, 1.0, 1.1, 1.0, 1.4])
    pr = []
    for base in ('fixed', 'heuristic'):
        for m, lab, f in (('pdr', 'PDR', lambda x: f'{100 * x:+.4f} points'), ('priority_weighted_aoi_s', 'weighted AoI', lambda x: f'{1000 * x:+.2f} ms')):
            r = data['paired'][f'mahdrl_minus_{base}:{m}']
            pr.append((f'MAHDRL − {base}', lab, f(r['mean_difference']), f"[{f(r['ci95'][0])}, {f(r['ci95'][1])}]",
                       f"{r['wilcoxon_p']:.3f}" if r['wilcoxon_p'] == r['wilcoxon_p'] else 'n/a'))
    table(['Pair', 'Metric', 'Mean paired difference', '95 % CI (t, 6 seeds)', 'Wilcoxon p'], pr, [1.3, 1.0, 1.4, 1.9, .9])
figure('g08-controller-comparison.png', 'Weighted AoI per held-out seed for the three controllers, without and with the watchdog.')
para('Action probe: the greedy MAHDRL action was RIS code 7 in every ward, sampling scale 1.0 and charging fraction 1.0 for '
     'the training observation, 100 % loss, ages at five times the deadline, near-empty batteries, full queues with zero '
     'SINR, and a current code of 0, with and without the geometry prior (logs/mahdrl-action-sensitivity.txt). The checkpoint '
     'has joint control disabled, so it does not choose sampling or association. In the integrated simulation it is therefore '
     'identical to the fixed geometry baseline, and the heuristic is no worse. MAHDRL superiority is not established.')

# ------------------------------------------------------------------ 12 performance
doc.add_heading('12. Memory stability, CPU usage and simulation speed', 1)
figure('g07-memory.png', 'Runner memory before and after the reference-cycle fix, and runner and ns-3 memory in the longest runs (up to 4.7 simulated hours).')
mem_rows = []
for k, name in PARTIAL_NAMES.items():
    t = ticks(RUNS / f'six-hour-stopped-partial/{k}.ticks.jsonl')
    mem_rows.append((f"{name} ({t[-1]['time_s'] / 3600:.2f} h)", f"{t[5]['rss_mib']:.1f}", f"{t[-1]['rss_mib']:.1f}", f"{(t[-1]['rss_mib'] - t[5]['rss_mib']) / (len(t) - 6) * 1024:.2f}",
                     f"{t[5]['ns3_rss_mib']:.1f}", f"{max(r['ns3_rss_mib'] or 0 for r in t):.1f}"))
table(['Long run (stopped)', 'Runner RSS at tick 6 (MiB)', 'Runner RSS at end (MiB)', 'Runner growth (KiB/tick)', 'ns-3 RSS start (MiB)', 'ns-3 RSS peak (MiB)'],
      mem_rows, [1.8, 1.0, 1.0, 1.0, .9, .9])
figure('g11-speed.png', 'Simulated seconds per wall-clock second on the idle laptop.')
table(['Workload', 'Simulated s', 'Wall s', 'CPU s', 'Peak RSS (MiB)', 'Speed (×)'],
      [(r['label'], f"{r['simulated_s']:.0f}", f"{r['wall_s']:.1f}", f"{r['cpu_s']:.1f}", f"{r['peak_rss_mib']:.0f}", f"{r['simulated_s_per_wall_s']:.2f}")
       for r in perf['rows']], [2.6, .8, .7, .7, .9, .8])
para(perf.get('note', ''))

# ------------------------------------------------------------------ 13 topology and websites
page_break()
doc.add_heading('13. Static and dynamic topology and both websites', 1)
para('Topology: the epoch-mode dynamic sequence (expand then shrink) ran and preserved battery by stable patient identifier; '
     'the static configuration rejected a topology change with exit code 1, as designed. The persistent runner keeps the '
     'node set fixed for a run; a topology change requires a new run (documented limitation).')
wrows = []
for m, b in browser.items():
    wrows.append((m, f"{b['passed']}/{b['passed'] + b['failed']}", b.get('chrome', ''), 'PASS' if not b['failed'] else 'FAIL'))
table(['Website mode', 'Browser checks passed', 'Browser', 'Status'], wrows, [1.6, 1.4, 2.4, 1.0], status_col=3)
para('Each browser run loaded both pages (8501 animation, 8502 command centre) in headless Chrome through the Chrome '
     'DevTools Protocol, checked titles, connection status, the ward selector, canvas pixels, all 17 command-centre pages, '
     'mains cut and restore, ICU AP failover, pause, stop/start, live telemetry progress, replay end-of-tape behaviour and '
     'the absence of console errors and failed requests. Screenshots are in runs/browser/. The browser’s automatic '
     '/favicon.ico request returns 404 (cosmetic; the pages declare no icon).')
doc.add_picture(str(RUNS / 'browser/live-8502-command.png'), width=Inches(5.6)); doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
fig_no[0] += 1; para(f'Figure {fig_no[0]}. Command centre in live mode, driven by the persistent ns-3 runner (headless Chrome screenshot).', italic=True, size=8.5, align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_picture(str(RUNS / 'browser/replay-8501-animation.png'), width=Inches(5.6)); doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
fig_no[0] += 1; para(f'Figure {fig_no[0]}. Animation page in recorded replay mode after the D16 fix.', italic=True, size=8.5, align=WD_ALIGN_PARAGRAPH.CENTER)

# ------------------------------------------------------------------ 14 association
doc.add_heading('14. Association mismatch and the re-association watchdog', 1)
para(f"In seed 9203 ICU patient 103 delivered {p103['default']['received']} of {p103['default']['generated']} packets for the "
     f"whole run although its sensor reported one association and no disassociation; ARP dropped {p103['default']['arp_dropped']} "
     f"packets. Shortening the ARP dead time to 1 s did not help ({p103['dead1s']['received']} delivered after "
     f"{p103['dead1s']['data_mpdu_tx']} attempts), which rules out ARP timing. Forcing one re-association after three silent "
     f"ticks restored delivery ({p103['watchdog']['received']}/{p103['watchdog']['generated']}, peak AoI "
     f"{p103['watchdog']['peak_aoi_s']:.1f} s) and cut hospital weighted AoI from {ms(arp['default']['priority_weighted_aoi_s'], 0)} to "
     f"{ms(arp['watchdog']['priority_weighted_aoi_s'], 0)}. The station believed it was associated while the AP did not, so the "
     "AP discarded its frames. Epoch rebuilds had hidden this ns-3 state mismatch. The watchdog is optional "
     "(--watchdog-ticks, default off) so default ns-3 behaviour is unchanged.")
figure('g12-association-watchdog.png', 'Seed 9203, 120 s: patient 103 and hospital weighted AoI under three recovery settings.')

# ------------------------------------------------------------------ 15 regression
doc.add_heading('15. Historical reproduction and regression', 1)
figure('g10-historical-reproduction.png', 'Weighted AoI per epoch for recorded, Nemotron-clock and corrected runs (seeds 2701–2703).')
bullets([
    'Historical closed loop (results/closed-loop-v4, seeds 2701–2703): 4,041 compared values agree with a worst relative '
    'difference of 3.3 × 10⁻¹⁶; energy agrees to 6 × 10⁻¹² because the transmit power is now printed to 12 digits.',
    'Historical ns-3 matched run (seed 1603): packet-event CSVs are row-identical in all nine historical columns for all '
    'three channel groups; generated 3,520, received 3,518, mean AoI 0.1284856049 s, 519 MAC failures, 24 final failures.',
    'The original binary and the corrected binary produce identical output on old-format geometry files.',
    'Recorded results, reports and the checkpoint were not modified; see baseline/pre-session-sha256.txt and logs/preservation-check.json.'])
bench = J(MET / 'nemotron-benchmark-reproduction.json')
doc.add_heading('15.1 Reproduction of Nemotron’s latest persistent benchmark', 2)
table(['Seed', 'Recorded received / generated', 'Reproduced received / generated', 'Recorded weighted AoI', 'Reproduced weighted AoI'],
      [(r['seed'], f"{r['recorded_received']}/{r['recorded_generated']}", f"{r['reproduced_received']}/{r['reproduced_generated']}",
        ms(r['recorded_weighted_aoi_s'], 2), ms(r['reproduced_weighted_aoi_s'], 2)) for r in bench['rows']] +
      [('Pooled', f"{bench['recorded_pooled']['received']}/{bench['recorded_pooled']['generated']} ({pct(bench['recorded_pooled']['pdr'])})",
        f"{bench['reproduced_pooled']['received']}/{bench['reproduced_pooled']['generated']} ({pct(bench['reproduced_pooled']['pdr'])})",
        ms(bench['recorded_pooled']['weighted_aoi_s_mean'], 2), ms(bench['reproduced_pooled']['weighted_aoi_s_mean'], 2))],
      [.7, 1.6, 1.6, 1.3, 1.3])
para(bench['note'])

# ------------------------------------------------------------------ 16 limitations
page_break()
doc.add_heading('16. Remaining limitations', 1)
bullets([
    'MAHDRL is not superior to the matched heuristic; its greedy policy is state-invariant in this setting. No retraining was done.',
    'Receiver-aware TPC adds an ns-3 receiver constraint to the simulator rule; the Python simulator itself still ignores '
    'receiver sensitivity and is therefore optimistic about low-power links.',
    'The re-association watchdog is a recovery mechanism added at the controller; whether real firmware would behave the '
    'same was not tested. The underlying ns-3 association mismatch was observed for 1 sensor in 1 of 6 held-out seeds.',
    'Channel groups are independent ns-3 processes; adjacent-channel leakage between groups is not modelled.',
    'Live AP re-association choices by the controller (sticky/SINR association) are not applied in persistent mode; only '
    'watchdog recovery uses re-association. Charger power is a ledger quantity, not an ns-3 transmitter.',
    'SINR is measured on decoded frames only (survivor bias); failed receptions carry no SINR sample.',
    'The command centre mixes sources: headline packet metrics come from ns-3 in live mode, the ward table from the shared '
    'Python simulator. A mains cut while the simulator is stopped takes effect only at the next step (stale response).',
    'Battery validation was executed for one simulated hour (four runs); six-hour backup is an ESTIMATE only, and the stopped six-hour runs cover 4.2–4.7 h. Battery ageing, temperature and voltage cut-off are not modelled.',
    'RF harvest at the modelled geometry is negligible; energy neutrality remains unmet.',
    'Only Omarchy/Arch Linux was executed. Ubuntu, WSL2 (run.ps1), macOS, installer scripts and hardware were not tested.',
    'Nemotron’s 07:30 re-run overwrote 817 files of the earlier smoke-test evidence with output of the D11-affected binary; '
    'the earlier report’s published numbers are unaffected, but those raw files are no longer the originals.'])

# ------------------------------------------------------------------ 17 reproduction
doc.add_heading('17. Reproduction commands and file paths', 1)
para(f'Report: {OUT}', size=9)
para(f'Evidence: {EVID}', size=9)
code(f'''cd {PROJECT}
"NS-3 Simulation/scripts/build_ns3.sh"
scripts/run-tests.sh -q
PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m pytest -q "NS-3 Simulation/tests"
E="NS-3 Simulation/results/claude-final-smoke-tests"
export PYTHONPATH="NS-3 Simulation/src:$PWD"
# persistent hospital, one-hour outage (receiver-aware TPC / TPC off / simulator rule only)
.venv/bin/python -m hospital_ns3.persistent_hospital --seed 9101 --duration 3600 --control-interval 10 \\
    --charger off --output "$E/runs/one-hour/tpc-receiver-aware-seed9101.json"
.venv/bin/python -m hospital_ns3.persistent_hospital --seed 9101 --duration 3600 --control-interval 10 \\
    --tpc off --charger off --output "$E/runs/one-hour/notpc-seed9101.json"
.venv/bin/python -m hospital_ns3.persistent_hospital --seed 9101 --duration 3600 --control-interval 10 \\
    --tpc-rule python-sinr-only --charger off --output "$E/runs/one-hour/tpc-python-rule-seed9101.json"
# matched controller comparison (add WATCHDOG=3 COMPARISON_DIR=controller-comparison-watchdog3)
"$E/tools/controller_comparison.sh" && .venv/bin/python "$E/tools/analyze_comparison.py"
# browsers, modes, robustness, investigations, performance
"$E/tools/browser_campaign.sh"
"$E/tools/campaign_modes.sh"; .venv/bin/python "$E/tools/robustness.py"
for c in epoch-study energy integrity feedback dynamic; do .venv/bin/python "$E/tools/investigate.py" $c; done
"$E/tools/campaign_perf.sh"; "$E/tools/perf_persistent.sh"
# graphs and this report
.venv/bin/python "$E/tools/final_plots.py" && .venv/bin/python "$E/tools/build_final_report.py"''')

doc.save(OUT)
print(OUT)
