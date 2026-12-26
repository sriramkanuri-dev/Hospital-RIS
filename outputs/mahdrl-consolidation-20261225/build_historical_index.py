"""Write MAHDRL_HISTORICAL_EVIDENCE_INDEX.md from historical_folder_digests.tsv."""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from build_inventory import stage_of  # noqa: E402

FINAL_NOTES = {
    "outputs/version4-20261225": "first physics-grounded BLE + dual-RIS hybrid study; original task-387 snapshot",
    "outputs/mahdrl-round1-20261225": "round 1 (2 chargers per ward), seeds 99101-99130",
    "outputs/mahdrl-round2-20261225": "round 2 (5 chargers per ward, ICNIRP-compliant layout), seeds 99201-99230",
    "outputs/mahdrl-final-20261225": "unified report build after round 2",
    "outputs/mahdrl-final-corr-20261225": "targeted correction, unseen seeds 99301-99330",
    "outputs/mahdrl-final-gate-20261225": "strict gate evaluation, seeds 99401-99430",
    "outputs/mahdrl-constrained-final-20261225": "constrained hybrid, 15 retraining runs, seeds 99501-99530",
    "outputs/mahdrl-precision-final-20261225": "precision validation, seeds 99601-99630",
    "outputs/mahdrl-system-audit-20261225": "system engineering audit (4 Hz), topology map, seeds 99701-99730",
    "outputs/mahdrl-5hz-final-20261225": "exact 5 Hz workload; **trained the final 15 checkpoints**; ablations and robustness, seeds 99801-99830",
    "outputs/mahdrl-final-5hz-optimization-20261225": "5 Hz optimisation study",
    "outputs/mahdrl-icu-aoi-final-20261225": "ICU AoI validation, seeds 100001-100030",
    "outputs/mahdrl-icu-aoi-gateway-correction-20261225": "third ICU gateway, seeds 100101-100130",
    "outputs/mahdrl-energy-neutrality-final-20261225": "energy-neutrality validation, seeds 100201-100230",
    "outputs/mahdrl-energy-300s-final-20261225": "300 s deficits, seeds 100301-100330",
    "outputs/mahdrl-issue03-approved-20261225": "remaining 300 s deficits, seeds 100401-100430",
    "outputs/mahdrl-issue04-final-20261225": "reward, hysteresis and sustained neutrality, seeds 100601-100630",
    "outputs/mahdrl-final-precision-20261225": "final precision correction, seeds 100701-100730; physical-bound diagnosis",
    "outputs/mahdrl-final-gap0093-20261225": "**canonical final evidence**: unseen seeds 100801-100830, 9 controllers, 300 s, 11 scenarios",
    "outputs/version3-20261225": "BLE + RF harvesting study; three-way ns-3 / C++17 / Python BLE cross-check",
    "outputs/v3-reference-policies-20261225": "evaluation-only fixed and random references for stage C",
    "outputs/guided-experiments-10000": "hierarchical PPO, 10,000 updates (`icu-110-candidate/best.pt`)",
    "outputs/guided-experiments-500": "hierarchical PPO, 4 arms x about 500 updates",
    "outputs/professor-progress-doc-20261225": "professor progress documents (stage C and earlier)",
}

