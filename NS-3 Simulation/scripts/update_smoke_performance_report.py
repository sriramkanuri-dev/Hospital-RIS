#!/usr/bin/env python3
"""Append verified persistent-run measurements to the preserved smoke report."""
import json
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'results/continuous-improvements/validated-v2'
REPORT=ROOT/'SMOKE_TEST_PERFORMANCE_REPORT.docx'
summary=json.loads((DATA/'persistent-controller-comparison.json').read_text())
battery=json.loads((DATA/'six-hour-battery-validation.json').read_text())
site=json.loads((DATA/'website-persistent-smoke.json').read_text())
doc=Document(REPORT)
# Idempotently replace this update section when results are regenerated.
body=doc._element.body; children=list(body)
for index,child in enumerate(children):
    if 'Persistent ns-3 integration update — 12 December 2026' in ''.join(child.itertext()):
        for old in children[index:]:
            if old.tag.endswith('}sectPr'): continue
            body.remove(old)
        break
doc.add_page_break();doc.add_heading('Persistent ns-3 integration update — 12 December 2026',0)
doc.add_paragraph('This dated addendum supplements the original smoke-test findings. It preserves the prior measurements and records improvements made after that report. Packet metrics below are actual ns-3.44 packet simulation output. RF harvesting and battery lifetime remain modelled with the existing rectenna calibration; no physical hardware test is claimed.')
doc.add_heading('Persistent network and SINR measurements',1)
doc.add_paragraph('The persistent runner holds one ns-3 Wi-Fi process through controller barriers within each channel-group run. MAC contention/backoff, association and queues therefore do not reset at those barriers. The three channel groups still execute sequentially as separate simulations, so simultaneous cross-channel-group interference is absent. SINR samples include only known sensor-originated data frames received at that sensor’s associated AP; ACKs and beacons are excluded.')
t=doc.add_table(rows=1, cols=7);t.style='Light Shading Accent 1'
for c,v in zip(t.rows[0].cells,['Run','Seeds','Packets received / offered','PDR (pooled; Wilson 95%)','Weighted AoI mean','Worst patient mean AoI','Net battery J/run']): c.text=v
for x in summary['summary']:
 if x['controller_or_config'] not in {'Fixed 17 dBm, 250 ms','Fixed 17 dBm, 310 ms','Adaptive heuristic','Fixed 16 dBm, 250 ms'}:continue
 cells=t.add_row().cells
 vals=[x['controller_or_config'],str(x['independent_seeds']),f"{x['received_packets']} / {x['generated_packets']}",f"{100*x['pooled_pdr']:.4f}% [{100*x['pdr_wilson_95_low']:.4f}, {100*x['pdr_wilson_95_high']:.4f}]",f"{x['weighted_aoi_ms_mean']:.2f} ms",f"{x['worst_patient_average_aoi_ms_mean']:.2f} ms",f"{x['net_energy_j_mean']:.3f}"]
 for c,v in zip(cells,vals):c.text=v
doc.add_paragraph('The fixed 17 dBm / 250 ms reference pooled 10,544/10,560 deliveries (99.8485%; 95% Wilson interval 99.7540–99.9067%) across seeds 8811–8813. Seed-level PDR minimum was 99.7727%. Mean priority-weighted AoI was 128.24 ms and mean across-seed worst-patient average AoI was 144.08 ms. The short-run maximum instantaneous AoI reached 815.70 ms. The ICU delivered 960/960 packets (100% point PDR; 95% Wilson lower bound 99.6014%) across the three 8 s runs. This short sample does not establish a 99.99% reliability guarantee.')
doc.add_paragraph('The 16 dBm / 250 ms sensitivity had pooled PDR 98.8636%, so it is retained as a failed power reduction. The 310 ms scenario is a distinct fixed-cadence workload, not a matched replacement for the 250 ms benchmark; its pooled PDR was 99.8479%, weighted AoI 157.20 ms and across-run maximum instantaneous AoI 1,010.10 ms. It is used for battery sizing only. The adaptive heuristic is not shown to be superior: it has a higher weighted AoI than fixed 250 ms and similar energy deficit. Three seeds and correlated packet outcomes limit the strength of Wilson intervals.')
fig=ROOT/'graphs/continuous-improvements/persistent-controller-comparison.png'
if fig.exists(): doc.add_picture(str(fig),width=Inches(6.2));doc.paragraphs[-1].alignment=1;doc.add_paragraph('Figure. Each bar is a measured independent seed; annotations give that run’s PDR. No interpolated histories are plotted.')
doc.add_heading('Memory and 50 ms sampling diagnostic',1)
p=DATA/'perf-50ms-metrics.json'
if p.exists():
 d=json.loads(p.read_text());m=json.loads((DATA/'perf-50ms.json').read_text())['event_summary'];doc.add_paragraph(f"At 50 ms sampling, the 2-second / 110-bed diagnostic generated {m['generated']} packets with {100*m['pdr']:.3f}% PDR and {1000*m['priority_weighted_mean_aoi_s']:.2f} ms weighted AoI. Wall time was {d['wall_s']:.2f} s; peak process RSS was {d['peak_single_process_rss_mib']:.1f} MiB and sampled process-tree RSS was {d['peak_sampled_tree_rss_mib']:.1f} MiB. The process used about {d['mean_cores_busy']:.2f} CPU cores on average. Full measurements are in `{p.relative_to(ROOT)}`. This offered load is capacity-limited; packet/PHY models were not simplified to improve speed.")
