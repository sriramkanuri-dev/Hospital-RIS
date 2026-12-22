#!/usr/bin/env python3
"""Build editable Word guide from the measured result files in this folder."""
from pathlib import Path
import json, math
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
ROOT=Path(__file__).resolve().parents[1]
RES=ROOT/'results'

def read(name): return json.loads((RES/name).read_text())
py=read('python-matched-seed1603.json'); ns=read('ns3-reflected-seed1603.json'); rp=read('ns3-event-replay-summary.json')
cl_files=sorted((ROOT/'results/closed-loop-v4').glob('heuristic-seed*.json'))
cl_runs=[(p.stem,json.loads(p.read_text())) for p in cl_files]

doc=Document(); sec=doc.sections[0]
sec.top_margin=Inches(.65); sec.bottom_margin=Inches(.65); sec.left_margin=Inches(.75); sec.right_margin=Inches(.75)
styles=doc.styles
styles['Normal'].font.name='Aptos'; styles['Normal'].font.size=Pt(9.5)
for s,size,color in [('Title',28,'12324A'),('Heading 1',18,'12324A'),('Heading 2',13,'167D91'),('Heading 3',10,'12324A')]:
 st=styles[s];st.font.name='Aptos Display';st.font.size=Pt(size);st.font.color.rgb=RGBColor.from_string(color)
# header/footer
header=sec.header.paragraphs[0];header.text='HOSPITAL RIS–MAHDRL  |  INTEGRATED ns-3 SIMULATION';header.style='Caption'
footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
footer.add_run('Technical user guide  •  ')
fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');footer._p.append(fld)

def shade(cell,fill):
 tcPr=cell._tc.get_or_add_tcPr(); shd=OxmlElement('w:shd');shd.set(qn('w:fill'),fill);tcPr.append(shd)
def table(headers,rows,widths=None):
 t=doc.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.style='Light Shading Accent 1'
 for i,h in enumerate(headers):
  c=t.rows[0].cells[i];c.text=str(h);shade(c,'12324A')
  for r in c.paragraphs[0].runs:r.font.bold=True;r.font.color.rgb=RGBColor(255,255,255);r.font.size=Pt(8)
 for row in rows:
  cells=t.add_row().cells
  for i,v in enumerate(row):cells[i].text=str(v);cells[i].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
 for row in t.rows:
  for c in row.cells:
   for p in c.paragraphs:
    for r in p.runs:r.font.size=Pt(8)
 return t
def bullets(items):
 for x in items:doc.add_paragraph(x,style='List Bullet')
def code(s):
 p=doc.add_paragraph();p.paragraph_format.left_indent=Inches(.2);p.paragraph_format.space_after=Pt(2)
 r=p.add_run(s);r.font.name='Consolas';r.font.size=Pt(8);r.font.color.rgb=RGBColor.from_string('333333')
def caption(text):
 p=doc.add_paragraph(text,style='Caption');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
def figure(path,cap):
 if path.exists():
  doc.add_picture(str(path),width=Inches(6.3));caption(cap)

def page():doc.add_page_break()
# Cover
p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.add_run('\n\n')
r=p.add_run('INTEGRATED ns-3 SIMULATION\n');r.bold=True;r.font.size=Pt(17);r.font.color.rgb=RGBColor.from_string('167D91')
r=p.add_run('Hospital RIS–MAHDRL\nComplete User Guide');r.bold=True;r.font.size=Pt(28);r.font.color.rgb=RGBColor.from_string('12324A')
p=doc.add_paragraph('Architecture • Installation • Operation • Measured results • Reproducibility');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p=doc.add_paragraph('\nResearch software guide\n');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p=doc.add_paragraph('Evidence snapshot: selected 110-bed hospital, seed 1603, 8-second matched traffic experiment');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p=doc.add_paragraph('Prepared 11 December 2026 | Simulation evidence only; no clinical or hardware validation');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
page()
# Contents field

doc.add_heading('Contents',0)
for item in [
 '1. Purpose and evidence boundaries', '2. Hospital architecture', '3. Mathematical models and parameters',
 '4. Installation by operating system', '5. Build, run, stop and test', '6. Websites and telemetry',
 '7. Experimental results and graph interpretation', '8. Testing and reproducibility', '9. Troubleshooting',
 '10. Known limitations and future work', 'Appendix A. Abbreviation glossary', 'Appendix B. Artifact layout',
 '11. Persistent ns-3 controller-in-the-loop validation']:
 doc.add_paragraph(item)
page()

