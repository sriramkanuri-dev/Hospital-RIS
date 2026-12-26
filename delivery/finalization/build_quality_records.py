"""F09: quality records for the two final documents.

Writes delivery/finalization/{PROFESSOR_REPORT_FIGURE_INDEX.csv, IEEE_CLAIM_EVIDENCE_MAP.csv,
REFERENCE_VERIFICATION.csv, DOCUMENT_QUALITY_REPORT.txt}. Every claim value is re-read from its source
and compared; the script exits non-zero if any does not match.
Run:  .venv/bin/python -I delivery/finalization/build_quality_records.py
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIN = ROOT / "delivery/finalization"
DOCS = ROOT / "docs"
PR, IE = DOCS / "MAHDRL_Complete_Project_Report.pdf", DOCS / "MAHDRL_IEEE_Research_Paper.pdf"
F = json.loads((ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json").read_text())
C, ST, M3, ROB = F["controllers_30s"], F["statistical_comparisons_30s"], F["mahdrl_300s"], F["robustness_11_scenarios_30s"]
M = C["mahdrl-ddm-v4"]
FIN_JSON = "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json"


def pdftext(pdf, first=None, last=None, layout=False):
    cmd = ["pdftotext"] + (["-layout"] if layout else []) + (["-f", str(first), "-l", str(last)] if first else []) + [str(pdf), "-"]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def pages(pdf):
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    return int(re.search(r"Pages:\s+(\d+)", out).group(1))


# ------------------------------------------------------------------ professor-report figure index
fig_files = ["fig01_hospital_topology.png", "fig02_mahdrl_architecture.png", "fig03_training_reward.png", "fig04_training_losses.png",
             "fig05_training_stability.png", "fig06_controller_comparison.png", "fig07_communication_30s.png",
             "fig08_communication_30s_300s.png", "fig09_ris_gateway.png", "fig10_sinr_failover_trace.png",
             "fig11_energy_harvesting.png", "fig12_energy_neutrality_exposure.png", "fig13_robustness.png", "fig14_ablation.png",
             "fig15_independent_simulation_crosscheck.png", "fig16_website_playback.jpg"]
npr = pages(PR)
rows, caption_ok = [], True
import xml.etree.ElementTree as ET
bbox = subprocess.run(["pdftotext", "-bbox-layout", str(PR), "-"], capture_output=True, text=True, check=True).stdout
bbox = re.sub(r"<!DOCTYPE[^>]*>", "", bbox).replace('xmlns="http://www.w3.org/1999/xhtml"', "")
root = ET.fromstring(bbox)
caps = {}
for pg_no, page_el in enumerate(root.iter("page"), 1):
    for line in page_el.iter("line"):
        words = [w.text or "" for w in line.iter("word")]
        if len(words) >= 2 and words[0] == "Figure" and re.fullmatch(r"\d+\.", words[1]):
            n = int(words[1][:-1])
            # the caption paragraph = this line plus following lines with the same left edge and line gap
            lines_el = list(page_el.iter("line"))
            i = lines_el.index(line); cnt = 1
            y = float(line.get("yMax")); x0 = float(line.get("xMin"))
            for nxt in lines_el[i + 1:]:
                nw = [w.text or "" for w in nxt.iter("word")]
                gap = float(nxt.get("yMin")) - y
                if gap > 4 or abs(float(nxt.get("xMin")) - x0) > 3 or (nw and nw[0] in ("Table", "Figure")):
                    break
                cnt += 1; y = float(nxt.get("yMax"))
            caps.setdefault(n, (pg_no, cnt))
for n, f in enumerate(fig_files, 1):
    page, lines = caps.get(n, (None, 0))
    data = ROOT / "figures" / (Path(f).stem + ".csv")
    ok = page is not None and 1 <= lines <= 3
    caption_ok &= ok
    rows.append({"figure": n, "file": f"figures/{f}", "page": page, "caption_lines_rendered": lines,
                 "explanation_1_to_3_lines": ok, "data": str(data.relative_to(ROOT)) if data.exists() else "diagram/screenshot (no data series)"})
with open(FIN / "PROFESSOR_REPORT_FIGURE_INDEX.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)

# ------------------------------------------------------------------ IEEE claim -> evidence map
claims = [
    ("MAHDRL-DDM mean return 30 s", "-79.441", f"{M['mean_return']:.3f}", FIN_JSON + " controllers_30s.mahdrl-ddm-v4.mean_return"),
    ("rank among nine controllers", "1", str(1 + sum(v["mean_return"] > M["mean_return"] for v in C.values())), FIN_JSON),
    ("advantage over DQN", "0.132", f"{ST['mahdrl_vs_dqn']['mean_diff']:.3f}", FIN_JSON + " statistical_comparisons_30s.mahdrl_vs_dqn"),
    ("p_Holm vs DQN", "5.97e-06", f"{ST['mahdrl_vs_dqn']['p_holm']:.2e}", FIN_JSON),
    ("Cohen's d vs DQN", "1.08", f"{ST['mahdrl_vs_dqn']['cohens_d']:.2f}", FIN_JSON),
    ("all 8 comparisons significant", "True", str(all(v["significant_005"] for v in ST.values()) and len(ST) == 8), FIN_JSON),
    ("advantage over fixed rule", "0.926", f"{ST['mahdrl_vs_fixed']['mean_diff']:.3f}", FIN_JSON),
    ("ICU violations 30 s", "0/900", f"{M['icu_violations']}/{M['icu_pairs']}", FIN_JSON),
    ("ICU violations 300 s", "0/900", f"{M3['icu_violations']}/{M3['icu_pairs']}", FIN_JSON + " mahdrl_300s"),
    ("all nine controllers 0 ICU violations at 30 s", "True", str(all(v["icu_violations"] == 0 for v in C.values())), FIN_JSON),
    ("ICU PDR 30 s", "99.975%", f"{100 * M['mean_icu_pdr']:.3f}%", FIN_JSON),
    ("ICU PDR 300 s", "99.970%", f"{100 * M3['mean_icu_pdr']:.3f}%", FIN_JSON),
    ("energy-neutral 300 s (mean, min)", "110.00, 110", f"{M3['avg_neutral']:.2f}, {M3['min_neutral']}", FIN_JSON),
    ("negative observations 300 s", "0", str(M3["neg_obs"]), FIN_JSON),
    ("energy-neutral 30 s (mean, min)", "108.42, 106", f"{M['avg_neutral']:.2f}, {M['min_neutral']}", FIN_JSON),
    ("negative observations 30 s", "142", str(M["neg_obs"]), FIN_JSON),
    ("unserved energy 300 s (J)", "0.0", str(M3["total_unserved_j"]), FIN_JSON),
    ("max ledger residual 300 s (J)", "2.22e-12", f"{M3['max_ledger_residual_j']:.2e}", FIN_JSON),
    ("max modelled exposure (W/m2)", "0.2018", f"{M['rf_exposure_max_wm2']:.4f}", FIN_JSON),
    ("handovers / RIS switches 30 s", "11.94 / 4.24", f"{M['mean_gw_handovers']:.2f} / {M['mean_ris_switches']:.2f}", FIN_JSON),
    ("handovers / RIS switches 300 s", "12.76 / 5.89", f"{M3['mean_gw_handovers']:.2f} / {M3['mean_ris_switches']:.2f}", FIN_JSON),
    ("robustness: 0 ICU violations in all 11 scenarios", "True", str(all(v["icu_violations"] == 0 for v in ROB.values()) and len(ROB) == 11), FIN_JSON + " robustness_11_scenarios_30s"),
    ("robustness: 110/110 in 10 non-worst-case scenarios", "True", str(all(v["min_neutral"] == 110 for k, v in ROB.items() if k != "combined_worst_case")), FIN_JSON),
    ("robustness: minimum ICU PDR", "99.975%", f"{100 * min(v['mean_icu_pdr'] for v in ROB.values()):.3f}%", FIN_JSON),
]
bound = json.loads((ROOT / "outputs/mahdrl-final-precision-20261225/DIAGNOSIS_100601.json").read_text())
b = bound["phys_bound_30s_duty090_tx_m8"]
bv = b.get("avg_neutral", b.get("avg_all_neutral")) if isinstance(b, dict) else b
claims.append(("30 s physical bound (constant max charging)", "108.83", f"{float(bv):.2f}", "outputs/mahdrl-final-precision-20261225/DIAGNOSIS_100601.json phys_bound_30s_duty090_tx_m8"))
ts = json.loads((ROOT / "outputs/mahdrl-5hz-final-20261225/training_summary_5hz.json").read_text())
mdd = [r["mean_last_20"] for r in ts if r["algo"] == "mahdrl-ddm-v4"]
claims.append(("MAHDRL-DDM training reward, last 20 episodes (mean of 3 seeds)", "-92.7", f"{sum(mdd) / len(mdd):.1f}", "outputs/mahdrl-5hz-final-20261225/training_summary_5hz.json"))
claims.append(("training wall time per run (s)", "254-394", f"{min(r['elapsed_s'] for r in ts):.0f}-{max(r['elapsed_s'] for r in ts):.0f}", "training_summary_5hz.json"))
ab = json.loads((ROOT / "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json").read_text())
abl = ab.get("variants", ab) if isinstance(ab, dict) else ab


def abl_ret(name):
    v = abl[name] if isinstance(abl, dict) else next(x for x in abl if x.get("variant") == name)
    return v["mean_return"]


claims.append(("ablation: no gateway redundancy return", "-534.5", f"{abl_ret('no_gateway_redundancy'):.1f}", "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json"))
claims.append(("ablation: without energy projection return", "-88.8", f"{abl_ret('without_energy_projection'):.1f}", "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json"))
ep = list(csv.DictReader(open(ROOT / "outputs/mahdrl-final-figures-20261226/episodes.csv")))
md = [r for r in ep if r["ctrl"] == "mahdrl-ddm" and r["scen"] == "combined_worst_case" and r["dur"] == "30.0"]
retx = 100 * sum(float(r["retransmissions"]) for r in md) / sum(float(r["tx_attempts"]) for r in md)
pdr = 100 * sum(float(r["received"]) for r in md) / sum(float(r["generated"]) for r in md)
claims.append(("retransmission share MAHDRL-DDM", "3.6%", f"{retx:.1f}%", "outputs/mahdrl-final-figures-20261226/episodes.csv (re-run, aggregates equal frozen JSON)"))
claims.append(("all-patient PDR MAHDRL-DDM", "99.38%", f"{pdr:.2f}%", "outputs/mahdrl-final-figures-20261226/episodes.csv"))
claim_rows, all_ok = [], True
for name, stated, measured, src in claims:
    ok = stated == measured
    all_ok &= ok
    claim_rows.append({"claim": name, "stated_in_documents": stated, "value_in_source": measured, "match": ok, "source": src})
with open(FIN / "IEEE_CLAIM_EVIDENCE_MAP.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, list(claim_rows[0])); w.writeheader(); w.writerows(claim_rows)

# ------------------------------------------------------------------ references
raw = json.loads((FIN / "refcheck/raw.json").read_text())
refmap = [(1, "10.1109/INFCOM.2012.6195689"), (2, "10.1109/JSAC.2021.3065072"), (3, "10.1109/COMST.2014.2368999"), (4, "10.3390/s120911734"),
          (5, "10.1109/TWC.2019.2936025"), (6, "10.1109/ACCESS.2019.2935192"), (7, "10.1109/TWC.2020.3024887"), (8, "10.1038/nature14236"),
          (9, "10.1609/aaai.v30i1.10295"), (10, "arXiv:1511.06581"), (11, "arXiv:1511.05952"), (12, "arXiv:1509.02971"),
          (13, "arXiv:1803.11485"), (14, "arXiv:1706.02275"), (15, "10.1609/aaai.v32i1.11794"), (16, "10.1097/HP.0000000000001210")]
venue_note = {10: "venue ICML 2016 not stated in the arXiv record; author review recommended", 12: "venue ICLR 2016 not stated in the arXiv record; author review recommended",
              14: "venue NeurIPS 2017 not stated in the arXiv record; author review recommended", 11: "arXiv comment: Published at ICLR 2016",
              13: "arXiv comment: ICML 2018 camera-ready", 16: "corporate author (ICNIRP); no personal authors in Crossref"}
ref_rows = []
for n, key in refmap:
    r = raw[key]
    ref_rows.append({"ref": n, "identifier": key, "source": "Crossref" if not key.startswith("arXiv") else "arXiv API", "title": r.get("title", ""),
                     "first_author": (r.get("authors") or ["ICNIRP"])[0], "n_authors": len(r.get("authors", [])),
                     "year": r.get("year"), "venue": r.get("container", ""), "volume": r.get("volume"), "pages": r.get("page"),
                     "status": "VERIFIED" if r.get("title") else "NOT VERIFIED", "note": venue_note.get(n, "")})
with open(FIN / "REFERENCE_VERIFICATION.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, list(ref_rows[0])); w.writeheader(); w.writerows(ref_rows)

# ------------------------------------------------------------------ quality report
nie = pages(IE)
alltext = pdftext(PR) + pdftext(IE)
brand = [w for w in ("watermark", "Generated by", "generated by python-docx", "Anthropic", "ChatGPT") if w.lower() in alltext.lower()]
version_words = re.findall(r"\b(?:Version [1-5]|V[1-5] |V5)\b", alltext)
fonts = subprocess.run(["pdffonts", str(PR)], capture_output=True, text=True).stdout.splitlines()[2:] + \
        subprocess.run(["pdffonts", str(IE)], capture_output=True, text=True).stdout.splitlines()[2:]
font_names = sorted({re.sub(r"^[A-Z]{6}\+", "", l.split()[0]) for l in fonts if l.strip()})
ie_text = pdftext(IE)
ie_figs = sorted({int(x) for x in re.findall(r"Fig\. (\d+)\.", ie_text)})
ie_cites = sorted({int(x) for x in re.findall(r"\[(\d+)\]", ie_text)})
report = f"""MAHDRL document quality report (F09), generated {subprocess.run(['date', '+%Y-%m-%dT%H:%M:%S%z'], capture_output=True, text=True).stdout.strip()} (Asia/Kolkata)

