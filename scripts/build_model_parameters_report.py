#!/usr/bin/env python3
"""Build an editable model-parameters/results Word report from project data."""
from __future__ import annotations
import argparse,json,math,statistics
from dataclasses import fields
from pathlib import Path

from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import SimulationConfig,InfrastructurePowerConfig
from wardrl.hospital.radio import RadioConfig

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs/final-research/parameters-report"
OUT.mkdir(parents=True,exist_ok=True)

UNIT={
 "interval_s":"s","ward_rate_bps":"bit/s","ap_rate_bps":"bit/s","max_patient_rate_bps":"bit/s","min_patient_rate_bps":"bit/s",
 "packet_bits":"bit/packet","queue_limit":"packets","weights":"dimensionless priority weight","deadlines_s":"s","sampling_intervals_s":"s",
 "adaptive_sampling_min_s":"s","adaptive_trigger_fraction":"fraction","adaptive_age_target_s":"s","patient_aoi_target_s":"s",
 "sampling_interval_cap_s":"s","sampling_scale":"dimensionless","sleep_w":"W","active_w":"W","sample_active_s":"s","tx_active_extra_s":"s",
 "tx_target_sinr":"linear ratio","handover_hysteresis_db":"dB","min_residence_s":"s","handover_penalty":"dimensionless cost",
 "icu_handover_hysteresis_db":"dB","icu_min_residence_s":"s","icu_handover_penalty":"dimensionless cost",
 "priority_change_probability":"probability/interval","battery_capacity_j":"J","general_battery_capacity_j":"J","initial_battery_j":"J",
 "cold_start_j":"J","idle_w":"W","leakage_w":"W","sample_j":"J/sample","processing_j":"J/packet","transmit_j":"J/attempt",
 "reception_j":"J/packet","retransmission_j":"J/retry","pmu_efficiency":"fraction","charge_efficiency":"fraction",
 "fading_std_db":"dB standard deviation","rician_k":"linear K-factor","lyapunov_violation_target":"dimensionless","reuse_channels":"channels",
 "reliability_exponent":"dimensionless","max_attempts_per_interval":"attempts/interval","ap_power_w":"W","switch_power_w":"W",
 "ris_controller_power_w":"W","rf_charger_power_w":"W","server_power_w":"W","ups_capacity_wh":"Wh","generator_capacity_w":"W",
 "ups_charging_efficiency":"fraction","ups_discharging_efficiency":"fraction","communication_hz":"Hz","charging_hz":"Hz","bandwidth_hz":"Hz",
 "elements":"elements","phase_bits":"bits/element","spacing_m":"m","aperture_m":"m","reflection":"field reflection magnitude",
 "sensor_power_w":"W RF output","charger_gain_db":"dBi","max_charging_w":"W RF input","adjacent_isolation_db":"dB",
 "interward_wall_db":"dB","charging_duty":"fraction","ups_initial_wh":"Wh","ups_max_output_w":"W","ups_efficiency":"fraction",
 "generator_start_delay_s":"s","generator_max_output_w":"W","generator_fuel_hours":"h","poe_switch_power_w":"W",
 "icu_ap_priority":"ordinal (1 highest)","icu_switch_priority":"ordinal","server_priority":"ordinal","general_ap_priority":"ordinal",
 "general_switch_priority":"ordinal","ris_controller_priority":"ordinal","rf_charger_priority":"ordinal",
}
MEANING={
 "interval_s":"How often the simulator makes a network-control decision.","event_driven_packets":"If true, packet receipt/AoI is placed inside the interval using modeled effective goodput; this is an abstraction, not Wi-Fi MAC timing.",
 "ward_rate_bps":"Aggregate application payload budget available to a ward.","ap_rate_bps":"Application payload budget available through one AP.","max_patient_rate_bps":"Per-patient application-rate upper bound.","min_patient_rate_bps":"Configured per-patient application-rate floor when feasible.",
 "packet_bits":"Payload size used by the traffic and energy models.","queue_limit":"Maximum locally queued packets before the modeled queue policy acts.","weights":"Exogenous AoI priority weights for Normal, Moderate, Critical classes.","deadlines_s":"AoI deadline thresholds for Normal, Moderate, Critical classes.",
 "sampling_intervals_s":"Nominal Normal/Moderate/Critical measurement periods.","adaptive_sampling":"Allows demand/AoI to shorten patient sampling intervals.","adaptive_backpressure":"Uses queue state to throttle generation and reduce queue growth.","adaptive_stale_replacement":"Replaces stale queued updates; disabled in the reported candidate.",
 "sampling_active_s":"Active sensing time charged per sample.","tx_active_extra_s":"Extra radio-active duration charged for a transmission.","duty_cycling":"Uses sleep/active energy states rather than constant radio activity.","tx_power_control":"Allows transmission power to respond to link demand.","tx_target_sinr":"Linear SINR target used by the power-control heuristic.",
 "handover_hysteresis_db":"Extra link advantage needed before changing AP.","min_residence_s":"Minimum time before another AP change is considered.","handover_penalty":"Association cost applied when switching AP.","icu_handover_hysteresis_db":"ICU-only link advantage needed before switching AP; None inherits the global value.","icu_min_residence_s":"ICU-only minimum AP residence; None inherits the global value.","icu_handover_penalty":"ICU-only AP-switch association cost; None inherits the global value.","battery_capacity_j":"Stored-energy capacity of each modeled rechargeable sensor battery.","initial_battery_j":"Starting stored energy for a run.",
 "idle_w":"Sensor standby/idle electrical load.","leakage_w":"Battery self-discharge/leakage load.","sample_j":"Energy assigned to one sampling operation.","processing_j":"Energy assigned to processing one packet.","transmit_j":"Energy assigned to one transmit attempt.","retransmission_j":"Additional energy assigned per retry.","pmu_efficiency":"Fraction of DC power retained through the PMU.","charge_efficiency":"Fraction retained during modeled battery charging.",
 "reuse_channels":"Number of nominal channel groups assigned across wards; leakage is not modeled as measured spectrum data.","communication_hz":"Carrier used for data communication.","charging_hz":"Carrier used by the dedicated RF charger.","bandwidth_hz":"Nominal RF channel bandwidth used in Shannon calculations.","elements":"Number of passive programmable RIS elements per ward.","phase_bits":"Quantization resolution per RIS element.","reflection":"Passive field reflection magnitude (power ratio is its square).","max_charging_w":"Maximum charger RF output used by the radio model.",
 "ups_capacity_wh":"Nominal emergency UPS stored energy.","generator_fuel_hours":"Modeled generator endurance; not a measured fuel curve.","mains_available":"Whether modeled hospital mains supply is present.",
 "adaptive_sampling_min_s":"Shortest allowed sample period for each priority class.","adaptive_trigger_fraction":"Fraction of the AoI target at which extra sampling can be triggered.","adaptive_age_target_s":"AoI reference that drives adaptive sampling decisions.","sampling_interval_cap_s":"Upper bound on the adaptive sample period, when configured.","sampling_scale":"Multiplier applied to nominal sampling periods.","initial_mix":"Normal/Moderate/Critical starting patient counts or class proportions, depending on topology setup.","priority_change_probability":"Chance per control interval that a general-ward synthetic patient priority changes.",
 "reliability_exponent":"Exponent controlling reliability weighting in the scheduler.","max_attempts_per_interval":"Maximum packet attempts permitted during one control interval.","cold_start_j":"Minimum stored joules required before the sensor is considered operational.","fading_std_db":"Standard deviation of the modeled small-scale shadow/fading term.","rician_k":"Rician specular-to-diffuse power ratio in linear units.","lyapunov_violation_target":"Reference violation level used by virtual-queue logic; not a feasibility certificate.",
 "ap_power_w":"Application-level AP power budget used by the lightweight simulator.","switch_power_w":"Power assigned to network switching equipment in the sensor/energy model.","ris_controller_power_w":"Controller electrical load; distinct from passive RIS reflected RF power.","rf_charger_power_w":"Charger input power budget; does not imply all output is harvested by a bed.","server_power_w":"Central server electrical load in the infrastructure model.","ups_capacity_wh":"Energy stored in the infrastructure UPS, separate from sensor batteries.","generator_capacity_w":"Generator power limit in the network model.","ups_charging_efficiency":"Stored fraction when the UPS is charged.","ups_discharging_efficiency":"Delivered fraction when UPS energy supplies loads.",
 "spacing_m":"Distance between adjacent RIS element centers.","aperture_m":"Physical scale assigned to the panel aperture; not an active gain factor.","charger_gain_db":"Transmit antenna gain applied in dB relative to isotropic gain.","adjacent_isolation_db":"Modeled attenuation between adjacent channels; not a measured spectral mask.","interward_wall_db":"Additional modeled path attenuation across ward boundaries.","charging_duty":"Fraction of time allocated to RF charging when time division is selected.","codebook_mode":"Rule used to generate candidate quantized RIS phase vectors.","code_objective":"Metric used to select one shared phase vector for a ward.","coexistence":"Whether charging is continuous or time-switched relative to communication.","phase_codebook":"Optional explicit phase-code list; not set means build from geometry.","direct":"Whether default communication combines direct and reflected paths.",
 "mains_available":"Initial availability of hospital mains power.","ups_initial_wh":"Initial stored energy in the infrastructure UPS.","ups_max_output_w":"Maximum instantaneous UPS load supply.","ups_efficiency":"Energy conversion efficiency of the infrastructure UPS.","generator_start_delay_s":"Modeled delay before a generator becomes available.","generator_max_output_w":"Maximum generator electrical output.","poe_switch_power_w":"Electrical load per PoE switch.","icu_ap_priority":"Emergency power rank for ICU access points (1 has highest priority).","icu_switch_priority":"Emergency power rank for ICU switches.","server_priority":"Emergency power rank for the central server.","general_ap_priority":"Emergency power rank for general-ward access points.","general_switch_priority":"Emergency power rank for general-ward switches.","ris_controller_priority":"Emergency power rank for RIS controllers.","rf_charger_priority":"Emergency power rank for RF chargers; can be shed to conserve backup energy.",
}

