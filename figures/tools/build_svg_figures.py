"""Build the SVG-only figure set of this project and delivery/FIGURE_INDEX.csv.

    python figures/tools/build_svg_figures.py <original-archive-root>

Final figures (figures/fig01-fig17):
  fig01-fig15  native vector SVG drawn by outputs/mahdrl-final-figures-20261226/make_figures.py from recorded data
               (copied as generated; the CSV next to each holds the plotted data)
  fig16-fig17  website screenshots: raster content inside an SVG wrapper (stated in the file and the index)
Historical graphs (figures/historical/<original folder>/<name>.svg), every unique research graph found in the archive:
  - an existing SVG is copied unchanged (native vector; the index notes any embedded raster elements)
  - a PDF figure is converted with pdftocairo -svg (vector paths, no rasterisation)
  - the three ns-3 summary graphs are regenerated as vector from their recorded JSON (plot code of plot_results.py)
  - anything else exists only as PNG/JPG: the original pixels are embedded unchanged in an SVG wrapper whose <title>/<desc>
    say it is raster content; it is NOT a vector graphic
Not research graphs, therefore not exported: ns-3 upstream documentation images, browser/document page screenshots,
rendered document pages, document previews and pytest temporary plots.
"""
import base64
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(sys.argv[1]).expanduser().resolve()
FIG = ROOT / "figures"
HIST = FIG / "historical"
PRUNE = {".venv", ".venv.broken-cachyos-20261222", ".project-python", ".git", "toolchains", "vendor", "final-packages", "dist", "__pycache__"}
EXTS = (".png", ".jpg", ".jpeg", ".svg", ".pdf")
SVGNS = "http://www.w3.org/2000/svg"

FINAL = [
    ("fig01_hospital_topology", "Hospital topology (11 wards, ICU with 2 RIS panels, 23 gateways, 55 chargers)", "configured coordinates, configs/mahdrl/hospital.json"),
    ("fig02_mahdrl_architecture", "Hybrid MAHDRL-DDM architecture: learned parts vs rule-based safeguards", "diagram drawn from wardrl/version4/mahdrl_ddm_v4.py"),
    ("fig03_training_reward", "Training reward, 5 algorithms x 3 seeds, 150 episodes", "outputs/mahdrl-5hz-final-20261225/trained/*/train-log.jsonl"),
    ("fig04_training_losses", "Actor, critic, DQN TD and QMIX mixer TD losses", "train-log.jsonl"),
    ("fig05_training_stability", "Gradient norms and Lagrange multipliers (MAHDRL-DDM)", "train-log.jsonl"),
    ("fig06_controller_comparison", "Nine controllers: mean return, 95% CI, paired differences, Holm p", "FINAL_VALIDATION_100801.json"),
    ("fig07_communication_30s", "Mean AoI, ICU peak AoI, ICU packet loss, retransmissions (30 s)", "episodes.csv"),
    ("fig08_communication_30s_300s", "ICU peak AoI, ICU PDR, all-patient PDR at 30 s and 300 s", "episodes.csv"),
    ("fig09_ris_gateway", "Gateway handovers, RIS switches, gateway-diversity ablation", "episodes.csv, ablation_99801_99830.json"),
    ("fig10_sinr_failover_trace", "SINR distributions, ICU SINR trace, gateway and RIS decisions (seed 100801)", "trace_mahdrl_s0_100801_30s.npz"),
    ("fig11_energy_harvesting", "Incident, harvested and consumed power per patient; net energy; battery drawdown", "trace npz files"),
    ("fig12_energy_neutrality_exposure", "Energy neutrality 30 s vs 300 s and modelled RF exposure", "episodes.csv"),
    ("fig13_robustness", "MAHDRL-DDM in 11 scenarios: return, ICU PDR and violations, neutrality", "FINAL_VALIDATION_100801.json"),
    ("fig14_ablation", "Historical ablation, 10 variants (seed 0, 99801-99830)", "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json"),
    ("fig15_independent_simulation_crosscheck", "Three independent BLE implementations: ns-3.44, C++17, Python", "earlier-stage cross-check results"),
    ("fig16_website_playback", "Website playback screenshot", "screenshot of http://127.0.0.1:8510"),
    ("fig17_website_validation_panel", "Website validation panel screenshot", "screenshot of http://127.0.0.1:8510"),
]
CONTEXT = [("outputs/final-research", "Earlier Wi-Fi stage (hierarchical PPO, ns-3): final research figures"),
           ("outputs/guided-experiments-10000", "Earlier Wi-Fi stage: original hierarchical PPO, 10,000-update training and evaluation"),
           ("outputs/guided-experiments-500", "Earlier Wi-Fi stage: original hierarchical PPO, 500-update run"),
           ("NS-3 Simulation", "Earlier Wi-Fi stage: ns-3.44 packet simulation"),
           ("outputs/professor-progress-doc-20261225", "Earlier progress-document diagrams and results (25 Dec 2026)"),
           ("outputs/v2-publication-figures-20261224", "Earlier dual-RIS Wi-Fi stage publication figures (24 Dec 2026)"),
           ("outputs/version4-20261225", "Final-system development figures (25 Dec 2026)"),
           ("outputs/mahdrl-final-gap0093-20261225", "Frozen final evaluation figures (seeds 100801-100830)"),
           ("outputs/mahdrl-", "Final-system development run")]


