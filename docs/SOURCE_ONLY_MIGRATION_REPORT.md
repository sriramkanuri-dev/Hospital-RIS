# Source-only GitHub migration report

Date: 2026-12-22. Platform: Arch Linux (Omarchy; CachyOS for the migrated laptop). All research results, training,
ns-3 simulations and the recorded test suites were produced on Arch Linux.

| Item | Value |
|---|---|
| GitHub repository | https://github.com/sriramkanuri-dev/Hospital-RIS |
| Branch | `source-only-migration` (https://github.com/sriramkanuri-dev/Hospital-RIS/tree/source-only-migration) |
| Commit | `8746f8c4dd6ca18239ca378cc36f496406200e62` (source), followed by a report/platform update commit |
| Parent | `ffb01b52` (GitHub `main`, unchanged) |
| Export repository | `C:\Users\srira\Documents\Hospital-RIS-source-only.git` (bare, outside the project) |
| Audit evidence | `C:\Users\srira\Documents\Hospital-RIS-migration-audit\` |

## 1. Operations performed

1. **Stopped the previous upload.** The running `git push -u origin gitea-migration` was stopped. That
   covered the git, git-remote-https and git-lfs pre-push processes and the hook shell, by process id.
   Nothing else was stopped: no Python, training or simulation process, and not the parent `cmd.exe`.
   `git ls-remote origin` afterwards showed only `main = ffb01b52`. The oversized branch never reached GitHub.
   Some LFS objects may have been uploaded as unreferenced storage before the stop. They cannot be listed
   without the GitHub API (no `gh` CLI here) and are not referenced by any branch.
2. **Recorded protected-evidence hashes.** SHA-256 was taken of every file under `CNNP/` before the work began
   (`sha256_before.tsv`: 63,043 files, 4,644,721,873 bytes, 869 symlinks recorded as links), and of all local
   Git refs (`git_refs_before.txt`).
3. **Audited the project.** This covered tracked, staged and ignored files, LFS (2.3 GB in `.git/lfs` for
   `gitea-migration`), remotes and branches, secrets, and imports versus files actually present.
4. **Restored missing reproduction dependencies.** The earlier storage cleanup (`docs/storage-audit/`,
   2026-12-22) had deleted 34 source-side files it classed as duplicates, and had gzipped the rectenna input
   table that the code reads uncompressed. 28 files were restored, additively, from copies whose SHA-256
   matched the cleanup manifests (`restored_files.json`). Six object files and `commands.json` build artifacts
   cannot be recovered; a rebuild regenerates them.
5. **Rewrote `.gitignore`.** The rules are directory-specific: `outputs/**` is excluded but sources, command
   records, input configs and reference checkpoints are re-included. Also excluded are
   `NS-3 Simulation/{results,graphs,build,vendor}` (except the patch and checksums), `runs/`,
   `reproduction-outputs/`, Python environments, caches, credentials, build products and logs. A new
   `MAHDRL Training/.gitignore` excludes `evidence/`, `graphs/`, `logs/`, `diagnostics/` and generated reports.
6. **Replaced the vendored ns-3.44 (84 MB, upstream code) with a patch.** The patch is
   `NS-3 Simulation/vendor/patches/ns-3.44-hospital.patch`, with checksums in `vendor/ns-3.44.sha256`. Build
   with `NS-3 Simulation/scripts/setup_ns3_vendor.sh`. Applying the patch to the upstream tarball reproduces the
   vendored `ap-wifi-mac.cc` and `mpdu-aggregator.cc` byte for byte, checked with `cmp`.
7. **Added reproduction tooling.** All of it reuses existing project entry points:
   - `scripts/reproduction_catalog.py`
   - `scripts/reproduce_all_results.py`
   - `scripts/generate_all_graphs.py`
   - `scripts/verify_environment.py`
   - `scripts/setup_linux.sh`
   - `scripts/build_reproducibility_docs.py`
8. **Wrote the four DOCX guides** (section 5).
9. **Built the export in an isolated bare repository.** The project's own `.gitignore` acted as the filter, and
   `MAHDRL Training/` was added from the sibling folder. The export was committed on top of GitHub's `ffb01b52`
   and pushed **only** to GitHub `source-only-migration`, without force. Nothing was pushed to Gitea, and GitHub
   `main` was not changed.

## 2. Included and excluded content

| Measure | Value |
|---|---|
| Original project (`CNNP/PROJECT`) | 62,967 files, 4.32 GiB, of which `.venv` 1.64 GiB, `.project-python` 0.08 GiB |
| Original project without Python environments | 19,285 files, 2.59 GiB |
| Original `MAHDRL Training/` | 74 files, 3.4 MiB |
| Local oversized commit `4fc12e6f` | 13,740 files; 2.3 GB LFS + 460 MiB pack (**not uploaded**) |
| Source-only commit | 1,069 files, 27.0 MiB (uncompressed blobs) |
| Push size (compressed pack) | 16.7 MiB (verified with a fresh clone: `size-pack: 16.72 MiB`) |
| Git LFS | not used; no LFS pointers or objects in the pushed history |

The original project held 19,285 files outside the Python environments. About 18,250 of them are excluded
from Git (generated data, figures, logs, traces, archives, builds, vendor source); all of them remain on the laptop.

**Largest included files:** the research DOCX reports:
- `docs/FINAL_RESEARCH_REPORT.docx` (3.7 MiB)
- `docs/Hospital_RIS_MAHDRL_Results_Explained.docx` (3.2 MiB)
- `docs/Hospital_RIS_ICU_Final_Report.docx` (2.6 MiB)
- `docs/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx` (2.1 MiB)
- `NS-3 Simulation/NS3_Simulation_Complete_User_Guide.docx` (1.4 MiB)

The largest checkpoint is 0.16 MiB.

**Included composition:** 410 `.py`, 285 `.json` (input configs and `*.command.json` records), 106 `.sh`,
49 `.cc`, 36 `.patch`, 23 `.diff`, 28 `.pt` reference checkpoints (3.7 MiB), 12 `.docx`, and 1 input CSV.

**Essential input datasets and models committed:**
- `wardrl/hospital/data/rectenna-5p8ghz.csv`: rectenna efficiency table, restored uncompressed.
- `validation/rectenna.cir`: ngspice netlist.
- `configs/*.json`: hospital layouts, including `hospital_v2.json`, `hospital_v2_selected.json` and the
  historical 100-bed configuration.
- `NS-3 Simulation/config/*.json`.
- `MAHDRL Training/configs/*.json`.
- `outputs/**/config/*.json`: candidate configurations used by the ICU, Task 8 and Task 9 commands, including
  `hospital_v2_dynamic_50j_rxfloor.json` and `hospital_v2_candidate_50j_rxfloor.json`.
- Reference checkpoints loaded by evaluations and tests: every `best.pt` under `outputs/`,
  `outputs/final-research/checkpoints/*.pt`, the 500-update and ICU-candidate `latest.pt`, and
  `run-metadata.json`.
- `requirements.lock.txt`, plus `requirements.lock.historical-cu124.txt` for reference.

**Excluded output directories** (kept on the laptop):
- generated data in `outputs/final-research/**`, `outputs/guided-experiments-500/**` and
  `outputs/guided-experiments-10000/**`: JSON/JSONL/CSV results, `.gz` traces, PNG figures, logs and tables
- `NS-3 Simulation/results/`, `graphs/` and `build/`, and `vendor/ns-3.44*` (upstream source and its build)
- `runs/` (this also holds the private ntfy subscription URL)
- `reproduction-outputs/`
- `MAHDRL Training/{evidence,graphs,logs,diagnostics}/`
- `docs/storage-audit/*.csv` and `*.json`
- `.venv/`, `.project-python/`, `.uv-cache/`, `__pycache__/`

**Secrets audit.** A scan of the staged content found no tokens, keys, passwords, ntfy topic URLs or personal
email addresses. The only email addresses are upstream ns-3 author headers in GPL source files.
`wardrl/hospital/notify.py` generates a random topic at run time; the real one lives in the excluded `runs/`.

## 3. Test and validation results

Recorded Arch Linux suites (2026-12-20): **218 project tests passed, 113 ns-3 tests passed**.
The migration-day checks below are lightweight checks of the exported tree only (run on the copy of the
project on the current laptop, without a compiler or ns-3 build); full validation is the Arch Linux run above.

| Check | Result |
|---|---|
| Python syntax of all 410 committed `.py` files (`ast.parse`) | 0 errors |
| `bash -n` on `setup_linux.sh`, `setup_ns3_vendor.sh`, `build_ns3.sh` | OK |
| Clean checkout of the export | locked versions install (torch 2.7.1+cpu), no drift |
| `verify_environment.py` | PASS with warnings: no g++, cmake, tmux or ns-3 binary on the check host |
| `setup_ns3_vendor.sh --dry-run` | OK; recognises the patched tree; warns that cmake/g++ are missing |
| Patch reproduces the vendored sources (`cmp`) | identical |
| Project tests (`pytest tests`, full, check host) | 218 collected: 214 passed, 2 skipped (need generated artifacts), 2 need Unix `fcntl` (Arch Linux only; all 218 pass on Arch Linux) |
| NS-3 Simulation tests | Arch Linux only (`resource`, ns-3 build); 113 passed on Arch Linux 2026-12-20 |
| MAHDRL Training tests | Arch Linux only (`resource`) |
| Runner refuses protected output folders (`outputs/…`, `NS-3 Simulation/results`) | verified (exit 2, REFUSED) |
| Dry run and `--list` of all 34 catalogued experiments | OK |
| Smoke reproduction (`--mode smoke`, clean checkout) | 30 selected: 16 PASS (energy, rectenna, battery, ablation, channel, sampling, placement, spectrum, final evaluation, ICU reliability/handover/event-driven/failure, infrastructure power, ns-3 Python mode, project-test subset); 11 blocked by Linux-only binaries or no smoke variant; 2 skipped (write only into `outputs/`); 1 Arch-Linux-only suite (NS-3 tests, `resource`) |

**Not re-run during the migration:** ns-3 build and packet simulations, training campaigns and full-length
experiments (these run on Arch Linux via `scripts/setup_linux.sh --with-ns3` and `reproduce_all_results.py`).

## 4. Reproduction instructions

```bash
git clone --branch source-only-migration https://github.com/sriramkanuri-dev/Hospital-RIS.git
cd Hospital-RIS
scripts/setup_linux.sh --with-ns3
.venv/bin/python scripts/verify_environment.py
.venv/bin/python scripts/reproduce_all_results.py --list
.venv/bin/python scripts/reproduce_all_results.py --mode smoke --output-dir reproduction-outputs/smoke
.venv/bin/python scripts/reproduce_all_results.py --mode full --group tests energy network ris --output-dir reproduction-outputs/run1
```

## 5. Documentation

| Path | Content |
|---|---|
| `docs/COMPLETE_PROJECT_SETUP_GUIDE.docx` | Overview, architecture, requirements, Arch Linux setup, ns-3 build, troubleshooting |
| `docs/COMPLETE_RESULTS_REPRODUCTION_GUIDE.docx` | 34 experiments, each with purpose, inputs, seeds, commands, outputs, expected values, limitations; Tasks 9 and 10; graphs; statistics; acceptance |
| `docs/LINUX_MIGRATION_AND_EXECUTION_GUIDE.docx` | CachyOS on Ryzen 7 with 16 GB: packages, environment, ns-3, tmux, overnight runs, resume, storage |
| `docs/RESEARCH_RESULTS_INDEX.docx` | 34 laptop result folders: generator, configuration, seeds, metric, command, status, dependencies |

Regenerate them with `python scripts/build_reproducibility_docs.py`.

## 6. Remaining technical issues

- **Task 10 is incomplete.** It is modeled only. No packet-level ns-3 validation exists, and the dual-STA
  transport is not implemented.
- **Task 9 failed its target.** The best arm reached ICU maxima of 950–1102 ms, against a target of < 500 ms.
- **Open research targets.** The project status table still lists as FAIL: dynamic ICU maximum AoI, MAHDRL
  superiority and RF energy neutrality.
- **No DQN, DDPG or QMIX.** They are not implemented, and the guides say so. The learning method is
  hierarchical PPO (MAHDRL) with a centralized critic.
- **Arch Linux required.** `wardrl.hospital.train`, `wardrl.hospital.experiments`,
  `hospital_ns3.persistent_hospital` and `mahdrl_training.trainer` use Linux-only `fcntl`/`resource`.
- **Upstream tarball hash may change.** GitLab regenerates archives. If the recorded hash changes,
  `setup_ns3_vendor.sh` falls back to per-file upstream hashes.
- **Byte-identical persistent ns-3 traces need the same binary.** The recorded binary SHA-256 values depend on
  the toolchain.
- **Some original scripts write straight into `outputs/`.** These include `run-final-research.sh`,
  `run_factor.py`, `calibrate.py` (overwrites its input table) and the plotting scripts. Use the reproduction
  runner, or run them only in a clean clone.
- **Unrecoverable build intermediates.** Six `.o` and `commands.json` files cannot be restored; rebuilding
  regenerates them.
- **Wrong statement in an older document.** `docs/storage-audit/LINUX_MIGRATION.md` calls `.venv` Windows-only.
  It is actually the original Arch Linux environment. See `HANDOVER.md`.
- **Possible orphaned LFS objects.** The interrupted push may have left orphaned objects in GitHub LFS storage.
  The GitHub web settings can check or purge them.

## 7. Data preservation verification

SHA-256 of every file under `CNNP/`, before vs after (`hash_comparison.json` in the audit folder):

| Check | Result |
|---|---|
| Files removed | **0** |
| Protected files changed/removed (`outputs/`, `.venv/`, `.project-python/`, NS-3 results/graphs/build, `runs/`, MAHDRL evidence/graphs/logs) | **0** |
| `.venv` / `.project-python` entries | 40,305 / 4,175 before and after, all hashes identical |
| Changed files | 4, all intended: `.gitignore`, `README.md`, `HANDOVER.md`, `FILE_INDEX.md` |
| Added files | 28 restored dependencies + migration scripts/docs/patch |
| Local Git refs (8) | identical to the snapshot; `gitea-migration` still at `4fc12e6f` |
| Gitea | nothing pushed |
| GitHub `main` | unchanged at `ffb01b52` |
| Oversized commit `4fc12e6f` in pushed history | absent (`git rev-list` check) |