doc.add_heading('1. Purpose and evidence boundaries',0)
doc.add_paragraph('This folder joins the existing hospital mathematical model with ns-3 packet validation, recorded event analysis, persistent controller-in-the-loop experiments, website telemetry and separate RF/circuit energy accounting. It preserves the selected hospital configuration and the historical epoch-synchronous mode. The new persistent mode keeps one ns-3 process alive within each reused-channel group and receives controller actions at scheduled simulation-time barriers.')
doc.add_paragraph('Three evidence types must remain distinct: (a) mathematical simulation in Python, (b) packet-level Wi-Fi simulation in ns-3, and (c) circuit simulation/calibration in ngspice. There are no physical radio, RIS, rectenna or battery measurements in this package.')
table(['Mode','What runs','What it measures'],[
('Python','Existing shared hospital simulator; optional heuristic/MAHDRL policy','Modeled AoI, packet delivery abstractions, SINR, goodput approximation, RF/battery ledger'),
('Integrated ns-3','C++ ns-3.44 Wi-Fi topology and actual packet generation/reception callbacks','Packet counts, PDR, delay, payload goodput, MAC retries/final losses; replayable event timestamps'),
('Persistent ns-3 feedback','One long-lived ns-3 process per channel group with local controller socket barriers','Packet events, per-patient associated-AP data-frame SINR, dynamic sampling/TX/RIS controls; MAC state is not rebuilt inside a process'),
('Recorded replay','CSV receive/generation events from ns-3','Server-side time-average AoI and playback events; no new network simulation')])
doc.add_heading('2. Hospital architecture',0)
doc.add_paragraph('The selected topology contains ten general wards plus a dedicated intensive care unit (ICU) ward. There are 110 beds and patient sensor nodes, 23 data access points (APs), one shared passive reconfigurable intelligent surface (RIS) per ward, and one dedicated radio-frequency (RF) charging antenna per ward. Every patient bed has one sensor, rectenna and rechargeable battery. The central hospital server is the telemetry destination.')
table(['Per-site quantity','Selected value','Meaning'],[
('Wards','11','10 general wards + 1 ICU'),('Beds/sensors','110','One synthetic sensor per bed'),('Data APs','23','Communication infrastructure; APs do not charge sensors'),('Passive shared RIS panels','11','One phase-controlled reflector per ward'),('Dedicated RF chargers','11','One RF energy source per ward'),('Rectennas and batteries','110 each','One RF-to-DC receiver and energy store per bed'),('Communication carrier','2.4 GHz','Simulation value'),('Nominal communication bandwidth','20 MHz','Model configuration; not equal to application throughput'),('RIS elements','512 per panel','Discrete model element count'),('RIS phase resolution','2 bits','Four quantized phase states in the configured phase model'),('Element pitch / aperture','0.05 m / 1.20 m','Configured geometry; physical far-field assumptions need validation'),('Charging carrier','5.8 GHz','Simulation value; RIS response is frequency dependent')])
# diagram
doc.add_heading('2.1 Block diagram and data flow',1)
table(['Patient measurement / data path','Energy path'],[[
'Sensor packet → passive shared ward RIS reflection → selected data AP → wired/backhaul abstraction → central server → AoI and packet metrics',
'Dedicated ward RF charger → same passive RIS → bed rectenna → power management unit (PMU) → battery → sensor load']])
doc.add_paragraph('The RIS only changes reflection phase/amplitude within a passive coefficient constraint. It is not an IP router, packet-forwarding node, amplifier or independent transmitter. One common RIS phase configuration is used for all links in a ward during the represented control interval. APs carry patient data; dedicated chargers provide RF energy.')
doc.add_heading('2.2 Software data flow',1)
table(['Stage','Input → output'],[
('Configuration','Selected JSON → topology, radio, workload and energy parameters'),('Geometry/radio adapter','Ward geometry and RIS code selection → fixed ns-3 link/channel inputs'),('Packet simulator','Traffic + Wi-Fi/MAC → generation/reception events, retry and loss counters'),('Event analytics','CSV events → unique station mapping, PDR, delay, goodput and AoI integration'),('Website adapter','Live shared Python backend plus optional immutable event replay on ports 8501/8502')])
doc.add_heading('2.3 Epoch feedback and telemetry flow',1)
table(['At the epoch barrier','Next epoch control'],[
('Actual ns-3 generated/received timestamps, packet delivery, delay, payload goodput, MAC attempts and AP MonitorSnifferRx signal/noise samples',
 'Heuristic, fixed or existing MAHDRL actor selects per-ward RIS code, AP association mode, sensor sampling interval and RF charger duty'),
('Actual packet counts are combined with configured sensor energy costs; RF propagation and ngspice rectenna lookup compute modeled harvested DC energy',
 'Battery state keyed by patient ID is retained; depleted sensors are disabled at later epochs; dynamic config may add/remove wards/beds')])
doc.add_paragraph('Historical epoch-synchronous mode remains available and starts a fresh ns-3 Wi-Fi network each epoch; that mode resets MAC queues, backoff timers and associations and is retained for reproduction. Persistent mode (Section 11) keeps one process and network state alive within each channel-group run. Websites can read persistent runs from the atomically updated live JSON file. Website controls still operate the shared Python service and do not directly mutate the running ns-3 topology.')
doc.add_paragraph('In persistent mode, MonitorSnifferRx samples include only data frames from a known patient sensor received at its associated AP, producing patient-specific SINR; ACKs and beacons are excluded. MAC failure counters remain aggregate per channel group. Queue depth and exact retry energy per patient are not exported, so that part of the energy ledger remains approximate.')