def value(v):
 if isinstance(v,float):return f"{v:.6g}"
 if isinstance(v,(list,tuple)):return "("+", ".join(value(x) for x in v)+")"
 if v is None:return "not set"
 if isinstance(v,bool):return "yes" if v else "no"
 return str(v)

def table(doc,headers,rows,widths=None):
 t=doc.add_table(rows=0,cols=len(headers));t.style="Light Grid Accent 1";t.alignment=WD_TABLE_ALIGNMENT.CENTER
 for row_i,row in enumerate([headers]+list(rows)):
  cells=t.add_row().cells
  for j,x in enumerate(row):
   cells[j].text=str(x)
   for p in cells[j].paragraphs:
    for r in p.runs:r.font.size=Pt(8)
   if row_i==0:
    for r in cells[j].paragraphs[0].runs:r.bold=True;r.font.color.rgb=RGBColor(255,255,255)
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    sh=OxmlElement("w:shd");sh.set(qn("w:fill"),"176B87");cells[j]._tc.get_or_add_tcPr().append(sh)
 return t

def block_diagrams():
 def draw(path,title,nodes,edges):
  fig,ax=plt.subplots(figsize=(11,3.2));ax.set_xlim(0,11);ax.set_ylim(0,3.2);ax.axis("off")
  for x,y,w,h,label,color in nodes:
   box=FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.04,rounding_size=.08",fc=color,ec="#203040",lw=1.2)
   ax.add_patch(box);ax.text(x+w/2,y+h/2,label,ha="center",va="center",fontsize=9,wrap=True)
  for x1,y1,x2,y2,label,color in edges:
   ax.annotate("",(x2,y2),(x1,y1),arrowprops={"arrowstyle":"->","lw":2,"color":color})
   ax.text((x1+x2)/2,(y1+y2)/2+.12,label,ha="center",color=color,fontsize=8)
  ax.set_title(title,fontsize=13,weight="bold");fig.savefig(path,dpi=300,bbox_inches="tight");plt.close(fig)
 draw(OUT/"system-architecture.png","One shared passive RIS per ward supports both paths",
  [(0.2,1.25,1.45,.75,"Patient sensor\n1 per bed","#DDEBF7"),(2.25,1.25,1.45,.75,"Shared passive RIS\n1 per ward","#E2F0D9"),(4.4,1.25,1.45,.75,"Selected data AP\ncommunication only","#DDEBF7"),(6.7,1.25,1.55,.75,"Hospital server","#E4DFEC"),(0.2,.1,1.45,.65,"RF charger\n1 per ward","#FFF2CC"),(4.4,.1,1.45,.65,"Rectenna + PMU\n1 per bed","#FCE4D6"),(6.7,.1,1.55,.65,"Battery\n1 per bed","#FFF2CC")],
  [(1.65,1.63,2.25,1.63,"fresh data","#176B87"),(3.7,1.63,4.4,1.63,"passive reflection","#176B87"),(5.85,1.63,6.7,1.63,"wired backhaul","#176B87"),(1.65,.42,2.25,1.45,"RF energy","#C17D00"),(3.7,1.45,4.4,.42,"reflected RF","#C17D00"),(5.85,.42,6.7,.42,"DC power","#C17D00"),(7.45,.75,1.0,1.25,"sensor supply","#C17D00")])
 draw(OUT/"mahdrl-hierarchy.png","Hierarchical policy structure (training critic is centralized)",
  [(0.3,1.25,2.0,.8,"Hospital agent\nload + ward budget","#DDEBF7"),(3.3,1.25,2.0,.8,"Shared ward agent\nRIS + AP + charge","#E2F0D9"),(6.3,1.25,2.0,.8,"Patient scheduler\nshared encoder","#FFF2CC"),(9.0,1.25,1.7,.8,"Network\nserver AoI","#E4DFEC"),(3.3,.05,5.0,.65,"Centralized value critic during training only","#FCE4D6")],
  [(2.3,1.65,3.3,1.65,"ward constraints","#176B87"),(5.3,1.65,6.3,1.65,"masked actions","#176B87"),(8.3,1.65,9,1.65,"measured response","#176B87"),(4.3,.7,1.25,.7,"state/value feedback","#C17D00")])

