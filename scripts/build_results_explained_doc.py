#!/usr/bin/env python3
"""Build the editable student-oriented Hospital RIS–MAHDRL results guide."""
from pathlib import Path
import json, shutil, re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[1]
DOCS=ROOT/'docs'; FIG=ROOT/'outputs/final-research/figures'
OUTS=[DOCS/'Hospital_RIS_MAHDRL_Results_Explained.docx',Path.home()/'Documents/Hospital_RIS_MAHDRL_Results_Explained.docx']
REPORT=DOCS/'FINAL_RESEARCH_REPORT.md'
CONFIG=ROOT/'configs/hospital_v2_selected.json'

def set_cell_shading(cell, fill):
    pr=cell._tc.get_or_add_tcPr(); shd=OxmlElement('w:shd'); shd.set(qn('w:fill'),fill); pr.append(shd)
def set_repeat_table_header(row):
    trPr=row._tr.get_or_add_trPr(); el=OxmlElement('w:tblHeader'); el.set(qn('w:val'),'true'); trPr.append(el)
def add_page_field(p):
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=p.add_run('Page '); fld=OxmlElement('w:fldSimple'); fld.set(qn('w:instr'),'PAGE'); r._r.addnext(fld)
def add_toc(p):
    r=p.add_run(); b=OxmlElement('w:fldChar'); b.set(qn('w:fldCharType'),'begin'); it=OxmlElement('w:instrText'); it.set(qn('xml:space'),'preserve'); it.text=' TOC \\o "1-3" \\h \\z \\u '; s=OxmlElement('w:fldChar'); s.set(qn('w:fldCharType'),'separate'); t=OxmlElement('w:t'); t.text='In Word, select this table and choose Update Field to populate page numbers.'; e=OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'),'end'); r._r.extend([b,it,s,t,e])
def table(doc,headers,rows,widths=None,fontsize=8):
    t=doc.add_table(rows=1, cols=len(headers)); t.style='Light Shading Accent 1'; t.alignment=WD_TABLE_ALIGNMENT.CENTER
    set_repeat_table_header(t.rows[0])
    for i,h in enumerate(headers):
        c=t.rows[0].cells[i]; c.text=str(h); set_cell_shading(c,'17365D')
        for rr in c.paragraphs[0].runs: rr.bold=True; rr.font.color.rgb=RGBColor(255,255,255); rr.font.size=Pt(fontsize)
    for row in rows:
        cells=t.add_row().cells
        for i,x in enumerate(row):
            cells[i].text=str(x)
            cells[i].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cells[i].paragraphs:
                p.paragraph_format.space_after=Pt(2)
                for rr in p.runs: rr.font.size=Pt(fontsize)
    if widths:
        for row in t.rows:
            for i,w in enumerate(widths): row.cells[i].width=Inches(w)
    doc.add_paragraph().paragraph_format.space_after=Pt(1)
    return t
def p(doc,text='',style=None,boldlead=None):
    para=doc.add_paragraph(style=style)
    if boldlead and text.startswith(boldlead):
        para.add_run(boldlead).bold=True; para.add_run(text[len(boldlead):])
    else: para.add_run(text)
    return para
def bullet(doc,text): return p(doc,text,'List Bullet')
def heading(doc,text,level=1): return doc.add_heading(text,level=level)
def result_card(doc,name,abbr,definition,formula,units,previous,latest,target,status,direction,importance,method,factors,graph,path,interpretation):
    heading(doc,name,2)
    table(doc,['Item','Explanation'],[
        ('Full name / abbreviation',f'{name} ({abbr})'),('Meaning',definition),('Formula',formula),('Variables and units',units),
        ('Previous result',previous),('Latest verified result',latest),('Target / status',f'{target} — {status}'),
        ('Preferred direction',direction),('Why it matters',importance),('How obtained',method),('What affects it',factors),
        ('Evidence file',path)
    ],[1.55,5.75],8)
    p(doc,'Figure interpretation: '+interpretation)
    add_figure(doc,graph,interpretation)
def add_figure(doc,filename,caption,width=6.35):
    f=FIG/filename
    if not f.exists(): f=ROOT/'outputs/guided-experiments-500/graphs'/filename
    if not f.exists():
        p(doc,f'[Figure unavailable in the retained figure folder: {filename}]'); return
    para=doc.add_paragraph(); para.alignment=WD_ALIGN_PARAGRAPH.CENTER
    para.add_run().add_picture(str(f),width=Inches(width))
    cap=doc.add_paragraph(); cap.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=cap.add_run(f'Figure — {caption} (source: outputs/final-research/figures/{filename})'); r.italic=True; r.font.size=Pt(8)
def add_metric_section(doc,title,items):
    heading(doc,title,1)
    for item in items: result_card(doc,**item)

def flatten(d,prefix=''):
    out=[]
    if isinstance(d,dict):
        for k,v in d.items(): out += flatten(v,f'{prefix}.{k}' if prefix else k)
    elif isinstance(d,list): out.append((prefix,json.dumps(d,ensure_ascii=False)))
    else: out.append((prefix,str(d)))
    return out

cfg=json.loads(CONFIG.read_text()); report=REPORT.read_text()
doc=Document(); sec=doc.sections[0]
sec.top_margin=Inches(.65); sec.bottom_margin=Inches(.65); sec.left_margin=Inches(.7); sec.right_margin=Inches(.7)
styles=doc.styles
styles['Normal'].font.name='Aptos'; styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'),'Aptos'); styles['Normal'].font.size=Pt(9.5)
for nm,size,color in [('Title',27,'17365D'),('Heading 1',18,'17365D'),('Heading 2',13,'1F4E79'),('Heading 3',11,'2F5597')]:
    s=styles[nm]; s.font.name='Aptos Display'; s._element.rPr.rFonts.set(qn('w:eastAsia'),'Aptos Display'); s.font.size=Pt(size); s.font.color.rgb=RGBColor.from_string(color)