doc.add_heading('3. Mathematical models and parameters',0)
doc.add_heading('3.1 Effective channel and passive RIS',1)
doc.add_paragraph('The complex baseband effective channel is h_eff = h_direct + h_rx,RISᴴ Θ h_tx,RIS. h_direct is the sensor-to-AP direct channel; h_tx,RIS and h_rx,RIS are channel vectors from sensor to surface and surface to receiver; superscript H means conjugate transpose; Θ is a diagonal matrix containing each RIS element’s reflection coefficient and phase. Reflected-only propagation sets h_direct = 0. The passive constraint is |Θ_nn| ≤ 1: the surface cannot create RF power. The implemented receive-power expression is P_rx = P_tx |h_eff|² under the radio model’s channel normalization.')
doc.add_heading('3.2 SINR, capacity, PDR and goodput',1)
doc.add_paragraph('Signal-to-interference-plus-noise ratio (SINR) for link i is γᵢ = P_signal,i / (Σⱼ P_interference,j + P_noise), dimensionless. In decibels, γᵢ,dB = 10 log₁₀(γᵢ). Ideal Shannon capacity is C = B log₂(1+γ) bit/s, where B is bandwidth in hertz. Capacity is a theoretical upper bound, not measured Wi-Fi throughput.')
doc.add_paragraph('Packet delivery ratio (PDR) = N_valid_received / N_generated. Goodput = successfully received application payload bits divided by elapsed measurement seconds. MAC retry attempts are not unique lost packets; retries can fail and later succeed. Delay is server receive timestamp minus generation timestamp for a valid packet.')
doc.add_heading('3.3 Age of Information',1)
doc.add_paragraph('At server time t, AoIᵢ(t) = t − gᵢ(t), where gᵢ(t) is the generation timestamp of the newest valid packet for patient i that has arrived by time t. A duplicate or out-of-order older generation must not reset age. Time-average AoI is (1/T)∫₀ᵀ AoIᵢ(t)dt. Weighted AoI is formed with configured priority weights; the replay priority labels come from the matching synthetic Python cohort because they are not encoded in the packet trace.')
doc.add_heading('3.4 RF conversion and battery conservation',1)
doc.add_paragraph('Rectenna DC output is P_DC = η_rect(P_RF) P_RF, where efficiency η_rect depends on input RF power and is taken from an ngspice-calibrated lookup curve. It is not a constant peak efficiency. Energy stored over interval Δt is bounded by P_DC Δt η_PMU η_charge. Battery update is E_next = clip(E_current + E_stored − E_sensor − E_loss, 0, E_capacity), in joules. Negative net battery energy means battery discharge; a surviving battery during a short run does not demonstrate energy neutrality or six-hour backup.')
doc.add_paragraph('All calculations use watts, joules, seconds, hertz, metres and bit/s internally. Received power, channel, rectenna and sensor values are configuration/model outputs unless explicitly identified as measured; this package contains no physical measurements.')
doc.add_heading('3.5 Packet-driven epoch energy ledger',1)
doc.add_paragraph('For a closed-loop epoch, sensor spending is E_spent = P_sleep Δt + N_gen(E_sample + E_process + E_TX + E_active,sample + E_active,TX) + N_rx E_RX + N_retry-share E_retry + P_leak Δt. N_gen and N_rx come from actual ns-3 events; retry counts are aggregate across the epoch and are allocated proportionally, so that component is approximate. Harvested stored energy is E_store = η_PMU η_charge duty × P_rect(P_charger G_RIS) Δt, where P_rect comes from the configured ngspice-calibrated lookup. Each packet is counted once by event type. The energy conservation residual is checked after capacity clipping and unserved-energy accounting.')