def nongraph(d, stem):
    p = f"{d}/{stem}"
    if d.startswith("outputs/environment-restoration") and "/source/" in p:
        return "ns-3 upstream documentation image (third-party)"
    if re.search(r"-page-\d+$|^page-\d+$", stem) or "/browser" in d:
        return "browser or document page screenshot"
    if "docx-render" in d or d == "docs" or d.startswith(("docs/", "figures", "archive", "delivery", "wardrl")):
        return "document, final figure or website asset (handled separately)"
    if stem.startswith("preview"):
        return "document preview image"
    if "/tests/project-tmp/" in p or "pytest" in p:
        return "pytest temporary plot"
    return None


def scan():
    groups = {}
    for dp, dns, fns in os.walk(SRC):
        dns[:] = [x for x in dns if x not in PRUNE]
        rel = os.path.relpath(dp, SRC)
        for f in fns:
            stem, ext = os.path.splitext(f)
            if ext.lower() in EXTS:
                groups.setdefault((rel, stem), {})[ext.lower()] = os.path.join(rel, f)
    return groups


def svg_ok(p):
    root = ET.parse(p).getroot()
    return root.tag in (f"{{{SVGNS}}}svg", "svg")


def has_raster(p):
    return "<image" in Path(p).read_text(errors="replace")


def wrap_raster(src, dst, title):
    from PIL import Image
    with Image.open(src) as im:
        w, h = im.size
    mime = "image/png" if src.suffix.lower() == ".png" else "image/jpeg"
    b64 = base64.b64encode(src.read_bytes()).decode()
    t = title.replace("&", "&amp;").replace("<", "&lt;")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="{SVGNS}" xmlns:xlink="http://www.w3.org/1999/xlink" '
                   f'width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n<title>{t}</title>\n'
                   f'<desc>RASTER CONTENT: the original {src.suffix[1:].upper()} ({w} x {h} px, sha256 {hashlib.sha256(src.read_bytes()).hexdigest()[:16]}) '
                   'is embedded unchanged. This file is an SVG wrapper, not a vector graphic.</desc>\n'
                   f'<image width="{w}" height="{h}" xlink:href="data:{mime};base64,{b64}"/>\n</svg>\n')