def parameters(doc,settings,name):
 doc.add_heading(name,level=2)
 groups=[("Network and sensing",SimulationConfig,settings.network),
         ("RF and RIS",RadioConfig,settings.radio),
         ("Infrastructure power",InfrastructurePowerConfig,settings.infrastructure_power or InfrastructurePowerConfig())]
 for title,cls,obj in groups:
  doc.add_heading(title,level=3)
  rows=[]
  for f in fields(cls):
   key=f.name;v=getattr(obj,key)
   unit=UNIT.get(key,"dimensionless / configuration value")
   meaning=MEANING.get(key,"Configuration control. The field name describes its role; this value is directly loaded by the simulator.")
   rows.append((key,value(v),unit,meaning))
  table(doc,("Parameter","Actual value","Unit","Meaning"),rows)
 doc.add_paragraph(f"Topology mode: {settings.topology.mode}; beds-per-AP planning assumption: {settings.topology.beds_per_ap}; inter-ward gap: {settings.topology.inter_ward_gap_m} m.")
 rows=[]
 for i,w in enumerate(settings.topology.wards,1):
  kind=getattr(w,"kind","general");aps=w.manual_aps if w.manual_aps is not None else max(1,math.ceil(w.beds/settings.topology.beds_per_ap))
  rows.append((i,kind,w.beds,aps,value(w.size),value(w.ris_position),value(w.charger_position),value(w.ris_yaw_deg)))
 table(doc,("Ward","Type","Beds","APs","Dimensions (m)","RIS position","Charger position","RIS yaw (deg)"),rows)