doc.add_heading('4. Installation by operating system',0)
doc.add_heading('4.1 Requirements and tested matrix',1)
table(['Platform','Status in this delivery','Notes'],[
('Omarchy / Arch Linux','Executed here','Python 3.11 project environment; compiled and ran ns-3.44 C++ target; tests and websites exercised'),
('Ubuntu / Debian','Instructions only','Installer provided; package names vary by release'),('Windows 10/11','Instructions only via WSL2','Run Linux commands inside Ubuntu WSL2; native Windows wheel/linker not supported'),('macOS Intel / Apple Silicon','Instructions only; integrated ns-3 untested','Current build script assumes Linux wheel/lib64 and GNU linker; build ns-3 from source or adapt')])
doc.add_heading('4.2 Arch / Omarchy',1)
code('cd "$HOME/Documents/CNNP/PROJECT"\n"NS-3 Simulation/scripts/install_arch.sh"\n"NS-3 Simulation/scripts/build_ns3.sh"\n"NS-3 Simulation/scripts/test.sh"')
doc.add_paragraph('The installer uses pacman for C++ build prerequisites. It does not replace the project Python environment. The run scripts default to the project .venv Python 3.11; override with HOSPITAL_PYTHON when necessary. If creating a fresh environment:')
code('python3.11 -m venv .venv\n. .venv/bin/activate\npython -m pip install -r "NS-3 Simulation/requirements-pinned.txt"')
doc.add_heading('4.3 Ubuntu / Debian',1)
code('sudo apt update\nsudo apt install -y build-essential g++ python3.11 python3.11-venv python3-pip pkg-config\ncd "$HOME/Documents/CNNP/PROJECT"\n"NS-3 Simulation/scripts/install_ubuntu_debian.sh"\n"NS-3 Simulation/scripts/build_ns3.sh"')
doc.add_paragraph('If the OS release does not package Python 3.11, install a compatible Python 3.11 environment through an approved distribution source or use an existing environment. Ubuntu/Debian instructions were not executed during this integration.')
doc.add_heading('4.4 Windows 10/11 using WSL2',1)
doc.add_paragraph('Install WSL2 and Ubuntu from an elevated PowerShell terminal, then follow Ubuntu prerequisites from a WSL shell. Keep the repository in the Linux filesystem for build performance. Native Windows execution of the bundled Linux ns-3 wheel is unsupported. A PowerShell wrapper is included for invoking supported commands, but this path remains untested.')
code('wsl --install -d Ubuntu\n# Restart if requested; then open Ubuntu from Start menu\nsudo apt update && sudo apt install -y build-essential g++ python3.11 python3.11-venv python3-pip pkg-config\ncd "$HOME/Documents/CNNP/PROJECT"\n.venv/bin/python -m pip install -r "NS-3 Simulation/requirements-pinned.txt"\n"NS-3 Simulation/scripts/build_ns3.sh"')
doc.add_heading('4.5 macOS',1)
doc.add_paragraph('On Intel or Apple Silicon, install Xcode Command Line Tools and Homebrew, then Python 3.11, CMake, Ninja and a C++ toolchain. Create the project environment and install the pinned packages. The bundled ns-3 pip wheel/build script expects Linux lib64 and GNU linker flags; native ns-3 mode therefore requires an ns-3 source build and adapting the local linker script for macOS. Python/replay use and native ns-3 are not tested on either Mac architecture.')
code('xcode-select --install\n# Install Homebrew using its official installer, then:\nbrew install python@3.11 cmake ninja\ncd "$HOME/Documents/CNNP/PROJECT"\npython3.11 -m venv .venv\n. .venv/bin/activate\npython -m pip install -r "NS-3 Simulation/requirements-portable.txt"\npip install torch==2.7.1')

doc.add_heading('5. Build, run, stop and test',0)
doc.add_heading('5.1 Build and validate',1)
code('cd "$HOME/Documents/CNNP/PROJECT"\n"NS-3 Simulation/scripts/build_ns3.sh"\n"NS-3 Simulation/scripts/test.sh"')
doc.add_paragraph('The binary is generated at `NS-3 Simulation/build/hospital-ns3`. Build is local and does not alter the existing project ns-3 validator source.')
doc.add_heading('5.2 Python mathematical simulation',1)
code('"NS-3 Simulation/scripts/run.sh" --mode python --controller fair --seed 1603 --duration 8 --output "NS-3 Simulation/results/python.json"')
doc.add_paragraph('Supported controller arguments include fair, aoi, equal, edf, geometry, mahdrl and mahdrl_geometry. MAHDRL requires --checkpoint. Results include a JSON summary and a JSONL event trace. For a matched fixed-cadence test, set --interval .25; the runner then applies its defined matched 1024-bit / 3-channel settings.')
doc.add_heading('5.3 Packet-level ns-3',1)
code('"NS-3 Simulation/scripts/run.sh" --mode ns3 --seed 1603 --duration 8 --interval .25 --channels 3 --propagation reflected --output "NS-3 Simulation/results/ns3.json"')
doc.add_paragraph('Options include propagation direct, blocked, reflected or combined; channel group count; RIS code/objective; ns-3 device profile; and binary path. Run `--help` to see supported flags. ns-3 writes per-channel CSV event logs under results/packet-events. Energy is paired separately in Python.')
doc.add_heading('5.4 Replay and AoI',1)
code('"NS-3 Simulation/scripts/run.sh" --mode replay --seed 1603 --duration 8 --drain-s .25 --event-time-offset-s 1 --events "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel0.csv" "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel1.csv" "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel2.csv" --output "NS-3 Simulation/results/replay.json"')
doc.add_paragraph('Replay duration is traffic duration plus drain. The one-second event-time offset aligns the C++ simulation startup clock with the traffic event clock in this recorded run. Use offsets and duration matching the source experiment; do not apply these values blindly to arbitrary traces.')
doc.add_heading('5.5 Graphs and run artifacts',1)
code('"NS-3 Simulation/scripts/plot_results.py" "NS-3 Simulation/results/python-matched-seed1603.json" "NS-3 Simulation/results/ns3-reflected-seed1603.json" "NS-3 Simulation/results/ns3-event-replay-summary.json"')
doc.add_paragraph('The plotting script emits PNG only at 300 dots per inch (DPI), plus a machine-readable plot manifest. It reads existing JSON; it does not synthesize missing histories. JSON and CSV are the raw evidence.')

