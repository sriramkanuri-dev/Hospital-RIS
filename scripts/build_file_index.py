#!/usr/bin/env python3
"""Index verified research artifacts with absolute paths and reproduction commands."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "Scientific graphs (300-DPI PNG only; plotted data retained)": [
        "outputs/final-research/figures",
        "outputs/guided-experiments-500/graphs",
    ],
    "Fresh final-optimization experiment data (CSV/JSON/logs)": [
        "outputs/final-research/optimization-20261211",
    ],
    "Historical ICU evaluations and ns-3 evidence": [
        "outputs/final-research/icu-research/event-driven-heldout",
        "outputs/final-research/icu-research/handover-event-heldout",
        "outputs/final-research/icu-research/ns3-topology-matrix-20hz-propagation",
        "outputs/final-research/icu-research/ns3-high-load-matched",
        "outputs/final-research/icu-research/rectenna-validation",
        "outputs/final-research/icu-research/outage-6h-32j",
        "outputs/final-research/icu-research/infrastructure-power",
        "outputs/final-research/icu-research/evaluation-110-final",
        "outputs/final-research/icu-research/training",
        "outputs/final-research/optimization-20261211/icu-critical-handover-dev",
        "outputs/final-research/optimization-20261211/icu-critical-handover-dev3",
        "outputs/final-research/historical/hospital-v2-validation",
        "outputs/final-research/historical/hospital-v2-coverage",
        "outputs/final-research/optimization-20261211/icu-critical-handover-reference",
        "outputs/final-research/optimization-20261211/icu-tail-hys1-heldout",
        "outputs/final-research/optimization-20261211/icu-sinr-selected-controls-heldout",
        "outputs/final-research/optimization-20261211/icu-handover-tail-heldout",
        "outputs/final-research/optimization-20261211/energy-analysis-repeat",
    ],
    "Historical best, latest, and learning-curve records": [
        "outputs/guided-experiments-500/curriculum/best.pt",
        "outputs/guided-experiments-500/curriculum/latest.pt",
        "outputs/guided-experiments-500/curriculum/metrics.jsonl",
        "outputs/final-research/checkpoints",
        "outputs/guided-experiments-500",
        "outputs/final-research/training",
        "outputs/final-research/training-joint",
        "outputs/final-research/training-stabilized",
    ],
    "Topology and selected configuration": [
        "configs/hospital_100_historical.json",
        "configs/hospital_v2.json",
        "configs/hospital_v2_candidate.json",
        "configs/hospital_v2_ris512_candidate.json",
        "configs/hospital_v2_ris512_handover_candidate.json",
        "configs/hospital_v2_ris512_handover3_candidate.json",
        "configs/hospital_v2_icu_tail_candidate.json",
        "configs/hospital_v2_selected.json",
    ],
    "Reports, smoke evidence, and reproducibility": [
        "docs/FINAL_RESEARCH_REPORT.md",
        "docs/FINAL_RESEARCH_REPORT.docx",
        "docs/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx",
        "/home/ideapad/Documents/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx",
        "docs/KNOWN_LIMITATIONS.md",
        "docs/HARDWARE_IMPLEMENTATION_PLAN.md",
        "docs/SMOKE_TEST_REPORT.md",
        "outputs/final-research/smoke-final",
        "scripts/run-smoke-tests.sh",
        "scripts/run-tests.sh",
    ],
    "ns-3 and rectenna circuit source": [
        "validation/hospital-ns3.cc",
        "validation/rectenna.cir",
        "scripts/build-ns3.sh",
    ],
    "Output cleanup, graph checks, and archive provenance": [
        "outputs/final-research/cleanup",
        "outputs/final-research/cleanup-archive.log",
        "scripts/archive_historical_outputs.py",
        "scripts/verify_graph_standard.py",
        "scripts/rebuild_historical_pngs.py",
        "scripts/plot_icu_handover_diagnostic.py",
        "scripts/plot_icu_handover_heldout.py",
        "scripts/regenerate_training_pngs.py",
        "scripts/update_zip_file_index.py",
        "docs/TEST_WARNING_REPORT.md",
    ],
    "Both website source trees and shared backend": [
        "wardrl/hospital/api.py",
        "wardrl/hospital/web/animation.html",
        "wardrl/hospital/web/animation.js",
        "wardrl/hospital/web/command.html",
        "wardrl/hospital/web/command.js",
        "wardrl/hospital/web/style.css",
        "scripts/start-websites.sh",
        "scripts/verify_live_websites.py",
    ],
    "Final research archive and checksum": [
        "outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip",
        "outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip.sha256",
        "/home/ideapad/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst",
        "/home/ideapad/Documents/Hospital_RIS_archives/historical-outputs-20261211.manifest.json",
        "/home/ideapad/Documents/Hospital_RIS_archives/previous-final-r4-20261211.zip",
        "/home/ideapad/Documents/Hospital_RIS_archives/previous-final-r4-20261211.zip.sha256",
    ],
}


def files_for(value):
    path = ROOT / value
    if path.is_dir():
        return sorted(p for p in path.rglob("*") if p.is_file() and
                      p.suffix.lower() in {".png", ".csv", ".json", ".jsonl", ".log", ".pt"})
    return [path] if path.is_file() else []


def main():
    lines = ["# Hospital RIS–MAHDRL verified file index", "",
        "Generated by `scripts/build_file_index.py`. Every listed path was checked to exist at generation time.",
        "Historical results and checkpoints are retained; simulation, ns-3, ngspice and hardware evidence are distinct.", ""]
    missing = []
    for heading, paths in GROUPS.items():
        lines.extend((f"## {heading}", "", "| Absolute path | Description |", "|---|---|"))
        count = 0
        for item in paths:
            resolved = files_for(item)
            if not resolved:
                missing.append(item)
                continue
            for path in resolved:
                try:
                    label = path.relative_to(ROOT).as_posix()
                except ValueError:
                    label = str(path)
                description = ("300-DPI scientific graph (PNG)" if path.suffix.lower() == ".png"
                    else "raw experiment data, training record, or log" if path.suffix.lower() in {".csv", ".json", ".jsonl", ".log"}
                    else "checkpoint/configuration/source/report/archive artifact")
                lines.append(f"| `{path}` | {description}: `{label}` |")
                count += 1
        if not count:
            lines.append("| _No files found_ | _See pending validation item_ |")
        lines.append("")
    if missing:
        lines.extend(("## Missing optional inputs", ""))
        lines.extend(f"- `{item}` was not present when the index was built." for item in missing)
        lines.append("")
    lines.extend(("## Reproduction and launch commands", "", "```bash",
        "cd ~/Documents/CNNP/PROJECT",
        "scripts/run-smoke-tests.sh                         # isolated live website controls + full tests",
        "scripts/run-tests.sh                               # complete automated suite",
        ".venv/bin/python scripts/verify_graph_standard.py  # enforce PNG-only 300-DPI graphs",
        ".venv/bin/python scripts/icu_long_reliability_study.py --duration-s 600 --config configs/hospital_v2_ris512_candidate.json --output outputs/final-research/icu-long-reliability",
        ".venv/bin/python scripts/icu_long_reliability_study.py --duration-s 600 --config configs/hospital_v2_selected.json --association-mode balanced --only-selected --heldout-seeds 2303 2304 2305 --output outputs/final-research/replication",
        ".venv/bin/python scripts/ns3_reflected_codebook_study.py --duration 8 --interval .05 --channels 3 --elements 512 --aperture-m 1.2 --legacy-code1 --objectives minimax --seeds 1603 1604 1605 --output outputs/final-research/ns3-ris512",
        ".venv/bin/python -m wardrl.hospital.rectenna_validation --rerun --output outputs/final-research/rectenna-repeat",
        ".venv/bin/python scripts/icu_incremental_figures.py",
        ".venv/bin/python scripts/build_model_parameters_report.py",
        ".venv/bin/python scripts/build_word_report.py",
        ".venv/bin/python scripts/build_final_scorecard.py",
        ".venv/bin/python -m wardrl.hospital.api --config configs/hospital_v2_selected.json",
        "scripts/start-websites.sh",
        "scripts/train-stabilized.sh                     # detached 500-update stabilized training",
        "scripts/resume-training.sh                      # recover an interrupted training job",
        "scripts/monitor-training.sh                     # inspect workflow progress",
        "ARCHIVE_NAME=hospital-ris-mahdrl-final-improvements-20261211-r5.zip scripts/build-final-zip.sh",
        ".venv/bin/python scripts/archive_historical_outputs.py # verified old-output archive before removal",
        "```", "", "Open deliverables:", "", "```bash",
        "xdg-open outputs/final-research/figures",
        "xdg-open outputs/guided-experiments-500/graphs",
        "xdg-open outputs/final-research/optimization-20261211",
        "xdg-open docs/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx",
        "xdg-open /home/ideapad/Documents/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx",
        "xdg-open outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip",
        "xdg-open /home/ideapad/Documents/Hospital_RIS_archives",
        "```", ""))
    (ROOT / "FILE_INDEX.md").write_text("\n".join(lines))
    if missing:
        print("index generated with absent entries:", ", ".join(missing))
    else:
        print("all configured file-index entries were found")


if __name__ == "__main__":
    main()