header=sec.header.paragraphs[0]; header.text='Hospital communication research  |  Results explained'; header.alignment=WD_ALIGN_PARAGRAPH.RIGHT
for r in header.runs: r.font.size=Pt(8); r.font.color.rgb=RGBColor(100,100,100)
add_page_field(sec.footer.paragraphs[0])
# cover
para=doc.add_paragraph(); para.paragraph_format.space_before=Pt(70); para.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=para.add_run('HOSPITAL COMMUNICATIONS'); r.bold=True; r.font.size=Pt(26); r.font.color.rgb=RGBColor(23,54,93)
para=doc.add_paragraph(); para.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=para.add_run('Experimental Results Explained'); r.bold=True; r.font.size=Pt(24); r.font.color.rgb=RGBColor(31,78,121)
para=doc.add_paragraph(); para.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=para.add_run('A student-friendly guide to the verified simulation and circuit evidence'); r.italic=True; r.font.size=Pt(13)
doc.add_paragraph('\n')
table(doc,['Study information','Value'],[
('Project','Scalable hospital communication using multi-agent hierarchical deep reinforcement learning and a passive reconfigurable intelligent surface'),
('Selected configuration','configs/hospital_v2_selected.json'),('Study revision','11 December 2026 selected-configuration results'),
('Topology','11 wards: 10 general wards + 1 Intensive Care Unit; 110 beds; 23 access points; one shared passive Reconfigurable Intelligent Surface and one dedicated radio-frequency charger per ward'),
('Evidence boundary','Mathematical simulation, packet-level network simulation and circuit simulation; no physical hardware or clinical validation')],[2,5.4],9)
p(doc,'Prepared from FILE_INDEX.md, docs/FINAL_RESEARCH_REPORT.md, the selected configuration, retained experimental records and 300-DPI PNG figures. Historical and latest results are shown separately where workloads differ. No new training or evidence generation was performed for this document.')
doc.add_page_break()
heading(doc,'How to use this document',1)
p(doc,'Each result card gives the full metric name, abbreviation, plain-English meaning, equation, units, earlier and latest evidence, target status, preferred direction, importance, measurement method, factors that change the result, and the supporting file. When a test workload differs, the result is labeled rather than merged with another workload.')
p(doc,'Abbreviations used in this report: reconfigurable intelligent surface (RIS); multi-agent hierarchical deep reinforcement learning (MAHDRL); intensive care unit (ICU); access point (AP); radio frequency (RF); age of information (AoI); packet delivery ratio (PDR); signal-to-interference-plus-noise ratio (SINR); Network Simulator 3 (ns-3); Proximal Policy Optimization (PPO); direct current (DC); equivalent isotropically radiated power (EIRP); power-management unit (PMU); medium access control (MAC); uninterruptible power supply (UPS); physical layer (PHY); Simulation Program with Integrated Circuit Emphasis (SPICE); ngspice, an open-source SPICE circuit simulator; reinforcement learning (RL); decibels relative to one milliwatt (dBm); and Wireless Fidelity (Wi-Fi), based on IEEE 802.11.')
heading(doc,'Contents',1)
contents=[('1. Study scope and evidence rules','3'),('2. Selected system parameters','3'),('3. Core formulas and symbols','5'),('4. Information freshness and patient service results','6'),('5. Reliability, radio quality and application throughput','10'),('6. Access point association, handovers and shared RIS','15'),('7. Energy harvesting, rectenna, battery and feasibility','17'),('8. MAHDRL training and controller comparison','23'),('9. Infrastructure, outage and lifecycle results','26'),('10. Packet-level ns-3 and circuit-level ngspice validation','28'),('11. Statistical interpretation and limitations','31'),('12. Abbreviation glossary','31'),('13. Reproduction and evidence paths','32')]
table(doc,['Section','Page'],contents,[6.0,.8],8)
doc.add_page_break()
heading(doc,'1. Study scope and evidence rules',1)
p(doc,'The network is a research simulator for synthetic patients. A patient sensor sends data through one shared passive RIS to an access point (AP) and central server. A separate dedicated radio-frequency (RF) charger sends energy through the same RIS to a rectenna and battery. The RIS reflects waves; it does not route packets, amplify signals or generate energy. Every bed has exactly one sensor, rectenna and battery; every ward has one RIS and one RF charger.')
p(doc,'Four kinds of evidence are kept distinct: (1) mathematical/model simulation from the Python simulator; (2) packet-level network simulation using ns-3, including Wi-Fi contention and retries; (3) circuit simulation using ngspice; and (4) physical hardware measurement. This study contains the first three, but no physical hardware measurements.')
heading(doc,'2. Selected system parameters',1)
p(doc,'The table below is read from the selected JSON configuration. Network values are internal simulation settings, not hospital standards. Power values are watts, energy is joules, time is seconds, bandwidth is hertz, and frequency is hertz.')
keymeaning={
'network.interval_s':'Simulator control interval; event-driven packet generation can occur between control updates.',
'network.ward_rate_bps':'Ward-level application rate budget.', 'network.ap_rate_bps':'Per-AP application service budget.',
'network.max_patient_rate_bps':'Upper patient application rate cap.', 'network.min_patient_rate_bps':'Minimum configured patient service floor.',
'network.packet_bits':'Packet payload length used by the selected Python configuration.', 'network.queue_limit':'Maximum queued packets per sensor.',
'network.weights':'Priority weights, ordered by normal/moderate/critical class.', 'network.deadlines_s':'Class-specific delivery deadlines.',
'network.sampling_intervals_s':'Nominal sampling periods by class.', 'network.battery_capacity_j':'Stored energy capacity per modeled sensor battery.',
'network.initial_battery_j':'Initial battery energy.', 'network.cold_start_j':'Minimum energy threshold for sensor operation.',
'network.idle_w':'Always-on idle draw term.', 'network.leakage_w':'Battery leakage power.', 'network.sample_j':'Energy for one sensing event.',
'network.processing_j':'Energy for local processing per sample.', 'network.transmit_j':'Energy per transmission attempt.',
'network.reception_j':'Energy per reception event.', 'network.retransmission_j':'Additional retry energy.',
'network.pmu_efficiency':'Power-management conversion factor.', 'network.charge_efficiency':'Battery charging conversion factor.',
'network.reuse_channels':'Number of channel groups used for inter-ward reuse.', 'network.max_attempts_per_interval':'Cap on packet attempts per control interval.',
'network.adaptive_sampling':'Enables queue/AoI-aware sampling logic.', 'network.adaptive_backpressure':'Prevents redundant samples while earlier data waits.',
'network.patient_aoi_target_s':'Individual stream AoI target used by fairness-aware scheduling.',
'network.association_mode':'AP association rule.', 'network.sleep_w':'Low-power sleep state draw.', 'network.active_w':'Active sensor state draw.',
'network.duty_cycling':'Enables sleep/active state energy accounting.', 'network.tx_power_control':'Allows transmission power changes that also affect SINR.',
'network.tx_target_sinr':'Target signal-to-interference-plus-noise ratio for power control.',
'network.handover_hysteresis_db':'Required signal advantage before changing AP.', 'network.min_residence_s':'Minimum time before the next AP change.',
'network.handover_penalty':'Cost applied to switching AP association.', 'network.event_driven_packets':'Uses actual packet events within intervals.',
'radio.communication_hz':'Data link carrier frequency.', 'radio.charging_hz':'Energy transfer carrier frequency.',
'radio.bandwidth_hz':'Modeled communication channel bandwidth.', 'radio.elements':'Number of passive phase-control elements in the modeled shared RIS.',
'radio.phase_bits':'Discrete phase-control resolution.', 'radio.spacing_m':'Modeled spacing between RIS elements.',
'radio.aperture_m':'Modeled RIS side/aperture dimension.', 'radio.reflection':'Amplitude/reflection coefficient in the model; must remain passive.',
'radio.max_charging_w':'Configured charging power cap, subject to the scenario model and exposure assumptions.',
'radio.adjacent_isolation_db':'Modeled adjacent-channel isolation.', 'radio.interward_wall_db':'Modeled wall attenuation between wards.',
'radio.direct':'Whether the direct propagation component is included in this configuration.',
'radio.code_objective':'Optimization objective used to choose a phase code.', 'radio.codebook_mode':'Codebook construction method.'}
rows=[]
for k,v in flatten(cfg):
    if k=='wards':
        rows.append((k,f'{len(cfg["wards"])} entries (10 general + 1 ICU); each ward entry defines bed count, AP count and geometry.'))
    else: rows.append((k,v,keymeaning.get(k,'Configuration value; see exact JSON for the full experiment setting.')))