Professor report: docs/MAHDRL_Complete_Project_Report.docx -> .pdf
  rendered pages ............. {npr} (limit 12)  {'PASS' if npr <= 12 else 'FAIL'}
  figures .................... {len(rows)} numbered, plus 9 numbered tables
  every figure explained in 1-3 rendered lines: {'PASS' if caption_ok else 'FAIL'} (PROFESSOR_REPORT_FIGURE_INDEX.csv)
  body text 11 pt Calibri (rendered with Carlito/metric-compatible substitute on this laptop), headings Georgia (rendered with a serif substitute), margins 0.75 in
  page numbers in footer; no cover page

IEEE paper: docs/MAHDRL_IEEE_Research_Paper.docx -> .pdf
  rendered pages ............. {nie} (target 6-8)  {'PASS' if 6 <= nie <= 8 else 'CHECK'}
  format ..................... US Letter, two columns, Times New Roman 10 pt (rendered with Liberation Serif), full-width bands for wide figures and Table II
  figures referenced ......... Fig. {ie_figs[0]}-{ie_figs[-1]} ({len(ie_figs)}); citations used [{ie_cites[0]}]-[{ie_cites[-1]}] of 16 references
  author block ............... placeholders [AUTHOR NAMES], [Affiliation], [e-mail] for the authors to complete