doc.add_heading('6. Websites and telemetry',0)
doc.add_paragraph('The repository serves both sites from one shared backend: simulation/animation at http://localhost:8501 and hospital command centre at http://localhost:8502. Starting scripts from this folder manages the existing shared Python service. The simulation website is not a separate ns-3 engine.')
code('"NS-3 Simulation/scripts/start_websites.sh"\n# optional packet event overlay\nexport NS3_EVENT_DIR="$PWD/NS-3 Simulation/results/packet-events"\n"NS-3 Simulation/scripts/start_websites.sh"\n"NS-3 Simulation/scripts/website_smoke.sh"\n"NS-3 Simulation/scripts/stop_websites.sh"')
doc.add_paragraph('When NS3_EVENT_DIR is set before launch, recorded ns-3 receive events and replay-derived PDR/AoI/delay/goodput are overlaid and labeled. RF received power, battery and SINR remain Python model telemetry. Website controls continue to alter the live Python simulator; they cannot rewrite or control the recorded ns-3 trace. Do not interpret the overlay as a live feedback loop.')

doc.add_heading('7. Experimental results and graph interpretation',0)
doc.add_paragraph('The included short run is a matched integration demonstration, not a long-duration performance campaign. Seed 1603; 110 stations; 23 APs; reflected-only path; three ward-channel groups; 1024-bit packet; 0.25 s cadence; 8 s generated traffic and 0.25 s drain for replay.')
table(['Metric','Python model','ns-3 / replay','Target context'],[
('Generated packets','3,520','3,520','Matched workload'),('Received packets','3,513','3,518','Counts are packet events'),('PDR','99.8011%','99.9432%','Short run; not a stable confidence claim'),('AoI','251.031 ms priority-weighted','128.486 ms replay mean','Metrics differ: Python weighted interval value vs unweighted replay integral'),('Worst patient mean AoI','211.227 ms','Per-station values in replay JSON','Synthetic cohort; not a clinical threshold'),('Goodput','4,087.9 bit/s mean per patient','436,658 bit/s aggregate','Different aggregation; do not compare directly'),('Mean packet delay','Python event approximation','0.686 ms ns-3','Packet timestamps'),('Failed MAC attempts','Not simulated as Wi-Fi retries','519 failed attempts','Failed attempts may later be retried successfully'),('Final MAC losses','Not packet MAC metric','24 final failures','Distinct from failed retry count'),('Net battery change','−0.51352 J across 110 over 8 s','Not simulated in ns-3','Paired Python ledger; negative indicates depletion')])
doc.add_paragraph('PDR formula gives 3518/3520 = 99.94318%. A simple 95% Wilson interval is about 99.76–99.99%, treating packet outcomes as independent; Wi-Fi errors can be correlated, so this interval is only an approximate uncertainty guide. Longer runs and independent seeds are required before claiming robust reliability.')
figure(ROOT/'graphs/pdr.png','Figure 1. Packet delivery ratio from the included JSON runs. Horizontal categories identify run files; bar height is received/generated percentage. This is one seed and short duration.')
figure(ROOT/'graphs/goodput.png','Figure 2. Goodput per source JSON. The Python value is a mean per-patient rate while ns-3 is aggregate payload rate, so bars are not an apples-to-apples comparison.')
figure(ROOT/'graphs/net-energy.png','Figure 3. Net battery energy from Python model outputs. A negative bar means modeled battery energy is being spent. ns-3 does not simulate battery charging in this integration.')
doc.add_heading('7.1 Replay verification',1)
doc.add_paragraph(f"Corrected replay covers {rp['stations']} stations and {rp['generated']} generated / {rp['received']} received packets. The event-derived mean AoI is {rp['mean_server_aoi_s']*1000:.3f} ms over {rp['duration_s']:.2f} s, with {rp['pdr']*100:.4f}% PDR. This reproduces the ns-3 JSON's overall AoI value to displayed precision. The replay code groups global patient IDs across channel CSVs and only accepts a newer valid generation time when resetting age.")
doc.add_heading('7.2 Energy limitation',1)
doc.add_paragraph(f"Python estimates mean incident RF power {py['mean_rf_received_w']:.4g} W and mean rectenna DC power {py['mean_dc_harvested_w']:.4g} W for this run. Aggregate battery change is {py['net_battery_energy_j']:.6f} J in 8 s. This is not energy neutral. The short run reports {py['battery_survivors']} batteries above startup threshold, which does not establish six-hour backup.")
if cl_runs:
 doc.add_heading('7.3 Epoch-synchronous closed-loop multi-seed run',1)
 rows=[]
 for name,d in cl_runs:
  last=d['epochs'][-1]
  rows.append((name.replace('heuristic-',''),f"{100*last['aoi']['pdr']:.4f}%",f"{1000*last['aoi']['priority_weighted_mean_aoi_s']:.2f} ms",f"{last['energy']['net_energy_j']:.4f} J",f"{last['ns3'].get('mean_rx_sinr_linear',float('nan')):.3g} ({last['ns3'].get('rx_sinr_samples',0)} samples)"))
 table(['Seed','Cumulative PDR','Weighted AoI','Final-epoch net battery energy','Mean aggregate PHY Rx SINR (linear)'],rows)
 doc.add_paragraph('These are three short independent seeds, each three 2-second epochs (6 seconds total offered traffic). The controller uses actual ns-3 event metrics to select actions for the following epoch. Epoch network state resets. PDR varies by seed; the table does not demonstrate reliable >99% operation or battery neutrality. SINR is the aggregate AP monitor-reception average, including management/control frames, not a per-patient measurement.')
 for nm,cap in [('closed-loop-pdr.png','Figure 4. Actual cumulative PDR by controller epoch for each independent seed.'),('closed-loop-aoi.png','Figure 5. Actual replay-integrated priority-weighted AoI by epoch for each seed.'),('closed-loop-battery.png','Figure 6. Net RF-harvested versus sensor-consumed energy ledger per epoch; negative means battery energy is depleted.')]: figure(ROOT/'graphs'/nm,cap)
 dyn=ROOT/'results/dynamic-topology-smoke.json'
 if dyn.exists():
  dd=json.loads(dyn.read_text());table(['Dynamic topology epoch','Beds','Preserved / initialized patient batteries'],[(x['epoch']+1,x['topology_beds'],str(len(x['battery_after_j']))) for x in dd['epochs']])
  doc.add_paragraph('The small dynamic test moved from 2 beds in one ward to 4 beds in two wards at an epoch barrier. Existing IDs retained their battery state; new IDs were initialized. It is a topology lifecycle smoke, not full-hospital dynamic validation.')