table(doc,['Parameter (full key)','Selected value','Meaning'],rows,[2.0,1.5,3.9],7.5)
heading(doc,'3. Core formulas and symbols',1)
for title,formula,explain in [
('Age of Information (AoI)','AoI_i(t) = t − u_i(t)','t is current server time in seconds; u_i(t) is the generation time of the latest valid, successfully delivered packet for patient i. A dropped or delayed packet does not make the current server copy fresh.'),
('Priority-weighted AoI','AoI_w(t) = Σ_i w_i AoI_i(t) / Σ_i w_i','w_i is the fixed/exogenous class weight: Normal=1, Moderate=5, Critical=10. The time-average of this quantity is the main freshness score; lower is better.'),
('Packet delivery ratio (PDR)','PDR = N_rx / N_gen × 100%','N_rx is the count of valid packets received at the server; N_gen is generated packets in that same measurement cohort. Packet denominator and horizon must match.'),
('Signal-to-interference-plus-noise ratio (SINR)','SINR_i = P_rx,i / (Σ_j P_int,j + N)','All powers use watts. Convert to dB with 10 log10(SINR). Higher SINR usually improves packet success but is not itself application throughput.'),
('RIS effective channel','h_eff = h_direct + h_RIS→rxᴴ Θ h_tx→RIS','h terms are complex channel coefficients; Θ is the shared diagonal phase/reflection matrix. A passive RIS cannot create power; the reflected path is limited by incident power, aperture, losses and geometry.'),
('Received power','P_rx = P_tx |h_eff|²','P_tx and P_rx are in watts when the channel coefficient is normalized consistently. The simulator’s path-loss convention must be applied consistently.'),
('Shannon capacity bound','C = B log₂(1 + SINR)','B is bandwidth in hertz; C is bits/s. This is an idealized theoretical upper bound, not measured Wi-Fi goodput.'),
('Application goodput','Goodput = successfully delivered payload bits / elapsed time','Unit bits/s. It excludes failed packets and protocol overhead; it is distinct from the configured rate allocation and Shannon capacity.'),
('Battery state update','E_next = clip(E_now + E_harvest − E_use − E_loss, 0, E_capacity)','Energy quantities are joules. E_harvest is rectified/usable charging energy, E_use includes sensing, processing, radio and sleep/idle power; E_loss includes conversion and internal losses.'),
('Rectenna efficiency','η = P_DC,out / P_RF,in × 100%','Input RF and output DC power must refer to the same circuit operating point and use watts. This circuit efficiency does not equal end-to-end charger-to-battery efficiency.'),
('Jain fairness index','J = (Σ_i x_i)² / (n Σ_i x_i²)','x_i is a patient service measure such as delivery ratio; n is number of patients. J ranges from 1/n to 1; closer to 1 is more equal, but equal service is not always clinically appropriate.')]:
    heading(doc,title,2); p(doc,'Equation: '+formula); p(doc,explain)

# results, each card has all required result interpretation fields
base='outputs/final-research/'
def card(*args):
 if len(args)==15:
  args=args[:10]+('This metric matters because it describes a distinct aspect of system performance.',)+args[10:]
 elif len(args)==14:
  args=args[:10]+('This metric matters because it describes a distinct aspect of system performance.',args[10],args[11],args[12],'outputs/final-research/training-stabilized/summary.json',args[13])
 if len(args)!=16: raise ValueError(f'expected 16 result-card fields, got {len(args)}')
 keys=('name','abbr','definition','formula','units','previous','latest','target','status','direction','importance','method','factors','graph','path','interpretation')
 return dict(zip(keys,args))