def regen_ns3(dst_dir):
    """Vector versions of NS-3 Simulation/graphs/{pdr,goodput,net-energy} from their recorded input (plot_results.py code)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    man = json.loads((ROOT / "NS-3 Simulation/graphs/plot-manifest.json").read_text())
    files = [ROOT / "NS-3 Simulation/results" / Path(x).name for x in man["inputs"]]
    rows = [(f.stem, json.loads(f.read_text())) for f in files]
    labels = [x[0] for x in rows]
    pdr = [100 * x[1]["pdr"] for x in rows]
    goodput = [x[1].get("goodput_bps", x[1].get("mean_goodput_bps", 0)) for x in rows]
    energy = [x[1].get("net_battery_energy_j", x[1].get("paired_python_energy_ledger", {}).get("net_battery_energy_j")) for x in rows]
    out = {}
    plt.rcParams["svg.hashsalt"] = "mahdrl"
    for name, values, ylabel, title in [("pdr", pdr, "Packet delivery ratio (%)", "Measured packet delivery ratio"),
                                        ("goodput", goodput, "Goodput (bit/s)", "Measured application goodput"),
                                        ("net-energy", [0 if v is None else v for v in energy], "Net battery energy over run (J)",
                                         "Python-model net battery energy (negative means discharge)")]:
        fig, ax = plt.subplots(figsize=(max(7, len(labels) * 1.1), 4.5))
        bars = ax.bar(labels, values, color="#167d91"); ax.set_ylabel(ylabel); ax.set_title(title)
        ax.tick_params(axis="x", rotation=25); ax.grid(axis="y", alpha=.25)
        for bar, v in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"{v:.3g}", ha="center", va="bottom", fontsize=8)
        fig.tight_layout(); dst_dir.mkdir(parents=True, exist_ok=True)
        p = dst_dir / f"{name}.svg"; fig.savefig(p, format="svg", bbox_inches="tight"); plt.close(fig)
        out[name] = (p, ", ".join(str(f.relative_to(ROOT)) for f in files))
    return out


def context(d):
    for pre, c in CONTEXT:
        if d.startswith(pre):
            return c + (f" ({d.split('/')[1]})" if pre == "outputs/mahdrl-" else "")
    return "Earlier research stage"


def data_near(d, stem, files):
    for ext in (".csv", ".json", ".json.gz"):
        if (SRC / d / (stem + ext)).exists():
            return f"{d}/{stem}{ext}"
    return f"recorded results in {d}/ (original archive)"


def main():
    if HIST.exists():
        shutil.rmtree(HIST)
    rows = []
    # final figures
    for stem, title, data in FINAL:
        dst = FIG / f"{stem}.svg"
        if stem in ("fig16_website_playback", "fig17_website_validation_panel"):
            wrap_raster(SRC / "figures" / f"{stem}.jpg", dst, title)
            kind, cmd = "raster screenshot in SVG wrapper", "figures/tools/build_svg_figures.py (wraps figures/" + stem + ".jpg of the original archive)"
        else:
            assert (FIG / f"{stem}.svg").exists(), stem
            kind = "native vector" + (" (contains embedded raster elements)" if has_raster(dst) else "")
            cmd = ".venv/bin/python outputs/mahdrl-final-figures-20261226/collect_figure_data.py; .venv/bin/python outputs/mahdrl-final-figures-20261226/make_figures.py"
        csvp = FIG / f"{stem}.csv"
        rows.append({"figure": stem, "title_or_name": title, "original_source": f"figures/{stem} (original archive)",
                     "experimental_context": "Final system, simulation; combined worst case unless stated; evaluation seeds 100801-100830",
                     "data_source": f"figures/{stem}.csv; {data}" if csvp.exists() else data, "svg": f"figures/{stem}.svg", "format": kind,
                     "generation_command": cmd, "verification": ""})
    # historical graphs
    groups = scan(); seen = {}; skipped = {}
    ns3 = regen_ns3(HIST / "NS-3 Simulation/graphs")
    for (d, stem), fs in sorted(groups.items()):
        why = nongraph(d, stem)
        if why:
            skipped[why] = skipped.get(why, 0) + 1
            continue
        rep = fs.get(".png") or fs.get(".jpg") or fs.get(".jpeg") or fs.get(".svg") or fs.get(".pdf")
        h = hashlib.sha256((SRC / rep).read_bytes()).hexdigest()
        if h in seen:
            skipped["exact duplicate of another graph"] = skipped.get("exact duplicate of another graph", 0) + 1
            continue
        seen[h] = rep
        dst = HIST / d / f"{stem}.svg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if d == "NS-3 Simulation/graphs" and stem in ns3:
            kind = "regenerated native vector"
            cmd = "figures/tools/build_svg_figures.py (plot code of NS-3 Simulation/scripts/plot_results.py, SVG output)"
            data = ns3[stem][1]
        elif ".svg" in fs:
            shutil.copy2(SRC / fs[".svg"], dst)
            kind = "native vector (copied)" + (" with embedded raster elements" if has_raster(dst) else "")
            cmd = f"copied from {fs['.svg']}"; data = data_near(d, stem, fs)
        elif ".pdf" in fs:
            subprocess.run(["pdftocairo", "-svg", "-f", "1", "-l", "1", str(SRC / fs[".pdf"]), str(dst)], check=True)
            kind = "vector converted from PDF (pdftocairo)" + (" with embedded raster elements" if has_raster(dst) else "")
            cmd = f"pdftocairo -svg {fs['.pdf']}"; data = data_near(d, stem, fs)
        else:
            wrap_raster(SRC / rep, dst, f"{stem} ({d})")
            kind = "raster content in SVG wrapper (no vector source or plotting data available here)"
            cmd = f"figures/tools/build_svg_figures.py (embeds {rep})"; data = data_near(d, stem, fs)
        rows.append({"figure": stem, "title_or_name": stem.replace("_", " "), "original_source": rep, "experimental_context": context(d),
                     "data_source": data, "svg": str(dst.relative_to(ROOT)), "format": kind, "generation_command": cmd, "verification": ""})
    # verify every SVG
    for r in rows:
        p = ROOT / r["svg"]
        try:
            ok = svg_ok(p)
            r["verification"] = "valid SVG XML" if ok else "INVALID: root is not <svg>"
        except ET.ParseError as e:
            r["verification"] = f"INVALID XML: {e}"
    with open(ROOT / "delivery/FIGURE_INDEX.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
    (ROOT / "figures/FIGURE_INDEX.csv").write_text((ROOT / "delivery/FIGURE_INDEX.csv").read_text())
    kinds = {}
    for r in rows:
        k = r["format"].split(" (")[0]
        kinds[k] = kinds.get(k, 0) + 1
    print(json.dumps({"svg_figures": len(rows), "final": len(FINAL), "historical": len(rows) - len(FINAL),
                      "invalid": sum(not r["verification"].startswith("valid") for r in rows), "by_format": kinds, "not_exported": skipped}, indent=1))


if __name__ == "__main__":
    main()