doc.add_heading('8. Testing and reproducibility',0)
doc.add_paragraph('The folder test script runs 15 focused integration tests and regenerates PNG figures from measured JSON records. The tests cover selected topology counts, replay PDR/AoI and stale/out-of-order packet handling, energy causality, persistent socket control, per-patient data-frame SINR, transmit-power accounting, shared RIS action influence, streaming energy counters and short Python integration. The persistent website smoke also tests both sites and controls against an isolated backend.')
code('"NS-3 Simulation/scripts/test.sh"\n"NS-3 Simulation/scripts/website_smoke.sh"\n# Set NS3_EVENT_DIR to the packet-events folder before website start for replay check')
doc.add_paragraph('For full project regression testing, run the repository-level `scripts/run-tests.sh`. That broader suite is independent of the focused tests in this folder. Record test logs and software versions with each new experiment. Seeds, selected configuration, arguments, source copy hashes and results are preserved in this folder.')
doc.add_heading('9. Troubleshooting',0)
table(['Symptom','Likely cause / action'],[
('Missing ns-3 executable','Run scripts/build_ns3.sh; ensure ns3==3.44.post0 is in the selected Python environment and a C++20 compiler is installed.'),
('Python environment not found','Set HOSPITAL_PYTHON to the repository Python 3.11 interpreter. Do not assume system Python has dependencies.'),
('Import error for wardrl','Scripts add project and local source roots; execute through scripts/run.sh and verify repository layout.'),
('Replay file not found','Use exact per-channel CSV names from results/packet-events; quote paths containing spaces.'),
('Replay AoI does not match summary','Use the corresponding seed, channel files, traffic duration, startup time offset, drain period, and global station IDs.'),
('Website port busy','Check existing service before stopping anything. The stop script only manages its recorded process; do not terminate unrelated services.'),
('No plot rows','Pass JSON results containing PDR; plotting does not infer or fabricate data.'),
('Unexpected macOS linker failure','Current build script is Linux-specific; build ns-3 from source and adapt library paths/flags.'),
('Python/ns-3 metrics differ','Models include different channel, contention, timing and retry assumptions; matched config alone does not imply identical internal semantics.')])
doc.add_heading('10. Known limitations and future work',0)
bullets([
'Persistent feedback is synchronized at control barriers. MAC queues, backoff state and associations persist within one channel-group process, but each independently executed channel group starts a separate process. Cross-channel-group interference is not modeled.',
'The persistent controller comparison uses three seeds and eight seconds per seed; this is a useful integration experiment, but too short for robust long-horizon reliability claims.',
'The previous curriculum checkpoint was trained for 100 beds and a 64-element RIS; 110-bed/512-element inference is a domain-shift smoke, not superiority evidence.',
'Persistent PHY SINR is patient-specific for sensor data frames captured at the associated AP; queue depth and patient-specific MAC retry attribution remain unavailable.',
'AP association and RF charger power are not dynamically changed inside persistent ns-3. The website failover controls act on the Python service, not the active ns-3 topology.',
'RF/DC harvesting remains a separate calibrated Python model driven by geometry, RIS action and packet-derived sensor load; retry energy is apportioned because ns-3 retry trace IDs are aggregate.',
'Per-ward sampling adapts at epoch boundaries; priority-specific packet QoS/admission and per-patient sampling schedules are not implemented in ns-3.',
'Configured 512-element 1.20 m aperture, 5.8 GHz charging, rectenna lookup, passive efficiency, exposure and indoor propagation require hardware/standards validation before deployment.',
'Six-hour backup is a stationary-rate mathematical roll-forward from short packet runs, not a continuous six-hour ns-3 or hardware execution. RF energy neutrality remains unmet.',
'No physical hardware measurements, clinical evaluation or certification are included.',
'Windows WSL2, Ubuntu/Debian and macOS setup is documented but untested for this delivery.'
])
doc.add_heading('Appendix A. Abbreviation glossary',0)
table(['Abbreviation','Full form / meaning'],[
('AP','Access point; patient-data wireless station'),('AoI','Age of Information; time since generation of newest valid server-received update'),('CPU','Central processing unit'),('CSV','Comma-separated values'),('DPI','Dots per inch'),('ICU','Intensive care unit'),('JSON','JavaScript Object Notation'),('MAHDRL','Multi-Agent Hierarchical Deep Reinforcement Learning'),('MAC','Medium access control sublayer of Wi-Fi'),('PHY','Physical layer of the radio'),('PMU','Power management unit'),('ns-3','Discrete-event network simulator, major version 3'),('PDR','Packet delivery ratio'),('PMU','Power management unit'),('RF','Radio frequency'),('RIS','Reconfigurable intelligent surface'),('SINR','Signal-to-interference-plus-noise ratio'),('Wi-Fi','IEEE 802.11 wireless local area networking family')])
doc.add_heading('Appendix B. Artifact layout',0)
table(['Path relative to this folder','Contents'],[
('config/hospital_v2_selected.json','Selected 110-bed hospital configuration copy'),('src/cpp/hospital-ns3.cc','Local ns-3.44 validator copy'),('src/hospital_ns3/','Python runner, event replay, website replay adapter'),('results/','JSON summaries, CSV packet events, logs and smoke evidence'),('graphs/','PNG-only measured plots at 300 DPI and plot manifest'),('scripts/','Build, run, install, website and test commands'),('tests/','Focused integration tests'),('web/','Local site frontend copies with telemetry-source labels'),('docs/','Architecture, equations, install and result boundaries')])