heading(doc,'4. Information freshness and patient service results',1)
items=[
card('Mean priority-weighted time-average Age of Information','AoI / weighted AoI','Average staleness of server-held patient information, giving higher influence to Critical patients.','AoI_w = (1/T) ∫₀ᵀ [Σ_i w_i AoI_i(t)/Σ_i w_i] dt','seconds (s), often shown in milliseconds (ms); 1 s = 1000 ms','Historical fair 100-bed benchmark: 381 ms. Earlier closed-loop adaptive sampling: about 390 ms (different workload).','Selected 110-bed held-out: 109.1 ms across seeds 2303–2305, 600 s each.','<400 ms','Achieved for selected held-out workload','Lower is better.','Fresh records support faster awareness of changes; priority weighting emphasizes Critical patients.','Server AoI trace and per-seed metrics from the Python event simulator.','Sampling intervals, delays, packet loss, scheduling, AP congestion and seeds. Different workload results must not be treated as a direct controller comparison.','fig-aoi-traces.png','outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json','X-axis is simulated time/episode; Y-axis is AoI in seconds. The trace shows how quickly delivered updates reset age and how gaps allow age to rise.'),
card('ICU mean AoI','ICU AoI','Time-average information age for the ten intensive-care-unit patients only.','AoI_ICU = (1/N_ICU) Σ_i (1/T)∫₀ᵀ AoI_i(t)dt','s or ms','Prior fast-control experiment: 128.5 ms, but its ICU PDR was 99.973% and peak 1.283 s.','Selected held-out: 134.6 ms.','<200 ms research target','Achieved for mean AoI; this says nothing about every instant.','Lower is better.','Shows whether ICU telemetry is fresher than general cohort telemetry.','Per-patient ICU event records, grouped over 3 held-out seeds.','Packet generation cadence, AP service, retries, blockage, selected patient mix.','icu-controller-aoi.png','outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json','Curves/bars compare controller choices; lower ICU AoI means the server receives newer ICU measurements on average.'),
card('Worst-patient average AoI','Worst-patient AoI','Largest time-average AoI among individual patients; exposes a patient hidden by a good hospital average.','AoI_worst = max_i [(1/T)∫₀ᵀ AoI_i(t)dt]','s or ms','Historical fair 100-bed held-out: 463 ms.','Selected 110-bed held-out: 143.7 ms.','<450 ms','Achieved in selected three-seed set','Lower is better.','Checks that service is not concentrated on only easy-to-reach patients.','Compute a time average per patient, then take maximum.','Patient-to-AP link quality, fairness weight, sampling, workload and horizon.','tail-and-energy.png','outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json','Patient distribution/curve shows tail performance. The maximum statistic is more sensitive to weak links than the cohort average.'),
card('Instantaneous maximum ICU AoI peak','Peak AoI','Largest instantaneous age observed for any ICU stream during an evaluation.','AoI_peak,ICU = max_{i∈ICU,t∈[0,T]} [t − u_i(t)]','s or ms','Historical periodic benchmark peaks were approximately 1.25 s; fast-control run peaked at 1.283 s.','Selected held-out peak 850.1 ms; ICU-specific candidate 500.074 ms, not selected.','Toward 500 ms; strict <500 ms desired','Unmet by selected and candidate','Lower is better; a single long delivery gap creates a high peak even when average is low.','Captures the longest stale-information episode that an average can hide.','Maximum over all ICU patient timestamps in each run.','Packet gaps, retries, outage, interval timing, queue waiting and sample interval.','icu-handover-tail-heldout.png','outputs/final-research/optimization-20261211/icu-handover-tail-heldout/comparison.json','X-axis compares policies; Y-axis is maximum ICU AoI. Candidate approaches but remains 0.074 ms above the strict limit and costs more handovers.'),
card('Deadline violation fraction','Deadline violations','Fraction of generated valid updates that did not reach the server before their class deadline.','V = N_late / N_generated × 100%','percent (%)','Selected historical selected-config evaluation: 0% in held-out matched run.','0% in selected 600 s held-out policy summary.','<1%','Achieved in reported selected evaluation','Lower is better.','Late clinical telemetry can be less useful even if eventually delivered.','Compare server receive timestamp minus generation timestamp with configured class deadline.','Deadline configuration, queueing, MAC retry, packet loss and timestamp correctness.','eval_deadline_violation_fraction.png','outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json','Y-axis is late-packet fraction; bars at zero indicate no violations in this finite modeled sample, not a guarantee.'),
]
for x in items: result_card(doc,**x)
heading(doc,'5. Reliability, radio quality and application throughput',1)
items=[
card('Hospital packet delivery ratio','PDR','Share of generated packets that arrive validly at the central server.','PDR = N_received / N_generated × 100%','%','Earlier benchmark report: 100% in a short fair-scheduler run; closed-loop benchmark 99.98%.','950,075 / 950,082 = 99.99926% in selected three-seed held-out batch.','>99%','Achieved in tested Python configuration','Higher is better.','Confirms reliability but does not describe delay, freshness or RF energy.','Count generated and server-received packets across matched 600 s runs.','Packet count, duration, traffic, queue, interference and seed count.','icu-long-reliability-512.png','outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json','X-axis is configuration/seed group; Y-axis is PDR. Near-100% values need exact denominators and confidence limits.'),
card('ICU packet delivery ratio','ICU PDR','PDR restricted to ICU patient traffic.','PDR_ICU = N_received,ICU / N_generated,ICU × 100%','%','Earlier fast-control experiment: 99.973%, below the 99.99% target.','89,966/89,966 delivered (100% observed); pooled packet Wilson lower bound 99.9957%.','≥99.99%','Observed target met; three independent seeds only','Higher is better.','Separates high-priority service from hospital-wide average.','Count ICU generated/received packets; Wilson interval pools packets, but packets may be correlated.','Independent seed count, event burst, AP failures, MAC collisions, workload.','icu-reliability-handover3-512.png','outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json','The plot compares ICU delivery under AP policies; all packets were received in these runs. Three seed clusters limit generalization.'),
card('Signal-to-interference-plus-noise ratio','SINR','Ratio of wanted received signal power to other transmitters plus receiver noise.','SINR = P_signal /(ΣP_interference + P_noise); SINR_dB=10log₁₀(SINR)','dimensionless ratio or dB','Reuse-1 scenario C: fifth percentile −4.5 dB; reuse-3: 7.5 dB.','Selected config has three channel groups and modeled fading/blockage; exact summary SINR is available per scenario, not one universal number.','No single project-wide target; sufficient link margin is scenario-specific','Partially summarized; avoid claiming one universal SINR','Higher is generally better.','Explains packet success and why channel reuse can improve freshness.','Per-link channel/interference calculation in simulator; not a spectrum analyzer measurement.','Channel reuse, AP scheduling, RIS phase, distance, obstruction, transmit power and noise.','fig-reuse-factor.png','outputs/final-research/channel/channel-evidence.json','X-axis is reuse factor; Y-axis reports AoI/PDR or link quality. Reduced co-channel interference raises SINR and improves delivery.'),
card('Theoretical Shannon capacity','Capacity','Ideal information-rate upper bound for a bandwidth and SINR.','C = B log₂(1+SINR)','bit/s; B in Hz','No directly comparable measured Wi-Fi capacity value is established as one headline result.','Selected channel bandwidth is 20 MHz; capacity varies by instantaneous SINR.','Upper bound only; not a measured target','Not directly reported as application performance','Higher is better subject to channel and interference.','Prevents confusing physical-layer theoretical capacity with user data delivered.','Formula applied to modeled bandwidth and SINR.','SINR, bandwidth, fading and interference.','fig-min-rate.png','outputs/final-research/channel/channel-evidence.json','Rates represent modeled bounds or budgets. A capacity curve is not proof that the application delivers that rate.'),
card('Application goodput','Goodput','Useful patient payload bits delivered per second; excludes failed packets and protocol overhead.','Goodput = delivered payload bits / elapsed time','bit/s','Historical outputs contain per-patient goodput traces; no single old headline was directly paired to the 600 s run.','Selected config reports rate budgets (ward 96 kb/s, AP 64 kb/s, patient max 32 kb/s, floor 4.2 kb/s); final selected held-out headline is PDR/AoI, not measured Wi-Fi goodput.','Respect configured capacity and keep workloads matched','Rate allocations are not packet-level goodput measurements','Higher is useful until queueing/interference harms freshness or fairness.','Shows delivered application service, distinct from PDR and Shannon capacity.','Delivered application payload divided by run duration in simulator.','Payload size, retries, channel allocation, active APs, schedules.','fig-controller-comparison-reuse3.png','outputs/guided-experiments-500/graphs/eval_mean_per_patient_goodput_bps.csv','Bars compare useful delivered rates. Higher bars are favorable only if AoI, fairness and energy do not worsen.')]
for x in items: result_card(doc,**x)
heading(doc,'6. Access point association, handovers and shared RIS',1)
items=[
card('Access point handover count','AP handovers','Number of times a patient changes its serving data access point.','H = Σ_i Σ_t 1[AP_i(t) ≠ AP_i(t−1)]','count per run; report duration and patient count','Legacy SINR association: 11,223 mean handovers per 600 s held-out run.','Selected balanced: 4,564; 59.3% fewer than legacy. Exact selected-settings SINR control: 5,280, so selected is 13.57% fewer.','At least 50% fewer than matched baseline','Baseline-sensitive; 59.3% only versus legacy bundle, not exact-settings control','Lower is generally desirable, provided link quality and freshness remain good.','Compare same seeds, duration and 110-bed topology; baseline hysteresis differs in legacy comparison.','Hysteresis, minimum residence, switching cost, SINR, AP load and mobility/blockage.','icu-handover-tail-heldout.png','outputs/final-research/optimization-20261211/icu-handover-tail-heldout/comparison.json','X-axis is policy; bars show handovers and AoI. Reduced switching may stabilize links, but over-sticky association can increase age.'),
card('RIS-assisted versus direct/reflected communication','RIS performance','Effect of one shared passive phase configuration per ward on radio paths.','h_eff = h_direct + h_rx,RISᴴ Θ h_tx,RIS; P_rx=P_tx|h_eff|²','complex channel coefficient; power in W','Earlier small-panel reflected-only packet delivery was below target; 64-element outputs vary by objective and geometry.','512-element 1.20 m modeled aperture, 2-bit phase, minimax code objective: reflected-only ns-3 held-out PDR 99.636% (seeds 1603–1605); legacy phase code 41.705%.','Maintain passive constraint; improve packet delivery without claiming hardware validation','Modeled improvement; physical surface unmeasured','Higher delivery and link margin are desirable, but reflected power cannot exceed incident power.','ns-3 with RIS-derived path gains, three channel groups, 20 Hz, 1024-bit packets, 8 s, shared ward phase vector.','Aperture, element spacing/phase errors, geometry, orientation, blockage, channel estimation and code objective.','ns3-reflected-vs-direct-20hz.png','outputs/final-research/optimization-20261211/ns3-reflected-codebook-512heldout/codebook-study.json','Bars compare direct-only, reflected-only or phase objectives. Large modeled aperture improves packet delivery, but the plot is not a measurement of an installed panel.')]
for x in items: result_card(doc,**x)
heading(doc,'7. Energy harvesting, rectenna, battery and feasibility',1)
items=[
card('RF power received at rectenna','P_RF,rect','Radio-frequency power arriving at the rectenna after propagation and RIS reflection.','P_RF,rect = P_charger × G_path × L_misc','W; often nW','Best prior modeled harvesting point approximately 2.53 nW RF (not DC).','A fresh repeat using the energy module’s default 64-element geometry estimated 5.2315 nW RF; selected-configuration outage uses different settings.','Must be measured/modelled; no energy-neutral claim from RF power alone','Far below sensor consumption after rectification','Higher is favorable if within legal exposure and passive-power limits.','This is the input to the rectifier, not useful battery energy.','Analytical propagation model and existing ngspice calibration lookup; not RF hardware measurement.','Distance, frequency, EIRP, antenna gain, RIS aperture/efficiency, polarization, blockage.','fig-energy-sensitivity.png','outputs/final-research/optimization-20261211/energy-analysis-repeat/link-budget.json','X-axis varies geometry or distance; Y-axis is received/harvested power. Rapid propagation loss explains why small distances matter.'),
card('Rectenna RF-to-DC conversion efficiency','η_rect','Fraction of RF input power converted to DC at a specified circuit operating point.','η_rect = P_DC,out / P_RF,in × 100%','%','ngspice calibration: 14.74% peak at +10 dBm; fitted sensitivity 0.5783 mW.','Fresh ngspice validation retained the 22-point calibration and same 14.74% peak at +10 dBm; sensitivity remains circuit-model derived.','Improve sensitivity/efficiency at actual low received power','Circuit points passed; power levels are not the nW hospital receive point','Higher is better, but efficiency is nonlinear and depends on input level and matching.','ngspice transient sweep through matching, diode and output circuit.','Diode model, load, impedance matching, input power, frequency and waveform.','icu-rectenna.png','outputs/final-research/rectenna/rectenna-validation.json','X-axis is input RF power; Y-axis is DC power/efficiency. Peak at +10 dBm must not be applied to nW input; efficiency changes with operating point.'),
card('Harvested DC power at sensor','P_DC','Useful direct-current power available after rectification/power management.','P_DC = η_rect(P_RF) P_RF; P_battery ≤ η_PMU η_charge P_DC','W','Earlier best modeled DC was sub-nW and far below load; project report’s placement study gives nW-to-fW ranges depending on operating point.','Fresh repeated model: 4.9377 fW DC average at modeled operating point vs 0.34467 mW consumption; it uses default 64-element geometry, not selected 512-element setup.','Enough to cover average load for energy neutrality','Unmet by many orders of magnitude','Higher is favorable but cannot be inflated beyond incident RF and conversion losses.','Lookup-table interpolation from ngspice data within propagation model.','Rectenna sensitivity, real antenna match, link loss, power management and frequency response.','fig-energy-feasibility.png','outputs/final-research/optimization-20261211/energy-analysis-repeat/link-budget.json','Bars/curves compare harvested power with demand. Log-scaled gap demonstrates that the current link cannot sustain the sensor.'),
card('Sensor energy consumption and net battery balance','E_consumed / ΔE','Energy spent by sensing, processing, radio, idle/sleep, retransmission and losses; net change includes harvested energy.','ΔE = E_harvested − (E_sense+E_process+E_tx+E_rx+E_idle+E_leak+E_losses)','J per interval or W average','Earlier six-hour runs had aggregate balances around −1.8 to −2.0 kJ.','Selected RIS512 six-hour seed 705: −1,379.372 J aggregate net balance; fresh separate 64-element repeat: −0.34467 mJ/interval.','ΔE ≥ 0 for neutrality','Unmet; batteries supply the deficit','Lower consumption and nonnegative ΔE are desirable.','Energy ledger integrates modeled energy events; 32 J battery tests are separate outage runs.','Sampling rate, active/sleep draw, packet retries, transmit power, PMU efficiency, RF harvest.','icu-energy-gap.png','outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/six-hour-outage.json','X-axis is time or operating case; Y-axis compares harvested and consumed energy/net state. Negative net means battery is discharging.'),
card('Six-hour battery backup','Backup duration','How long the sensor remains above its modeled cold-start threshold without mains-dependent charging.','t_backup = first t such that E_battery(t) < E_cold-start','s or hours (h)','16.67 J initial sizing estimate failed in earlier test; optimized 32 J battery was used for later tests.','Selected RIS512 seed 705: all 110 sensors lasted the 21,600 s horizon; minimum remaining 19.317 J, mean 19.460 J; right-censored at 6 h. Earlier seeds 701–704 also survived but had different energy balances/settings.','All sensors operate for 21,600 s','Achieved in modeled generator-backed scenario, not a real battery guarantee','Longer is desirable within safety, size and workload constraints.','Simulated time-to-cold-start with 32 J capacity and stated workload; horizon ended at six hours.','Battery capacity/voltage model, sample and packet rates, power state, infrastructure support, temperature/aging not modeled.','battery-six-hour-ris512-seed705.png','outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/six-hour-outage.json','X-axis is outage time; Y-axis is stored battery energy or state of charge. All traces remain above threshold at the end, so the duration is right-censored, not exact battery life.'),
card('Energy neutrality','Energy neutrality','Condition that harvested usable energy balances or exceeds consumption over the long term.','liminf_{T→∞} (1/T)∫₀ᵀ [P_harvest(t)−P_load(t)]dt ≥ 0','W average or J over stated horizon','Not achieved in historical sensor/charger model.','Fresh six-hour seed 705 is −1,379.372 J; RF repeat estimate 4.94 fW DC vs 0.345 mW load.','Net energy balance ≥0','Unmet; do not confuse battery-backed run completion with neutrality','Nonnegative balance is required for indefinite RF-powered operation.','Compare time-integrated harvest and use with conversion losses; model only.','Propagation geometry, rectenna low-power sensitivity, charger EIRP limits, duty cycle and sensor architecture.','fig-energy-feasibility.png','outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/six-hour-outage.json','The demand/harvest gap is many orders of magnitude; increasing a plot scale does not change the physical energy deficit.')]
for x in items: result_card(doc,**x)
heading(doc,'8. MAHDRL training and controller comparison',1)
items=[
card('Multi-agent hierarchical deep reinforcement learning (MAHDRL) performance','MAHDRL','A learned hierarchy: hospital-level coordination with ward-level actions for resources and RIS control.','R_t = −λ_A AoI_w − λ_D V − λ_E E_deficit − λ_F unfairness + …','Reward is dimensionless after normalization; training updates are count','Historical geometry-guided curriculum controller around 391.5 ms; fair heuristic around 381 ms in its matched benchmark. Joint v4 obtained 407 ms vs v3 control 567 ms, but did not beat the preserved curriculum reference.','Latest selected 110-bed evidence favors fair heuristic; no new candidate was trained because diagnostic data gave no credible hypothesis for outperforming it.','Beat strong matched heuristics on held-out seeds without target manipulation','Superiority not established; best historic checkpoint preserved','Higher training reward is not enough; lower real AoI and reliable PDR are desired.','PPO campaigns with checkpoint validation, then held-out simulator evaluation; no new training for this document.','Reward scale, observation/action size, PPO stability, action masking, nonstationarity and seed variance.','icu-mahdrl-training.png','outputs/final-research/training-stabilized/summary.json; outputs/final-research/training-joint/summary.json','X-axis is update/episode; Y-axis is training/validation metric or loss. A noisy or collapsing curve signals unstable optimization; compare held-out network metrics, not reward alone.'),
card('Training stability and checkpoint selection','PPO stability','Whether the policy learns consistently and retains performance rather than collapsing late in training.','Advantage A_t = Σ_{k≥0}(γλ)^k δ_{t+k}; PPO clip objective limits policy-ratio updates','updates; loss/reward units depend on normalization','Earlier update-500 collapse was observed in a campaign. Stabilization retained learning rate 1e−4, entropy coefficient 0.01, target normalization and gradient clip 0.5.','Historical stable checkpoints remain; newest handover diagnostic did not justify retraining. Candidate is selected by validation evidence, not latest timestamp.','Stable validation trend and independent held-out gain','New superiority training not attempted this refresh','Lower instability; stable validation is preferred.','Examine training log, validation curve and best/latest checkpoint performance.','Learning rate, entropy, advantage normalization, reward scale, clip, gradients, random seed.','fig-training-curves.png','X-axis training steps; Y-axis reward/AoI and loss. Divergence between train and validation indicates overfit or policy instability.')]
for x in items: result_card(doc,**x)
heading(doc,'Historical four-model training comparison',2)
p(doc,'This preserved 500-update comparison is a separate historical experiment, not the selected 110-bed/512-element held-out evaluation. Its values are read from outputs/guided-experiments-500/summary.json. AoI, PDR, deadline violation and net battery energy are reported together so a freshness improvement is not mistaken for an energy-neutral result.')
table(doc,['Model / arm','Weighted AoI (s) ↓','PDR (%) ↑','Deadline violations (%) ↓','Net battery energy (J/interval)'],[
('Original PPO','2.0650','70.89','11.00','−5.6906×10⁻⁴'),
('Geometry-guided MAHDRL','0.6898','88.743','0.4896','−3.2522×10⁻⁴'),
('Geometry + freshness reward','0.7016','89.098','0.5347','−3.2570×10⁻⁴'),
('Geometry + curriculum learning','0.6799','89.317','0.4132','−3.2208×10⁻⁴')],[2.0,1.2,1.0,1.45,1.65],8)
p(doc,'Interpretation: the curriculum arm has the best mean among these four rows, but the difference is small and this summary alone does not establish statistical superiority. Every arm still has negative net battery energy. The historical four-arm run must not be numerically merged with the later 110-bed, 600-second results because topology, workload, run horizon and evaluation protocol differ.')
add_figure(doc,'fig-controller-comparison-reuse3.png','Historical and current controller comparison; bars/curves show the reported metric for each named policy under the graph’s stated scenario. Lower AoI and higher PDR are favorable; use the raw table above for the exact four-arm values.')
heading(doc,'9. Infrastructure, outage and lifecycle results',1)
p(doc,'Static infrastructure uses a commissioned topology and rejects unsupported add/remove operations. Dynamic infrastructure allows ward and bed changes, recalculates AP allocation, and preserves unaffected patient state by stable identifiers. The selected hospital contains 10 general wards plus Ward 11 ICU, 110 beds, 23 APs, 11 shared passive RIS panels and 11 dedicated RF chargers. ICU patients remain Critical by system constraint; general-ward priority may change dynamically.')
table(doc,['Infrastructure result','Latest evidence','Meaning/status','Supporting file'],[
('Topology counts','11 wards, 110 beds, 23 APs, 11 RIS, 11 chargers','Mandatory one RIS/charger per ward and one sensor/rectenna/battery per bed','configs/hospital_v2_selected.json; outputs/final-research/icu-research/full-topology-lifecycle/lifecycle-110-bed.json'),
('Dynamic lifecycle','Ward/bed additions and removals tested; AP count recalculated when bed threshold crossed; existing state retained','Passed modeled lifecycle checks','outputs/final-research/icu-research/full-topology-lifecycle/lifecycle-110-bed.json'),
('Static lifecycle','Topology mutation rejected in static mode','Expected constraint enforced','same lifecycle JSON'),
('ICU AP failure','Two active APs + one redundant AP; failover tested in website and simulator','Functional test passed; performance depends on available AP capacity and server power','outputs/final-research/figures/icu-ap-failover.png'),
('Emergency infrastructure','Assumed 974 W load; modeled UPS + 5 kW generator sustained 6 h; UPS-only about 27.75 min','Engineering assumption, not measured hospital UPS data','outputs/final-research/icu-research/infrastructure-power/summary.csv'),
('Website integration','Both apps share simulator backend; live controls and telemetry tested in isolation','15/15 controls passed; does not imply a service is currently running','outputs/final-research/smoke-final-refresh-20261211/website-functional-check.json')],[1.6,2.3,1.7,2.1],7.5)
add_figure(doc,'icu-ap-failover.png','ICU access-point failure and recovery; X-axis is failure/recovery scenario or time, Y-axis shows modeled availability/telemetry response.')
add_figure(doc,'icu-infrastructure-backup.png','Modeled infrastructure emergency-power demand; values depend on assumed component power and backup design.')
heading(doc,'10. Packet-level ns-3 and circuit-level ngspice validation',1)
result_card(doc,**card('ns-3 packet delivery and Python/ns-3 consistency','ns-3','A discrete-event packet simulator with Wi-Fi MAC contention, retries, queues and reception events.','PDR_ns3 = received application packets / generated application packets ×100%','%','Historical single-channel 100-station, 20 Hz reflected-only packet delivery was about 30%; Python’s simpler model could report near 99%.','Matched 110-bed, three-channel, 1024-bit, 0.25 s generation, 8 s, seeds1501–1503: Python reflected-only 96.477%; ns-3 reflected-only 86.562%; combined path reached 100% in both. A separate RIS512 minimax ns-3 held-out result was 99.636%, under a different phase/aperture experiment.','Explain discrepancy and improve matched realism; optimized modeled RIS config >99% in its own scenario','Discrepancy reduced to identified protocol-model differences; results not interchangeable','Higher PDR is desired, but identical PDR requires identical MAC/channel/propagation assumptions.','Matched packet-generation timing; Python uses effective-goodput abstraction, ns-3 models Wi-Fi contention/retries.','PHY propagation, retries, offered load, channel allocation, topology, payload and run length.','matched-python-ns3-pdr.png','outputs/final-research/ns3/ns3-matched-summary.json; outputs/final-research/optimization-20261211/ns3-reflected-codebook-512heldout/codebook-study.json','Bars show model PDR for the explicitly matched case. The separate 99.636% RIS512 result is a different controlled phase-code experiment, not a replacement for the mismatch result.'))
heading(doc,'ns-3 result',2); result_card(doc,**card('Packet-level network validation','ns-3','A packet-level discrete-event network simulation that includes Wi-Fi MAC behavior.','PDR=N_rx/N_gen ×100%; delay=t_rx−t_gen','% and seconds','Earlier reflected-only 20 Hz single-channel run approximately 30%.','Matched case reflected-only 86.562%; separate 512-element minimax held-out case 99.636%.','>99% in selected modeled setup','Met only in the stated 512-element three-channel codebook setup','Higher PDR and lower delay are favorable.','Simulated packet generation/reception with MAC attempts and retries.','See matched parameters; cases differ in phase code and run setup.','ns3-reflected-vs-direct-20hz.png','outputs/final-research/ns3/ns3-matched-summary.json','Bar groups identify direct/reflected/combined propagation scenarios; compare only runs with matching traffic and topology.'))
heading(doc,'ngspice result',2); result_card(doc,**card('Rectenna circuit validation','η_rect','Circuit-level conversion study for RF-to-DC circuit behavior.','η=P_DC/P_RF,in ×100%; P_DC=V_DC²/R_load','%, W, V, Ω','14.74% peak at +10 dBm.','Fresh 22-point run reproduced 14.74%; fitted sensitivity 0.5783 mW.','Calibration supports model; real hardware still required','Circuit result reproducible; hardware unverified','Higher is beneficial at the actual weak input level.','Circuit transient sweep; data feeds simulator lookup.','Nonlinear diode and match dominate low-input sensitivity.','icu-rectenna.png','outputs/final-research/rectenna/rectenna-validation.json','The curve is nonlinear: the peak point must not be applied outside its input power range.'))
heading(doc,'11. Statistical interpretation and limitations',1)
bullet(doc,'The final selected comparison uses three independent held-out seeds. The large packet counts do not replace independent scenario seeds; packet errors may be temporally correlated.')
bullet(doc,'A 100% observed PDR means every packet in that finite sample arrived. It does not establish a zero true loss probability.')
bullet(doc,'Mean AoI and instantaneous maximum AoI answer different questions. A low average cannot guarantee a small worst-case delay gap.')
bullet(doc,'The 512-element, 1.20 m RIS is a modeled aperture. At 2.4 GHz the 0.05 m pitch is approximately 0.40 wavelengths; a simple far-field screening distance is about 23 m. Near-field coupling, mutual coupling, element response and phase error are not physically measured.')
bullet(doc,'The six-hour battery result is battery-supported operation in a modeled infrastructure scenario. Negative net battery energy means the battery is being depleted; it is not RF energy-neutral operation.')
bullet(doc,'The 14 test warnings are upstream Matplotlib/PyParsing deprecations, not failed assertions. The full test suite passed 209 tests; warning details are in docs/TEST_WARNING_REPORT.md.')
bullet(doc,'No clinical validation is claimed. Patient data are synthetic. No physical RF or rectenna hardware measurements were made.')
heading(doc,'12. Abbreviation glossary',1)
gloss=[('AoI','Age of Information'),('AP','Access Point'),('CSV','Comma-Separated Values'),('DC','Direct Current'),('EIRP','Equivalent Isotropically Radiated Power'),('ICU','Intensive Care Unit'),('JSON','JavaScript Object Notation'),('MAHDRL','Multi-Agent Hierarchical Deep Reinforcement Learning'),('MAC','Medium Access Control'),('ns-3','Network Simulator 3'),('PDR','Packet Delivery Ratio'),('PHY','Physical layer'),('PPO','Proximal Policy Optimization'),('RF','Radio Frequency'),('RIS','Reconfigurable Intelligent Surface'),('SINR','Signal-to-Interference-plus-Noise Ratio'),('SPICE','Simulation Program with Integrated Circuit Emphasis'),('TOC','Table of Contents'),('UPS','Uninterruptible Power Supply'),('Wi-Fi','Wireless networking technology based on IEEE 802.11'),('ngspice','Open-source SPICE circuit simulator')]
table(doc,['Abbreviation','Full form'],gloss,[1.5,5.8],9)
heading(doc,'13. Reproduction and evidence paths',1)
p(doc,'The authoritative absolute paths and commands are maintained in the project index. These files support the main results explained above:')
for path in [
'FILE_INDEX.md','docs/FINAL_RESEARCH_REPORT.md','configs/hospital_v2_selected.json',
'outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json',
'outputs/final-research/optimization-20261211/icu-handover-tail-heldout/comparison.json',
'outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/six-hour-outage.json',
'outputs/final-research/optimization-20261211/energy-analysis-repeat/link-budget.json',
'outputs/final-research/rectenna/rectenna-validation.json','outputs/final-research/ns3/ns3-matched-summary.json',
'outputs/final-research/optimization-20261211/ns3-reflected-codebook-512heldout/codebook-study.json',
'outputs/final-research/training-stabilized/summary.json','outputs/final-research/training-joint/summary.json',
'docs/SMOKE_TEST_REPORT.md','outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip']:
    bullet(doc,str((ROOT/path).resolve()))
p(doc,'Open this editable report with: xdg-open ~/Documents/Hospital_RIS_MAHDRL_Results_Explained.docx')
p(doc,'Main project reproduction commands are listed in FILE_INDEX.md. Reproduction consumes compute and writes outputs; preserve the existing evidence directory or choose a new output directory before rerunning a study.')
# metadata, update fields on open
props=doc.core_properties; props.title='Hospital RIS–MAHDRL Experimental Results Explained'; props.subject='Student-friendly technical explanation of verified simulation and circuit results'; props.author='Hospital RIS–MAHDRL research project'; props.keywords='RIS, MAHDRL, AoI, PDR, RF energy harvesting, ns-3, ngspice'
settings=doc.settings.element; upd=OxmlElement('w:updateFields'); upd.set(qn('w:val'),'true'); settings.append(upd)
for out in OUTS: out.parent.mkdir(parents=True,exist_ok=True)
doc.save(OUTS[0])
shutil.copyfile(OUTS[0],OUTS[1])
print(json.dumps({'outputs':[str(x) for x in OUTS],'bytes':[x.stat().st_size for x in OUTS],'figures_inserted':sum(1 for p0 in doc.paragraphs for r in p0.runs if r._r.xpath('.//a:blip'))},indent=2))