compact=DATA/'memory-stream-verification-seed8811.json'; old=DATA/'fixed17dbm-i250ms-seed8811.json'
if compact.exists() and old.exists():
    doc.add_paragraph(f"Memory reduction check: rerunning the same seed, cadence, transmit power, duration and channel grouping produced the same PDR, AoI and energy values while reducing the aggregate JSON from {old.stat().st_size:,} bytes to {compact.stat().st_size:,} bytes ({100*(1-compact.stat().st_size/old.stat().st_size):.1f}% smaller). Per-tick actions are streamed separately to `{compact.with_suffix('.controller-trace.jsonl').relative_to(ROOT)}`; packet CSV evidence is retained. This is serialized artifact-size evidence, not a process-RSS comparison.")
else: doc.add_paragraph('The 50 ms run metrics and process measurements are recorded under results/continuous-improvements/validated-v2/.')
doc.add_heading('Six-hour battery roll-forward and boundary',1)
doc.add_paragraph(f"The existing 32 J nominal battery configuration was checked for every one of 110 sensors by extrapolating measured short-run per-patient consumption and calibrated rectenna DC storage. All {len(battery['seed_projections'])} seed projections keep all sensors above zero at six hours. Minimum projected duration is {battery['global_minimum_backup_h']:.3f} hours; projected remaining energy after six hours ranges from {battery['global_remaining_energy_j_min']:.3f} J minimum to {battery['global_remaining_energy_j_max']:.3f} J maximum (mean {battery['global_remaining_energy_j_mean']:.3f} J). This is a stationary-rate model roll-forward, not a six-hour packet simulation, battery test, or guaranteed operating duration. RF neutrality is false: average per-run net battery change remains negative because harvested DC power is far below sensor load.")
fig=ROOT/'graphs/continuous-improvements/six-hour-battery-rollforward.png'
if fig.exists(): doc.add_picture(str(fig),width=Inches(6.2));doc.paragraphs[-1].alignment=1;doc.add_paragraph('Figure. Remaining nominal battery energy is projected from measured per-patient run rates; shaded range spans sensor/seed observations.')
doc.add_heading('Website integration and test status',1)
doc.add_paragraph(f"The isolated dual-site test reported: {json.dumps(site['checks'],sort_keys=True)}. The sites displayed actual persistent-run packet counts, patient ages and data-frame SINR, and the animation endpoint returned live packet events. Both sites’ API controls passed dynamic ward/bed changes, state preservation while paused, ICU AP failover, mains-cut/restore, suspend/resume and battery telemetry. No local browser engine was available, so pixel rendering and interactive browser automation were not tested.")
doc.add_heading('Interpretation and remaining limits',1)
doc.add_paragraph('The new evidence fixes the reset-state and aggregated-SINR measurement defects for persistent runs. It does not establish controller superiority, exact per-patient retry energy, live ns-3 AP handover, six-hour executed outage survival, RF energy neutrality, physical RIS response or hardware feasibility. Historical epoch-mode results remain in the original report and are not silently replaced.')
doc.add_paragraph('Reproduce: `PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python "NS-3 Simulation/scripts/run_persistent_website_smoke.py"`; `PYTHONPATH="$PWD" .venv/bin/python "NS-3 Simulation/scripts/analyze_continuous_results.py"`; `scripts/run-tests.sh`.')
doc.save(REPORT)
print(REPORT)