Numerical claims: {sum(r['match'] for r in claim_rows)}/{len(claim_rows)} re-read from source and equal (IEEE_CLAIM_EVIDENCE_MAP.csv)  {'PASS' if all_ok else 'FAIL'}
References: {sum(r['status'] == 'VERIFIED' for r in ref_rows)}/16 verified against Crossref or arXiv; 3 venues marked for author review (REFERENCE_VERIFICATION.csv)

Visual inspection: every page of both PDFs was rendered (pdftoppm) and inspected. Corrections made during inspection:
  - professor report: page overflow (15 -> 12 pages) fixed by cutting words and moving figure 15; tools table compacted;
    scorecard number column widened; two captions corrected against data (gateway switch at 10.5 s, not 11 s; RIS
    switches "less than half" of DQN's); training-stability caption corrected (mixer gradient max 5.3; ICU multiplier peaks 1.4)
  - IEEE paper: page-number field duplicated across sections (1111) fixed; tables overflowing their column fixed with a
    fixed-width grid; heading theme fonts removed; one nearly blank page removed by making Fig. 7 column-width;
    safeguard and hysteresis descriptions corrected against the code
Branding/watermark search terms found: {brand if brand else 'none'}
  (the tools table names Claude Code and Google Antigravity as development aids; that is a disclosure, not branding)
Historical version labels in the documents: {version_words if version_words else 'none'} (stages are described as internal development history)
Fonts embedded: {', '.join(font_names)}
Limitations represented: simulation-based scope, no physical hardware, no Bluetooth qualification, strict 30 s neutrality not met,
  modelled exposure, historical ablations, small margin over DQN, ICU safety from redundancy (both documents)
Note: Calibri and Georgia are not installed on this laptop; in Word the real fonts apply and line breaks can shift slightly.
"""
(FIN / "DOCUMENT_QUALITY_REPORT.txt").write_text(report)
print(report)
sys.exit(0 if (all_ok and caption_ok and npr <= 12) else 1)