doc.add_heading('11. Persistent ns-3 controller-in-the-loop validation',0)
doc.add_paragraph('This section records a new continuous packet-simulation path. One ns-3 process serves an entire traffic run in each channel group. At a controller tick, the Python side receives actual packet counters, current per-patient age, data-frame SINR samples and a bounded packet-event batch, computes a control action, and replies over a local full-duplex socket. Simulated time waits during this exchange, but Wi-Fi MAC queues, backoff timers and associations remain allocated. The old epoch mode is retained for historical reproducibility.')
table(['Control/action','Applied in persistent mode','Boundary'],[
('Patient sampling interval','Yes; per ward','Rescheduling preserves the ns-3 process; cadence changes can alter workload and are reported separately.'),
('Sensor transmit power','Yes; global PHY TxPowerStart/End','Packet event traces contain the actual applied dBm; sensor energy scales per packet using that value.'),
('RIS phase code','Yes; one common code per ward','The same phase is applied to all sensor/AP reflected links in that ward. It is not an independent per-patient beam.'),
('Patient-to-AP association / live handover','No','Static association is held through a continuous run; no roaming result is claimed.'),
('RF charger power / ngspice rectifier','Energy ledger only','The rectenna LUT is a calibrated circuit-simulation model, not an RF circuit inside ns-3 or physical hardware.'),
('Channel groups','Sequentially executed','Three independent groups are not concurrent and cross-channel interference is not represented.')])