rows = list(csv.DictReader(open(HERE / "historical_folder_digests.tsv"), delimiter="\t"))
lines = []
add = lines.append
add("# MAHDRL Historical Evidence Index")
add("")
add("MAHDRL has one active system (see `MAHDRL_UNIFIED_ARCHITECTURE.md`). Everything below is")
add("internal development history. It is kept unchanged and stays reproducible; none of it")
add("is a separate public version. Stage letters replace the earlier \"Version 1-4\" labels;")
add("file and folder names that contain those labels are left as they are because they are")
add("recorded evidence.")
add("")
add("## Development stages")
add("")
add("| Stage | Earlier label | What it contributed | Code | Configurations | Checkpoints | Main results | Reproduce |")
add("|---|---|---|---|---|---|---|---|")
add("| 0 | stage 1 ward simulator | single-ward wireless-powered monitoring simulator, rectenna and channel basics | `wardrl/*.py` (top level) | `configs/synthetic_v0*.yaml` | - | `runs/` | `wardrl` modules, tests |")
add("| A | Version 1 | 100- then 110-bed Wi-Fi hospital with one RIS per ward, hierarchical PPO controller, ns-3 3.44 packet validation, Issues 02-12, DQN/DDPG/QMIX baselines and a first DQN+DDPG+mixer variant | `wardrl/hospital/`, `wardrl/research/`, `NS-3 Simulation/` | `configs/hospital_*.json`, `configs/*.yaml` | `outputs/guided-experiments-10000/icu-110-candidate/best.pt` (10,000 updates), `outputs/guided-experiments-500/*/best.pt` (500 updates) | `outputs/guided-experiments-*`, `outputs/final-research/`, `outputs/issue*`, `outputs/task*`, `docs/ISSUE_*` | `scripts/reproduce_all_results.py` |")
add("| B | Version 2 | dual-RIS ICU, safety-constrained residual MAHDRL with coverage guard, 30-seed pre-registered statistics, RF energy-neutrality audit (FAIL for Wi-Fi) | `wardrl/hospital/residual_mahdrl.py`, `adaptive_coverage.py`, `dueling_dqn.py` | `configs/version2/` | `outputs/v2-*/trained/`, `outputs/version2-20261224/` | `VERSION_2_*.md`, `outputs/v2-final30-20261225/` | scripts in each `outputs/v2-*` folder |")
add("| C | Version 3 | switch to BLE 5.3 + bedside RF charging, lookup-table RIS, firmware builds, three-way BLE cross-check | `wardrl/version3/`, `hardware/version3/` | `configs/version3/` | `outputs/version3-20261225/` | `VERSION_3_*.md` | scripts in `outputs/version3-20261225/` |")
add("| D (final) | Version 4 | physical dual-RIS 2.4 GHz channel, BLE link layer, independent energy ledger, genuine hybrid MAHDRL-DDM, 5 chargers per ward, 3 ICU gateways, exact 5 Hz ICU traffic | `wardrl/version4/` (exposed as `wardrl.mahdrl`) | `configs/version4/hospital_v4_5charger.json` (canonical copy `configs/mahdrl/hospital.json`) | `outputs/mahdrl-5hz-final-20261225/trained/` | `outputs/mahdrl-final-gap0093-20261225/` | `scripts/mahdrl evaluate` |")
add("")
add("## Checksums")
add("")
add("* Every project file was hashed before consolidation: `outputs/mahdrl-consolidation-20261225/pre_consolidation_SHA256SUMS` (36,527 files; Python environments, `.git` and the 7.6 GB toolchain folder excluded).")
add("* Per-file hashes before and after, with classification: `MAHDRL_FILE_INVENTORY.csv`.")
add("* Folders that carry their own `SHA256SUMS` keep them; the table marks them. Two of them already had mismatches before consolidation (see `MAHDRL_CONSOLIDATION_REPORT.md`).")
add("* `manifest SHA-256` below is the SHA-256 of that folder's lines in the pre-consolidation manifest; recompute it with `outputs/mahdrl-consolidation-20261225/build_historical_index.py`.")
add("")
add("## Folders")
add("")
add("| Folder | Stage | Files | Size (MB) | .pt files | Own SHA256SUMS | Manifest SHA-256 | Notes |")
add("|---|---|---:|---:|---:|---|---|---|")
for r in rows:
    f = r["folder"]
    st = "final" if f.startswith(("outputs/mahdrl-", "outputs/version4")) else stage_of(f + "/").split(":")[0].replace("internal ", "")
    add(f"| `{f}` | {st} | {r['files']} | {int(r['bytes']) / 1e6:.1f} | {r['pt_files']} | {'yes' if r['has_SHA256SUMS'] == 'True' else ''} | `{r['manifest_sha256'][:16]}...` | {FINAL_NOTES.get(f, '')} |")
add("")
add("Full manifest digests: `outputs/mahdrl-consolidation-20261225/historical_folder_digests.tsv`.")
add("")
(ROOT / "MAHDRL_HISTORICAL_EVIDENCE_INDEX.md").write_text("\n".join(lines))
print(len(rows))