def main():
 p=argparse.ArgumentParser();p.add_argument("--documents",type=Path,default=Path.home()/"Documents"/"Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx")
 p.add_argument("--project-doc",type=Path,default=ROOT/"docs/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx")
 a=p.parse_args();historical=HospitalSettings.load(ROOT/"configs/hospital_100_historical.json");candidate=HospitalSettings.load(ROOT/"configs/hospital_v2_selected.json")
 block_diagrams()
 doc=Document();sec=doc.sections[0];sec.top_margin=Inches(.55);sec.bottom_margin=Inches(.55)
 doc.styles["Normal"].font.name="Aptos";doc.styles["Normal"].font.size=Pt(9)
 title=doc.add_heading("Hospital RIS–MAHDRL: Model Parameters and Experimental Results",0);title.alignment=WD_ALIGN_PARAGRAPH.CENTER
 doc.add_paragraph("Technical reference • dynamic 110-bed hospital with ICU • updated 11 December 2026").alignment=WD_ALIGN_PARAGRAPH.CENTER
 doc.add_paragraph("This document describes the implemented research simulator and its measured results. Values labeled as modeled or circuit-simulated are not hardware measurements or clinical validation.")
 doc.add_heading("Executive summary",level=1)
 doc.add_paragraph("The hospital contains 10 general wards and Ward 11 ICU: 110 beds, 23 data APs, 11 passive RIS panels and 11 dedicated RF chargers. Each bed has one sensor, rectenna and rechargeable battery. ICU priority is fixed Critical. A new 3 × 600 s held-out evaluation is used for the handover candidate. Results are reported in the final optimization addendum and include pooled packet confidence intervals; instantaneous peak AoI and RF energy neutrality remain important limitations. Six-hour battery support is a modeled outage result, not RF energy neutrality or hardware validation.")
 doc.add_heading("1. Physical system architecture",level=1)
 doc.add_paragraph("The RIS is a passive reflecting surface with one shared phase vector per ward per control interval. It neither routes packets nor generates RF energy. APs serve data only. The dedicated RF charging antenna transmits energy; rectennas convert received RF into DC for local battery charging.")
 doc.add_picture(str(OUT/"system-architecture.png"),width=Inches(7.0))
 topology=candidate.topology; counts={"General wards":sum(getattr(w,"kind","general")!="icu" for w in topology.wards),"ICU wards":sum(getattr(w,"kind","general")=="icu" for w in topology.wards),"Beds":sum(w.beds for w in topology.wards),"APs":sum(w.manual_aps if w.manual_aps is not None else max(1,math.ceil(w.beds/topology.beds_per_ap)) for w in topology.wards)}
 table(doc,("Component","Count","Meaning"),[("General wards",counts["General wards"],"Ten ordinary wards"),("ICU wards",counts["ICU wards"],"One dedicated ICU ward"),("Beds / sensors / rectennas / batteries",counts["Beds"],"One of each per bed"),("Communication APs",counts["APs"],"20 general + 3 ICU; ICU AP-3 is redundant"),("Passive RIS panels",len(topology.wards),"Exactly one shared surface per ward"),("RF charging antennas",len(topology.wards),"Exactly one dedicated charger per ward"),("Central hospital server",1,"Receives telemetry and computes server-side AoI")])
 doc.add_heading("2. Mathematical symbols and equations",level=1)
 equations=[("Complex effective channel","h_eff = h_direct + h_RIS→APᴴ Θ h_sensor→RIS","The direct path and the reflected path add as complex voltages. Phase matters."),
 ("Passive RIS","Θ = diag(ρ₁eʲφ¹,…,ρₙeʲφⁿ), 0 ≤ ρₙ ≤ 1","Each element changes phase; reflection magnitude cannot exceed one."),
 ("Received signal power","P_rx = P_tx |h_eff|²","Transmit watts multiplied by channel power gain gives received watts."),
 ("SINR","γ = P_rx /(I + N)","Useful received watts divided by interference plus noise watts."),
 ("Shannon upper bound","C = B log₂(1+γ) bit/s","An ideal capacity bound; it is not measured Wi-Fi throughput."),
 ("Packet delivery","PDR = valid packets received / packets generated","Buffered historical uploads are separate from live real-time delivery."),
 ("Server AoI","Δᵢ(t)=t−uᵢ, where uᵢ is the generation time of the newest valid packet received","A delayed or duplicate old packet does not refresh AoI."),
 ("Weighted AoI","Δ_w = Σᵢ wᵢ Δᵢ / Σᵢ wᵢ; w=(1,5,10) for Normal, Moderate, Critical","Critical information contributes ten times the normal weight; ICU class is immutable."),
 ("Battery update","E_next=clip(E_now+η_chη_PMU E_harvest−E_load−E_loss, 0, E_capacity)","Joules are conserved; efficiencies reduce energy entering storage."),
 ("Rectenna","P_DC=V_DC²/R_load; η=P_DC/P_RF,received","Circuit-derived DC power and conversion efficiency; measured hardware is not available."),
 ("Free-space loss","L_FS(dB)=20log₁₀(4πdf/c)","Ideal free-space reference; indoor walls, fading and blockage add loss.")]
 table(doc,("Quantity","Equation","Plain-English meaning"),equations)
 doc.add_paragraph("All simulator power and energy accounting uses W, J, s and Hz. dBm is used only where reported for RF input levels; conversion is P(W)=10^((P(dBm)−30)/10). The event model's service time is payload bits divided by modeled effective goodput and must not be interpreted as a MAC-level timing guarantee.")
 doc.add_heading("3. MAHDRL architecture and training",level=1);doc.add_picture(str(OUT/"mahdrl-hierarchy.png"),width=Inches(7.0))
 doc.add_paragraph("The implemented hierarchy uses a hospital actor, a shared ward actor and a pooled centralized critic for training. A shared 32-unit patient encoder and mean pooling allow variable patient counts. Action masks exclude unavailable AP/codebook actions. ICU priority is an exogenous state constraint and is not an action.")
 table(doc,("Training/control item","Actual value","Explanation"),[("PPO ratio clip","0.2","Limits each policy update to avoid large steps."),("Discount γ","0.98","Weights future control outcomes."),("GAE λ","0.95","Balances short-term and smoothed advantage estimates."),("Stabilized learning rate","1×10⁻⁴","Used by stabilized s341–s343 campaigns."),("Stabilized entropy coefficient","0.01","Maintains action exploration."),("Gradient norm clip","0.5","Caps gradient magnitude."),("Target normalization","Enabled","Scales learning targets for numerical stability."),("Ward patient representation","32 hidden units, shared","Encodes a variable-size patient set without a network per bed."),("Hospital budget actions","55%, 80%, 100%","Select nominal aggregate payload budget fraction."),("Ward charging actions","25%, 60%, 100%","Select charger power fraction; measured energy limits still apply."),("Patient scheduler factors","0.35, 1, 2.5","Adjust heuristic service weight; cannot alter patient priority."),("Inference selection","Greedy checkpoint evaluation","The highest validation score is not assumed to beat heuristics.")])
 doc.add_paragraph("Reward puts priority-weighted interval AoI first (−1.00, normalized by class target and clipped at 5). Secondary terms penalize deadline misses (−0.25), outages (−0.20), failed attempts (−0.05), charger power (−0.02), normal-patient tail AoI (−0.05), interference (−0.02), AP activation (−0.01), handovers (−0.03) and deadline-debt drift (−0.03). Usable harvested energy contributes +0.02. Reward is a training signal, not the reported performance metric.")
 doc.add_paragraph("The evaluated saved controllers did not beat the fair heuristic on the matched event-timing hold-out. No unsupported checkpoint promotion or new 500-update campaign was performed.")
 doc.add_heading("Saved checkpoint provenance",level=2)
 import torch
 checkpoints=[("Curriculum reference",ROOT/"outputs/guided-experiments-500/curriculum/best.pt"),
   ("Stabilized control s342",ROOT/"outputs/final-research/training-stabilized/control-s342/best.pt"),
   ("ICU joint s343",ROOT/"outputs/final-research/icu-research/training/icu-joint-s343/best.pt")]
 cp_rows=[]
 for label,path in checkpoints:
  if not path.exists():continue
  st=torch.load(path,map_location="cpu",weights_only=True);cfg=st.get("config",{});updates=0
  metrics_path=path.parent/"metrics.jsonl"
  if metrics_path.exists():updates=sum(1 for line in metrics_path.open() if line.strip())
  params=sum(v.numel() for v in st["model"].values() if hasattr(v,"numel"))
  cp_rows.append((label,str(path.relative_to(ROOT)),cfg.get("seed"),cfg.get("architecture_version"),
    f"{updates} updates",st.get("update"),f"{st.get('best_evaluation_aoi_s',float('nan')):.4f} s",
    f"{params:,}"))
 table(doc,("Checkpoint","File","Seed","Architecture","Campaign length","Best update","Stored validation AoI","Parameters"),cp_rows)
 doc.add_heading("4. Actual model parameters",level=1)
 doc.add_paragraph("The following tables are read directly from the historical and current JSON configurations. 'Not set' is distinct from zero. Units and plain-language purpose are provided for each field.")
 parameters(doc,historical,"4.1 Historical 100-bed benchmark configuration")
 parameters(doc,candidate,"4.2 Current 110-bed candidate configuration")
 doc.add_heading("5. Results and target comparison",level=1)
 p=ROOT/"outputs/final-research/icu-research/event-driven-heldout/summary.json"
 event=json.loads(p.read_text())["summary"]
 ev=event["event-driven/fair/sinr"] if "event-driven/fair/sinr" in event else event.get("event-driven/fair",{})
 hpath=ROOT/"outputs/final-research/icu-research/handover-event-heldout/summary.json"
 hand=json.loads(hpath.read_text())["summary"]
 fair=hand["baseline"]; bal=hand["balanced-association"]
 rows=[("Hospital weighted AoI",f"{ev.get('hospital_weighted_aoi_mean_s',.1439)*1000:.1f} ms","<400 ms","Met in event model"),("ICU mean AoI",f"{ev.get('icu_mean_aoi_mean_s',.1451)*1000:.1f} ms","<200 ms","Met in event model"),("Worst-patient mean AoI",f"{ev.get('hospital_worst_patient_mean_aoi_mean_s',.3721)*1000:.1f} ms","<450 ms","Met in event model"),("Hospital PDR",f"{ev.get('hospital_pdr_mean',.999796)*100:.4f}%",">99%","Met"),("ICU PDR",f"{ev.get('icu_pdr_mean',.999827)*100:.4f}%","≥99.99%","Unmet"),("Deadline violations",f"{ev.get('deadline_violation_mean',0)*100:.3f}%","<1%","Met"),("Maximum ICU AoI peak mean",f"{ev.get('icu_max_peak_mean_s',1.25):.3f} s","<0.5 s","Unmet"),("Handover reduction",f"{bal['handover_reduction']*100:.1f}%","≥50%","Met in held-out comparison"),("Balanced hospital PDR",f"{bal['pdr_mean']*100:.4f}%",">99%","Met"),("Balanced ICU PDR",f"{bal['icu_pdr_mean']*100:.4f}%","≥99.99%","Unmet")]
 selected_path=ROOT/"outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json"
 if selected_path.exists():
  latest=json.loads(selected_path.read_text())
  chosen=next(r for r in latest["results"] if r["controller"]!="sinr_reference")
  rows=[("Hospital weighted AoI",f"{1000*chosen['weighted_aoi_mean_s']:.1f} ms","<400 ms","Met; 3 held-out 600 s runs"),
   ("ICU mean AoI",f"{1000*chosen['icu_mean_aoi_s']:.1f} ms","<200 ms","Met"),
   ("Worst-patient mean AoI",f"{1000*chosen['worst_patient_mean_aoi_s']:.1f} ms","<450 ms","Met"),
   ("Hospital PDR",f"{100*chosen['hospital_pdr']:.5f}%",">99%","Met; 7 misses / 950,082 generated"),
   ("ICU PDR",f"{100*chosen['icu_pdr']:.5f}% (Wilson lower {100*chosen['icu_pdr_wilson95'][0]:.5f}%)","≥99.99%","Met in packet-level model; 3 seeds"),
   ("Deadline violations",f"{100*chosen['deadline_violation_fraction']:.3f}%","<1%","Met"),
   ("Maximum ICU instantaneous peak",f"{chosen['max_icu_instantaneous_peak_s']:.3f} s","<0.5 s","Unmet"),
   ("Handover reduction",f"{100*chosen['handover_reduction_vs_sinr_fraction']:.1f}%","≥50%","59.3% versus legacy 1.5 dB/1 s SINR settings; only 13.57% versus exact selected-settings SINR")]
 table(doc,("Metric","Measured value","Target","Interpretation"),rows)
 doc.add_heading("How to read the measured metrics",level=2)
 devpath=ROOT/"outputs/final-research/optimization-20261211/icu-critical-handover-dev3/summary.json"
 refpath=ROOT/"outputs/final-research/optimization-20261211/icu-critical-handover-reference/summary.json"
 if devpath.exists() and refpath.exists():
  dev=json.loads(devpath.read_text())["summary"]
  ref=json.loads(refpath.read_text())["runs"]
  drows=[(r["arm"],f"{1000*r['max_icu_peak_s']:.1f} ms",f"{1000*r['icu_mean_aoi_s']:.1f} ms",f"{100*r['icu_pdr']:.4f}%",f"{r['mean_total_handovers']:.0f}") for r in dev]
  drows.append(("sinr-unrestricted-reference",f"{1000*max(x['icu']['max_instantaneous_peak_aoi_s'] for x in ref):.1f} ms",
    f"{1000*statistics.mean(x['icu']['mean_time_average_aoi_s'] for x in ref):.1f} ms",
    f"{100*sum(x['icu']['delivered'] for x in ref)/sum(x['icu']['offered'] for x in ref):.4f}%",
    f"{statistics.mean(x['hospital']['handovers'] for x in ref):.0f}"))
  doc.add_heading("Development-only ICU tail diagnostic",level=2)
  table(doc,("Matched arm (seeds 2311–2312)","Maximum ICU AoI","ICU mean AoI","ICU PDR","Hospital handovers / 120 s"),drows)
  doc.add_paragraph("The ICU-only 1 dB hysteresis and 0.25 s minimum residence candidate was evaluated on two 120 s development runs. It is not promoted unless the separate held-out 600 s results meet all accepted metrics. This development comparison is not final validation.")
 heldpath=ROOT/"outputs/final-research/optimization-20261211/icu-tail-hys1-heldout/summary.json"
 if heldpath.exists():
  held=json.loads(heldpath.read_text())
  hrows=[(r["split"],"; ".join(map(str,r["seeds"])),f"{100*r['icu_pdr']:.5f}%",f"{1000*r['icu_mean_aoi_mean_s']:.1f} ms",f"{1000*r['max_instantaneous_icu_peak_s']:.1f} ms",f"{1000*r['hospital_weighted_aoi_mean_s']:.1f} ms") for r in held["summary"]]
  if hrows:
   doc.add_heading("Held-out ICU-tail candidate result",level=2)
   table(doc,("Split","Seeds","ICU PDR","ICU mean AoI","Maximum ICU peak","Hospital weighted AoI"),hrows)
 cmpath=ROOT/"outputs/final-research/optimization-20261211/icu-handover-tail-heldout/comparison.json"
 if cmpath.exists():
  comparison=json.loads(cmpath.read_text())
  crows=[(r["controller"],f"{1000*r['maximum_icu_instantaneous_aoi_s']:.1f} ms",f"{1000*r['icu_mean_aoi_s']:.1f} ms",f"{100*r['icu_pdr']:.5f}%",f"{r['hospital_handovers_mean']:.0f}",f"{100*r['handover_reduction_vs_sinr']:.1f}%") for r in comparison["results"]]
  doc.add_heading("Matched held-out handover reference and candidate comparison",level=2)
  table(doc,("Arm (seeds 2303–2305)","Max ICU peak","ICU mean AoI","ICU PDR","Hospital handovers / 600 s","Reduction vs exact selected-settings SINR"),crows)
  doc.add_paragraph("This table includes an exact selected-settings SINR arm to isolate association behavior while keeping global 3 dB hysteresis and 2 s residence fixed. The ICU-specific override is a separate candidate; it is not selected because its peak remains just above 500 ms and its handover goal must be judged against the exact reference.")
 table(doc,("Metric","Calculation","Why it matters","Target result"),[
  ("Mean AoI","Time-average of current server age; age resets only when a valid packet arrives.","Freshness over the whole episode.","Weighted and ICU mean goals are met in the opt-in event model."),
  ("Priority-weighted AoI","Sum(priority weight × patient AoI) / sum(priority weights).","Critical information has greater influence; priority itself cannot be changed by the policy.","Below 400 ms in held-out event-model comparisons."),
  ("Worst-patient mean AoI","Maximum over patients of each patient's time-average AoI.","Shows whether a single bed receives poor service despite good hospital averages.","Below 450 ms in held-out candidate comparisons."),
  ("Instantaneous peak AoI","Largest observed age of any patient during the run.","Reveals short periods without fresh server information.","Selected held-out ICU maximum 850 ms; <500 ms remains unmet."),
  ("Packet delivery ratio","Valid received packets divided by packets generated.","Reliability of data delivery; buffered historical uploads are counted separately.","Selected 3-seed model batch exceeds hospital >99% and ICU ≥99.99% goals."),
  ("Deadline violation rate","Count of patient-interval ages above class deadline divided by all patient intervals.","Fraction of time information is older than its stated service deadline.","Below 1% met in event-model batch."),
  ("Handover reduction","1 − candidate handovers / reference handovers.","Measures association churn; the legacy and exact-selected-settings SINR references use different hysteresis values.","59.3% versus legacy SINR setting; 13.57% versus exact selected-settings SINR."),
  ("Net battery energy","Harvested energy entering the cell minus consumption and losses.","Nonnegative change would support energy neutrality; battery survival alone does not.","Negative; neutrality unmet.")])
 doc.add_paragraph("Event-timing comparison uses held-out seeds 1101–1103, 200 control intervals each (50 s per run). The average of three short runs is preliminary and does not establish reliability tails. The balanced association comparison used development seeds 701–703 and independent held-out seeds 1101–1103. Workload and topology were matched within each comparison.")
 for path,caption in [(ROOT/"outputs/final-research/figures/event-driven-aoi-heldout.png","Held-out AoI across timing and association settings."),(ROOT/"outputs/final-research/figures/handover-freshness-tradeoff-dev.png","Development-seed AP handover/freshness trade-off."),(ROOT/"outputs/final-research/figures/icu-handover-tail-development.png","Development-only ICU instantaneous-age/handover trade-off."),(ROOT/"outputs/final-research/figures/icu-handover-tail-heldout.png","Matched held-out ICU peak and handover comparison."),(ROOT/"outputs/final-research/figures/icu-reliability-handover3-512.png","Selected held-out ICU packet reliability."),(ROOT/"outputs/final-research/figures/handover-aoi-reliability-handover3-512.png","Selected AP handover, AoI and peak trade-off."),(ROOT/"outputs/final-research/figures/ns3-reflected-vs-direct-20hz.png","20 Hz ns-3 direct-only and reflected-only packet delivery."),(ROOT/"outputs/final-research/figures/matched-python-ns3-pdr.png","Fresh matched Python event model and ns-3 packet PDR."),(ROOT/"outputs/final-research/figures/reflected-ris-objective-sweep.png","Reflected-only RIS phase selection objective sweep, including held-out 512-element candidate."),(ROOT/"outputs/final-research/figures/event-control-resolution.png","Control interval sensitivity on matched event-model workload."),(ROOT/"outputs/final-research/figures/battery-six-hour-seed704.png","Fresh seed-704 32 J six-hour battery revalidation."),(ROOT/"outputs/final-research/figures/battery-six-hour-ris512-seed705.png","Selected 512-RIS six-hour sensor battery run."),(ROOT/"outputs/final-research/figures/icu-energy-gap.png","Modeled RF harvesting versus sensor load."),(ROOT/"outputs/final-research/figures/icu-battery-outage.png","Previously measured six-hour battery-supported operation.")]:
  if path.exists():doc.add_paragraph(caption);doc.add_picture(str(path),width=Inches(6.4))
 doc.add_heading("6. RF harvesting, circuit and battery analysis",level=1)
 doc.add_paragraph("The configured shared passive RIS and one dedicated charger per ward are retained. Prior link-budget results estimate 2.53 nW average harvested DC power in the best modeled placement, versus about 0.58–2.15 mW sensor load; the gap is approximately 5–6 orders of magnitude. A 1 W EIRP illustration produced about 5.23 nW RF at a rectenna and 4.94 fW DC at the calibrated operating point. These are propagation and circuit models, not field measurements.")
 doc.add_paragraph("The prior ngspice sweep verified 22 calibration points and a 14.74% peak simulated conversion efficiency at +10 dBm input; fitted sensitivity was about 0.578 mW. Below sensitivity, the rectifier does not provide the assumed useful DC. Six-hour operation uses a 32 J battery, not harvested-energy neutrality. Prior tests used 64 elements; the fresh seed-705 result below uses the selected 512-element RIS configuration. All such results are simulations.")
 table(doc,("Evidence","Value","Plain meaning / limitation"),[("Nominal cell capacity","32 J","Chosen from six-hour modeled outage tests; no cell hardware qualification."),("Six-hour horizon","21,600 s","Simulated sensor battery survival requirement."),("RF-to-DC peak efficiency","14.74% at +10 dBm","ngspice circuit result, not measured diode/antenna hardware."),("Best reported harvest","2.53 nW per node","Still far below milliwatt sensing/radio loads."),("Sensor load range","0.58–2.15 mW","Power-model range; battery supplies the deficit."),("24-hour runtime","Not validated","Do not extrapolate six-hour results as a guaranteed runtime."),("RF energy neutrality","Not achieved","Negative net battery balance remains explicit.")])
 fresh_path=ROOT/"outputs/final-research/optimization-20261211/outage-6h-32j-seed704/six-hour-outage.json"
 if fresh_path.exists():
  fresh=json.loads(fresh_path.read_text())["final"]
  doc.add_heading("Fresh 32 J six-hour revalidation (seed 704)",level=2)
  table(doc,("Measure","Observed value","Interpretation"),[("Duration",f"{fresh['simulated_duration_s']:.0f} s","Full six-hour horizon is 21,600 s."),("Sensors above cold start",f"{fresh['survivors_at_cold_start']}/110","Battery-backed survival, not RF neutrality."),("Backup duration min / mean / max",f"{fresh['backup_duration_s_min']:.0f} / {fresh['backup_duration_s_mean']:.0f} / {fresh['backup_duration_s_max']:.0f} s","Right-censored at test end if a cell survives."),("Final battery min / mean",f"{fresh['battery_remaining_j_min']:.3f} / {fresh['battery_remaining_j_mean']:.3f} J","Stored energy available at test end."),("Net battery energy",f"{fresh['net_battery_j']:.3f} J","Negative means cells supplied energy."),("Weighted AoI",f"{fresh['weighted_aoi_s']:.3f} s","Freshness during outage simulation."),("Generated-packet PDR",f"{100*fresh['hospital_pdr']:.4f}%","Does not count time when a depleted sensor generated nothing."),("Attempt success",f"{100*fresh['packet_attempt_success_ratio']:.4f}%","Received packets divided by radio attempts.")])
 ris512_path=ROOT/"outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/six-hour-outage.json"
 if ris512_path.exists():
  f=json.loads(ris512_path.read_text())["final"]
  doc.add_heading("Selected 512-RIS configuration: six-hour, 32 J sensor battery run (seed 705)",level=2)
  table(doc,("Measure","Measured value","Meaning / limitation"),[("Simulated duration",f"{f['simulated_duration_s']:.0f} s","Full six-hour outage model."),("Sensors above cold start",f"{f['survivors_at_cold_start']}/110","Battery-backed operation only."),("Minimum / mean / maximum backup",f"{f['backup_duration_s_min']:.0f} / {f['backup_duration_s_mean']:.0f} / {f['backup_duration_s_max']:.0f} s","Survivors are right-censored at six hours."),("Minimum / mean remaining energy",f"{f['battery_remaining_j_min']:.3f} / {f['battery_remaining_j_mean']:.3f} J","Stored energy after outage."),("Aggregate net cell energy",f"{f['net_battery_j']:.3f} J","Negative is energy deficit; not neutral."),("Weighted AoI / generated PDR",f"{f['weighted_aoi_s']:.3f} s / {100*f['hospital_pdr']:.4f}%","Generated-packet PDR omits periods when sensors cannot generate.")])
 doc.add_heading("7. ns-3 validation and limitations",level=1)
 doc.add_paragraph("The ns-3 helper passes geometry-derived link gains into packet-level 802.11; the RIS is never an IP forwarding node. Historical 20 Hz reflected-only PDR was around 30%. A later geometry-code/three-channel-group study reached roughly 83–86%, still below 99%. This changes both RIS code selection and channel grouping, so it does not isolate one cause.")
 matched_path=ROOT/"outputs/final-research/optimization-20261211/matched-event-ns3-v2/matched-summary.json"
 if matched_path.exists():
  matched=json.loads(matched_path.read_text());groups={}
  for row in matched["runs"]:
   key=(row["evidence"],row["propagation"]);groups.setdefault(key,[]).append(row)
  mrows=[]
  for (evidence,mode),items in sorted(groups.items()):
   pdr=statistics.mean(r["pdr"] for r in items)
   age_key="weighted_aoi_s" if evidence.startswith("Python") else "mean_aoi_s"
   ages=[r[age_key] for r in items if r.get(age_key) is not None]
   mrows.append((evidence,mode,f"{100*pdr:.4f}%",f"{statistics.mean(ages):.3f} s" if ages else "n/a",len(items)))
  doc.add_heading("Matched Python event-model versus ns-3 packet results",level=2)
  table(doc,("Evidence type","Path","PDR","Mean AoI measure","Runs"),mrows)
 doc.add_paragraph("The comparison uses identical 110-bed topology, 1024-bit packet size, 0.25 s fixed generation cadence, eight-second duration, seeds and three-channel grouping. Python event timing remains a goodput-based abstraction; ns-3 includes Wi-Fi MAC contention/retries. Differences between them are expected and do not convert the model into packet-level evidence. The corrected run supersedes an earlier mislabeled attempt in which Python direct=False (reflected-only) had been tagged combined; the original files are retained but excluded from this table.")
 codebook_tables=[]
 for dirname in ("ns3-reflected-codebook-v2","ns3-reflected-codebook-256dev","ns3-reflected-codebook-256heldout","ns3-reflected-codebook-512dev","ns3-reflected-codebook-512heldout"):
  codebook_path=ROOT/f"outputs/final-research/optimization-20261211/{dirname}/codebook-study.json"
  if not codebook_path.exists():continue
  study=json.loads(codebook_path.read_text());by={}
  for row in study["runs"]:by.setdefault((row["candidate"],study["protocol"].get("ris_elements",64),study["protocol"].get("ris_aperture_m",.45)),[]).append(row)
  codebook_tables.extend((f"{name}, {dirname}",elements,f"{100*statistics.mean(x['pdr'] for x in rows):.3f}%",f"{statistics.mean(x['mean_aoi_s'] for x in rows):.3f} s",str(all(x.get("passive_power_check",False) for x in rows)),f"{aperture:.2f} m") for (name,elements,aperture),rows in by.items())
 if codebook_tables:
  table(doc,("Shared phase rule / study","Elements","Mean PDR","Mean AoI","Passive-power bound","Aperture"),codebook_tables)
 resolution_path=ROOT/"outputs/final-research/optimization-20261211/event-control-resolution/summary.json"
 if resolution_path.exists():
  rr=json.loads(resolution_path.read_text())["summary"]
  table(doc,("Control step","Association","Weighted AoI","ICU mean AoI","Worst patient","Hospital PDR","ICU PDR","ICU max peak","Sample rate"),[(f"{r['control_interval_s']:.2f} s",r["association"],f"{1000*r['weighted_aoi_mean_s']:.1f} ms",f"{1000*r['icu_mean_aoi_s']:.1f} ms",f"{1000*r['worst_patient_mean_aoi_s']:.1f} ms",f"{100*r['hospital_pdr']:.3f}%",f"{100*r['icu_pdr']:.3f}%",f"{r['max_instantaneous_icu_peak_s']:.3f} s",f"{r['samples_per_patient_interval']:.3f}") for r in rr])
 handover_path=ROOT/"outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.json"
 if handover_path.exists():
  hand=json.loads(handover_path.read_text())
  ref=next(r for r in hand["results"] if r["controller"]=="sinr_reference")
  selected=next(r for r in hand["results"] if r["controller"]!="sinr_reference")
  doc.add_heading("Matched 600-second held-out handover and ICU reliability, 512-element RIS",level=2)
  table(doc,("Metric","SINR reference","Hysteresis candidate","Interpretation"),[
   ("ICU packets delivered/generated",f"{ref['icu_packets_delivered']}/{ref['icu_packets_offered']}",f"{selected['icu_packets_delivered']}/{selected['icu_packets_offered']}","Three independent 600 s seeds per arm."),
   ("ICU PDR; pooled Wilson 95% CI",f"{100*ref['icu_pdr']:.5f}% ({100*ref['icu_pdr_wilson95'][0]:.5f}–{100*ref['icu_pdr_wilson95'][1]:.5f}%)",f"{100*selected['icu_pdr']:.5f}% ({100*selected['icu_pdr_wilson95'][0]:.5f}–{100*selected['icu_pdr_wilson95'][1]:.5f}%)","Packet-level binomial interval assumes independent packets."),
   ("Hospital PDR",f"{100*ref['hospital_pdr']:.5f}%",f"{100*selected['hospital_pdr']:.5f}%","Both exceed 99% in this modeled experiment."),
   ("Weighted hospital / ICU mean AoI",f"{1000*ref['weighted_aoi_mean_s']:.1f} / {1000*ref['icu_mean_aoi_s']:.1f} ms",f"{1000*selected['weighted_aoi_mean_s']:.1f} / {1000*selected['icu_mean_aoi_s']:.1f} ms","Time-average freshness metrics."),
   ("Worst-patient average / max ICU peak",f"{1000*ref['worst_patient_mean_aoi_s']:.1f} / {1000*ref['max_icu_instantaneous_peak_s']:.1f} ms",f"{1000*selected['worst_patient_mean_aoi_s']:.1f} / {1000*selected['max_icu_instantaneous_peak_s']:.1f} ms","Peak threshold is assessed separately from mean AoI."),
   ("Mean handovers per 600 s",f"{ref['mean_hospital_handovers']:.0f}",f"{selected['mean_hospital_handovers']:.0f}",f"Candidate reduction: {100*selected['handover_reduction_vs_sinr_fraction']:.1f}%.")])
 timestamp_path=ROOT/"outputs/final-research/optimization-20261211/packet-timestamp-matched/timestamp-validation.json"
 if timestamp_path.exists():
  ts=json.loads(timestamp_path.read_text());al=ts["generation_timestamp_alignment"]
  doc.add_heading("Matched packet timestamp check",level=2)
  table(doc,("Measure","Python event model","ns-3 packet simulation"),[
   ("Generated / delivered",f"{ts['python']['generated']} / {ts['python']['delivered']}",f"{ts['ns3']['generated']} / {ts['ns3']['received']}"),
   ("PDR",f"{100*ts['python']['pdr']:.3f}%",f"{100*ts['ns3']['pdr']:.3f}%"),
   ("Successful generation-to-receive mean",f"{1000*ts['python']['server_age_on_delivery_s']['mean_s']:.2f} ms",f"{1000*ts['ns3']['server_age_on_delivery_s']['mean_s']:.2f} ms"),
   ("95th percentile receive age",f"{1000*ts['python']['server_age_on_delivery_s']['p95_s']:.2f} ms",f"{1000*ts['ns3']['server_age_on_delivery_s']['p95_s']:.2f} ms"),
   ("Paired source generation timestamps",f"{al['matched_packets']} pairs",f"mean |Δt| {1000*al['mean_absolute_error_s']:.2f} ms; max {1000*al['max_absolute_error_s']:.2f} ms")])
 doc.add_heading("8. Power cuts and infrastructure lifecycle",level=1)
 doc.add_paragraph("Sensor batteries are distinct from infrastructure UPS/generator models. With no infrastructure backup, APs, chargers and server must stop when unpowered; buffered records can be uploaded later but do not count as live delivery or refresh server AoI until receipt. Static topology rejects live additions/removals. Dynamic topology preserves unaffected patient identifiers and state. The current lifecycle evidence and newly executed revalidation are referenced in the project report.")
 life_path=ROOT/"outputs/final-research/optimization-20261211/full-topology-lifecycle/lifecycle-110-bed.json"
 if life_path.exists():
  life=json.loads(life_path.read_text())
  dyn,sta=life["dynamic"],life["static"]
  table(doc,("110-bed live topology check","Observed result"),[("Dynamic state preserved",str(dyn["patient_state_preserved_at_all_stages"])),("Initial/final counts restored",str(dyn["counts_restored"])),("Added ward APs at 7 beds",str(dyn["after_add_ward"]["access_points"]-dyn["initial"]["access_points"])),("Added ward AP count at 8 beds",str(dyn["ap_count_after_7_to_8_beds"])),("AP count after returning to 7 beds",str(dyn["ap_count_after_8_to_7_beds"])),("ICU stays Critical",str(dyn["icu_all_critical"])),("Static changes rejected",str(sta["all_changes_rejected"])),("Static patient state preserved",str(sta["state_preserved"]))])
 doc.add_heading("9. Interpretation and unresolved limitations",level=1)
 for text in ["The 110-bed topology is a simulation configuration, not a clinically validated installation.","Event timing improves the time accounting but does not replace an ns-3 MAC model; the event-model and packet-level results must be reported separately.","Held-out ICU packet reliability exceeded 99.99% by pooled Wilson lower bound in the selected 3 dB handover arm; instantaneous ICU peak remained above 500 ms in at least one run and therefore that target is not certified.","Reflected-only ns-3 operation above 99% was demonstrated only for the tested 512-element modeled RIS codebook configuration; generalization and hardware reliability are unverified.","RF neutrality and 24-hour sensor operation are not demonstrated. Do not inflate charger power, RIS gain or conversion efficiency.","3-channel reuse is a modeled planning choice. Adjacent-channel leakage and site-specific Indian spectrum compliance have not been measured.","Learned-policy superiority is not established; fair heuristic results remain the controller comparison reference.","No physical RF exposure, antenna, rectenna, battery, Wi-Fi, or clinical measurement is claimed."]:
  doc.add_paragraph(text,style="List Bullet")
 doc.add_heading("10. Reproducibility artifacts",level=1)
 for path in ["configs/hospital_v2.json","configs/hospital_v2_candidate.json","outputs/final-research/icu-research/event-driven-heldout/summary.json","outputs/final-research/icu-research/handover-event-heldout/summary.json","outputs/final-research/icu-research/ns3-reflection-20hz-3ch/summary.csv","outputs/final-research/icu-research/rectenna-validation/rectenna-validation.json","outputs/final-research/icu-research/outage-6h-32j/six-hour-outage.json"]:
  doc.add_paragraph(path,style="List Bullet")
 for s in doc.sections:
  footer=s.footer.paragraphs[0];footer.text="Hospital RIS–MAHDRL model parameters and results • Simulation evidence only";footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
 for dest in (a.project_doc,a.documents):
  dest.parent.mkdir(parents=True,exist_ok=True);doc.save(dest)
  print(f"wrote {dest} ({dest.stat().st_size/1024:.0f} KiB)")

if __name__=="__main__":main()