data_dir=ROOT/'results/continuous-improvements/validated-v2'
comparison=data_dir/'persistent-controller-comparison.json'
if comparison.exists():
    report=json.loads(comparison.read_text())
    selected=[x for x in report['summary'] if x['controller_or_config'] in {
        'Fixed 17 dBm, 250 ms','Fixed 17 dBm, 310 ms','Adaptive heuristic',
        'Fixed 16 dBm, 250 ms'}]
    table(['Configuration','Independent seeds','Generated / received','Pooled PDR (Wilson 95% interval)','Weighted AoI mean (ms)','Worst-patient mean AoI (ms)','ICU mean AoI / PDR','Net sensor energy (J/run)'],[
        (x['controller_or_config'],str(x['independent_seeds']),
         f"{x['generated_packets']} / {x['received_packets']}",
         f"{100*x['pooled_pdr']:.4f}% [{100*x['pdr_wilson_95_low']:.4f}, {100*x['pdr_wilson_95_high']:.4f}]",
         f"{x['weighted_aoi_ms_mean']:.2f}",f"{x['worst_patient_average_aoi_ms_mean']:.2f}",
         f"{x['icu_mean_aoi_ms_mean']:.2f} ms / {100*x['icu_pdr_min']:.3f}%",
         f"{x['net_energy_j_mean']:.3f}") for x in selected])
    doc.add_paragraph('The 250 ms configuration is the fixed-cadence reference. The 310 ms run is a separate fixed-cadence energy-sizing scenario, not a learned adaptive workload. Across three held-out seeds it kept pooled PDR above 99.8% and weighted AoI near 157 ms. The 16 dBm power sensitivity reduced energy but dropped overall PDR below 99% on the low seed; it is a failed candidate, retained as evidence. Pooled Wilson intervals treat packet outcomes as Bernoulli trials and may be optimistic because packets within a seed are correlated; the seed minimum/maximum is therefore reported separately.')
    figure(ROOT/'graphs/continuous-improvements/persistent-controller-comparison.png',
           'Figure 12. Per-seed priority-weighted AoI for fixed and heuristic persistent runs. Bar labels show measured PDR.')
    figure(ROOT/'graphs/continuous-improvements/icu-general-cohort-comparison.png',
           'Figure 13. ICU AoI and PDR by held-out seed for the 250 ms reference and 310 ms alternative cadence.')
    figure(ROOT/'graphs/continuous-improvements/patient-sinr-distribution.png',
           'Figure 14. Per-patient ns-3 uplink SINR samples, filtered to data frames decoded by each sensor’s associated AP.')
    pdr_code=ROOT/'results/continuous-improvements/ris-action-diagnostic.json'
    if pdr_code.exists():
        dd=json.loads(pdr_code.read_text()); a,b=dd['runs']
        doc.add_paragraph(f"A short shared-RIS action diagnostic used one ward, two beds and one AP. For the same seed and reflected-only path, a forced code 0 measured mean associated-AP data-frame SINR {a['mean_associated_ap_data_sinr_linear']:.1f} (linear) and PDR {100*a['pdr']:.1f}%; code 7 measured {b['mean_associated_ap_data_sinr_linear']:.1f} and {100*b['pdr']:.1f}%. The small packet count makes PDR descriptive only, but it verifies that the live shared RIS action changes the configured reflected channel.")
    energy_path=data_dir/'six-hour-battery-validation.json'
    if energy_path.exists():
        energy=json.loads(energy_path.read_text())
        table(['Six-hour battery quantity','Measured-model result','Interpretation'],[
            ('Battery capacity','32 J per sensor','Existing configuration; no battery size increase was assumed.'),
            ('Minimum projected backup',f"{energy['global_minimum_backup_h']:.3f} h across 110 patients and seeds",'Exceeds the 6 h nominal target under this workload roll-forward.'),
            ('Remaining energy after 6 h',f"min {energy['global_remaining_energy_j_min']:.3f} J; mean {energy['global_remaining_energy_j_mean']:.3f} J; max {energy['global_remaining_energy_j_max']:.3f} J",'Calculated from measured 8.25 s per-patient packet/energy records extrapolated at constant rates.'),
            ('RF energy neutrality','Not achieved','Net battery balance remains negative; stored energy is supplied by the 32 J starting battery.'),
            ('Evidence type','Model roll-forward','Not a 6 h ns-3 packet execution or a physical battery test.')])
        figure(ROOT/'graphs/continuous-improvements/six-hour-battery-rollforward.png',
               'Figure 15. Projected 32 J battery energy for every patient over a 6-hour outage, using the 310 ms measured workload rate.')
    doc.add_paragraph('The 310 ms battery result assumes the 8.25 s measured sensor energy rate continues for 21,600 seconds. The projected minimum remaining nominal energy is read from the measured-rate roll-forward table; cell-to-cell variation, battery aging, temperature, voltage cutoff, PMU quiescent loss and model uncertainty are not included. Treat this as a nominal design check, not a guaranteed six-hour service life.')
    doc.add_heading('11.1 Memory, 50 ms cadence and performance',1)
    doc.add_paragraph('The persistent runner reduces raw packet CSVs in bounded chunks of 256 records. A streaming server-side AoI accumulator keeps state per patient and a bounded 4,096-sequence duplicate window. The ns-3 callback event batch is capped at 10,000 records and cleared at each tick; duplicate suppression retains at most 2,048 sequence IDs per sensor. Full patient snapshots are consumed synchronously and not retained in RAM; a compact JSON-lines controller trace is streamed to disk and final patient metrics are kept once. The same-seed check matched PDR, AoI and energy to precision while reducing aggregate JSON from 6,830,255 bytes to 117,848 bytes (98.3%). The 50 ms performance measurement is in `results/continuous-improvements/validated-v2/`; that overload run was slower than real time and had 96.45% PDR, so throughput was not improved by hiding radio or packet work.')
    doc.add_heading('11.2 Reproduction commands',1)
    code('"NS-3 Simulation/scripts/build_ns3.sh"\nPYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m hospital_ns3.continuous_runner --controller fixed --tx-power-dbm 17 --seed 8811 --duration 8 --interval .25 --control-interval 1 --channels 3 --output "NS-3 Simulation/results/continuous-improvements/reproduction.json"\n.venv/bin/python "NS-3 Simulation/scripts/analyze_continuous_results.py"\n"NS-3 Simulation/scripts/test.sh"\nscripts/run-tests.sh')
    doc.add_paragraph('The persistent socket uses POSIX file-descriptor passing and is tested on Omarchy/Arch Linux. Windows uses WSL2; native Windows is unsupported. macOS is documented but untested. No browser engine was installed during this validation, so website checks use isolated HTTP/API/control tests and do not claim browser-rendering coverage.')

out=ROOT/'NS3_Simulation_Complete_User_Guide.docx';doc.save(out);print(out)
