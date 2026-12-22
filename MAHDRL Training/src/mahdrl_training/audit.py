"""Audit register and measured facts used by the three reports.

Nothing here invents a result.  Every number is recomputed from a preserved
file in the research repository, from the original defect evidence, or from
this package's own controlled inference check.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path

from . import project_root

FINDINGS = [
    {
        "id": "A1",
        "title": "The RIS geometry prior saturates the code action",
        "severity": "High",
        "status": "corrected",
        "summary": (
            "The prior is added to the code logits at full scale ([-6, 0] nats). On the 17-code "
            "codebook it exceeds every learned logit difference, so the controller always chooses the "
            "geometry-selected code. The preserved action-sensitivity evidence shows code 7 in all 12 "
            "perturbed states, with and without the prior."),
        "evidence": [
            "NS-3 Simulation/results/claude-final-smoke-tests/logs/mahdrl-action-sensitivity.txt",
            "NS-3 Simulation/results/claude-final-smoke-tests/logs/controller-comparison-analysis.txt",
        ],
        "correction": (
            "GuidedPolicy turns the prior into a state-independent bias of at most 0.1 nats on the code "
            "head. The historical additive mode remains available and reproduces the parent decision "
            "exactly."),
        "verification": (
            "Same-weights test: additive mode matches the parent action bit for bit. Decision-rule test "
            "at the measured 0.077-nat state movement: additive prior yields 2 winning codes, the "
            "0.1-nat bias yields 6. The preserved checkpoint itself stays at 1 code under both rules, so "
            "retraining is required."),
    },
    {
        "id": "A2",
        "title": "One fixed seed selects every best checkpoint",
        "severity": "High",
        "status": "corrected",
        "summary": (
            "Every episode validates on the same seed (base + 1,000,000), and best.pt is the minimum over "
            "hundreds of noisy single-episode evaluations. In the preserved 500-episode run the selected "
            "minimum (0.610 s at episode 72) is an outlier: the median is 1.112 s, the training and "
            "validation series correlate at r=0.15, and the final 10 evaluations are identical. The "
            "selection is a winner's curse, not evidence of a better policy."),
        "evidence": ["outputs/guided-experiments-500/curriculum/metrics.jsonl"],
        "correction": (
            "Three held-out seeds (9401-9403), a rotating per-episode probe for monitoring and a full "
            "three-seed sweep every 50 episodes. best.pt is chosen on the three-seed mean."),
        "verification": "Campaign validation refuses any seed that overlaps the 10,000 training seeds.",
    },
    {
        "id": "A3",
        "title": "Episodes and PPO updates share one counter",
        "severity": "Medium",
        "status": "corrected",
        "summary": (
            "`--updates` is simultaneously the episode count, the PPO update count and `total_updates`. "
            "A request for 10,000 episodes is indistinguishable from 10,000 PPO epochs or 10,000 "
            "environment steps in the logs."),
        "evidence": ["wardrl/hospital/train.py"],
        "correction": "`--episodes`; every row carries episode, ppo_updates and environment_steps; one episode is one bounded rollout and one PPO update.",
        "verification": "The campaign file pins 10,000 episodes and 320,000 environment steps.",
    },
    {
        "id": "A4",
        "title": "No convergence, plateau or divergence record",
        "severity": "Medium",
        "status": "corrected",
        "summary": (
            "The trainer only guards against a non-finite loss. A flat or worsening validation tail is "
            "invisible, and a 6-8 hour run can finish without anyone noticing that the policy stopped "
            "changing."),
        "evidence": ["outputs/guided-experiments-500/curriculum/metrics.jsonl"],
        "correction": "monitor.json with a 50-episode window, least-squares slope, best-gap, plateau and divergence flags, plus one ntfy alert per transition.",
        "verification": "Monitor unit tests cover learning, plateau, divergence and non-finite input.",
    },
    {
        "id": "A5",
        "title": "A memory-budget stop looks like a completed run",
        "severity": "Medium",
        "status": "corrected",
        "summary": (
            "When peak RSS exceeds the budget the trainer saves the checkpoint and breaks the loop, "
            "leaving metrics that end at an arbitrary episode and no terminal status."),
        "evidence": ["wardrl/hospital/train.py"],
        "correction": "STATUS.json state `stopped_memory`, exit code 3 and a notification; completion requires reaching the target.",
        "verification": "finish_status is unit-tested for a memory stop; completion still requires the target episode.",
    },
    {
        "id": "A6",
        "title": "Run telemetry is a single JSONL file",
        "severity": "Medium",
        "status": "corrected",
        "summary": (
            "There is no per-episode CSV, no separate validation log, no final SHA-256 manifest and no "
            "status marker. Producing a report from a run requires ad-hoc parsing and cannot prove which "
            "files were used."),
        "evidence": ["outputs/guided-experiments-500/curriculum/"],
        "correction": "metrics.jsonl, episodes.csv, validation/validation.jsonl, protocol.json, STATUS.json, monitor.json and MANIFEST.json are written by the trainer.",
        "verification": "Manifest hashing is unit-tested; metrics and validation rows are appended and fsynced at each episode boundary, and the dry-run reports zero checkpoints written.",
    },
    {
        "id": "A7",
        "title": "Notifications only fire on failure",
        "severity": "Low",
        "status": "corrected",
        "summary": "The trainer enqueues a message in its exception handler and nowhere else.",
        "evidence": ["wardrl/hospital/train.py"],
        "correction": "Start, 1/5/10/25/50/75/90 %, completion, signal stop, memory stop and divergence use idempotent ntfy keys.",
        "verification": "Keys are deterministic and the notifier is disabled with --no-notify.",
    },
    {
        "id": "A8",
        "title": "Resume validation mixes runtime and model configuration",
        "severity": "Low",
        "status": "corrected",
        "summary": (
            "The config hash includes the target update count and the re-exported hospital, and a "
            "corrupt latest.pt silently falls back to an older archive. A changed target can be "
            "accepted without saying so."),
        "evidence": ["wardrl/hospital/train.py"],
        "correction": "A model hash covers only the learned function and environment; resume records its source, requires an explicit --allow-target-change, and refuses a mismatch with an actionable message.",
        "verification": "Unit tests cover mismatch refusal and same-config resume.",
    },
    {
        "id": "A9",
        "title": "The energy terms in reward and observation are inert",
        "severity": "Medium",
        "status": "unresolved",
        "summary": (
            "The preserved run reports a mean stored energy of 3.4e-14 J per patient-interval "
            "(median 3.3e-14 J). Over the same 0.25 s interval, idle draw alone is 1.0e-4 J and one "
            "transmission is 3.0e-4 J, so the harvested path is about ten orders of magnitude below "
            "consumption; battery depletion reaches 100 % of patients. The +0.02 harvesting term, the "
            "progress term and the log-scaled stored-energy features are therefore effectively zero. "
            "10,000 episodes cannot learn an energy trade-off that the physical model does not expose; "
            "rescaling the features would manufacture sensitivity."),
        "evidence": [
            "outputs/guided-experiments-500/curriculum/metrics.jsonl",
            "docs/KNOWN_LIMITATIONS.md",
        ],
        "correction": (
            "None, deliberately. The package reports harvested energy, net battery and depletion "
            "separately and claims no energy-neutral result. RF neutrality needs a hardware or "
            "placement change, not a reward weight."),
        "verification": "The readiness report states the measured ratio and forbids an energy claim.",
    },
    {
        "id": "A10",
        "title": "One training seed is one sample",
        "severity": "Medium",
        "status": "unresolved",
        "summary": (
            "A 10,000-episode run is a long single trajectory, not replication. The preserved "
            "single-seed validation alone ranges from 0.61 s to 3.63 s across episodes, so run-to-run "
            "variation is large relative to the differences usually claimed; one run cannot establish "
            "superiority over the heuristic."),
        "evidence": ["docs/KNOWN_LIMITATIONS.md"],
        "correction": "The guide specifies three independent training seeds for a confirmatory claim; the first 10,000-episode run is explicitly exploratory.",
        "verification": "The readiness report labels n=1 as exploratory.",
    },
    {
        "id": "A11",
        "title": "No baseline is evaluated at the same budget",
        "severity": "Low",
        "status": "unresolved",
        "summary": (
            "The preserved comparison uses a 500-episode checkpoint and a fair heuristic tuned "
            "separately. A 10,000-episode policy must be compared on identical held-out seeds and "
            "identical scenario settings before any ranking is claimed."),
        "evidence": ["outputs/guided-experiments-500/summary.json"],
        "correction": "The validation command and report template require the same seeds for every arm; the current package does not run the baseline itself.",
        "verification": "The guide gives the exact baseline command and the seeds to reuse.",
    },
    {
        "id": "A12",
        "title": "The persistent ns-3 comparison applies only part of the policy",
        "severity": "High",
        "status": "unresolved",
        "summary": (
            "The persistent runner applies the learned RIS code, charging duty and sampling interval, "
            "but ignores patient weights, patient count limits and AP cardinality. The reported "
            "'MAHDRL equals fixed' comparison therefore tests a reduced policy, and the flat code "
            "action makes the two controllers identical by construction."),
        "evidence": ["NS-3 Simulation/src/hospital_ns3/persistent_hospital.py"],
        "correction": (
            "None in this training package. The evaluation adapter needs the remaining action heads "
            "before the comparison can be called a controller comparison."),
        "verification": "The issues report marks the ns-3 comparison as incomplete, not as evidence that MAHDRL is equivalent to fixed.",
    },
    {
        "id": "A13",
        "title": "Two evaluation loaders drop the joint-control flag",
        "severity": "Medium",
        "status": "unresolved",
        "summary": (
            "benchmark.py and the ns-3 runner build HierarchicalPolicy from packet_options alone and "
            "never pass joint_control, so a joint checkpoint cannot load through those entry points "
            "and the architecture silently defaults. final_evaluation.py, closed_loop.py and "
            "icu_evaluate.py pass the flag correctly."),
        "evidence": [
            "wardrl/hospital/benchmark.py",
            "NS-3 Simulation/src/hospital_ns3/runner.py",
            "wardrl/hospital/final_evaluation.py",
        ],
        "correction": (
            "The package trainer and validation use a config-aware loader and refuse an architecture "
            "mismatch. No joint checkpoint was evaluated through the broken entry points."),
        "verification": (
            "A loader test that loads a joint checkpoint through each entry point would expose the "
            "missing flag; the package does not edit repository code."),
    },
    {
        "id": "A14",
        "title": "ns-3 inference still observes and associates differently from training",
        "severity": "High",
        "status": "unresolved",
        "summary": (
            "The D5/D14 corrections removed corruption but not the mismatch. The persistent mapper "
            "hardcodes the active-AP fraction to 1.0, uses the static maximum gain instead of the "
            "selected AP's instantaneous gain, and reports MAC queue and tick-level loss where "
            "training reports the live queue and cumulative loss. ns-3 association ignores the ICU "
            "primary/redundant rule, and learned association actions are not applied. The epoch mapper "
            "uses cumulative mean AoI and PDR instead. A checkpoint is therefore evaluated on a "
            "different observation and association model."),
        "evidence": [
            "NS-3 Simulation/src/hospital_ns3/persistent_hospital.py",
            "NS-3 Simulation/src/hospital_ns3/ns3_adapter.py",
            "NS-3 Simulation/src/hospital_ns3/closed_loop.py",
        ],
        "correction": (
            "None. Package validation stays in the Python simulator, where the observation matches "
            "training. The issues report forbids calling the ns-3 result a native deployment of the "
            "policy."),
        "verification": (
            "A feature-by-feature equivalence test on one shared state is required. The existing D14 "
            "test checks AP scaling, nonzero RF and prior presence only."),
    },
    {
        "id": "A15",
        "title": "Charger power is a duty cycle in ns-3 but conducted power in Python",
        "severity": "Medium",
        "status": "unresolved",
        "summary": (
            "Python computes incident RF at max_charging_w times the action fraction and evaluates "
            "the nonlinear rectenna at that power. The persistent and epoch ledgers compute incident "
            "RF at max_charging_w regardless of the fraction, then multiply stored energy by the "
            "fraction as a time duty. The two agree only for a linear rectifier; the calibrated "
            "table-based rectenna is thresholded, so partial-duty ns-3 harvest is overstated and the "
            "RF observation ignores the action."),
        "evidence": [
            "wardrl/hospital/sim.py",
            "NS-3 Simulation/src/hospital_ns3/persistent_hospital.py",
            "NS-3 Simulation/src/hospital_ns3/closed_loop.py",
        ],
        "correction": (
            "None. No energy claim is made from partial-duty ns-3 harvest; the package reports the "
            "Python physical limit and the measured ns-3 stored energy as separate evidence."),
        "verification": (
            "A fraction-equivalence test at 0.25, 0.6 and 1.0 against the rectenna table would "
            "quantify the gap; it does not exist yet."),
    },
    {
        "id": "A16",
        "title": "The ARP watchdog has no regression test",
        "severity": "Low",
        "status": "unresolved",
        "summary": (
            "The watchdog's trigger and recovery are shown by one seed-9203 experiment, where it "
            "changes 0 of 480 deliveries into 468 of 480. No test asserts the trigger count, the "
            "reset after delivery, or behaviour with disabled sensors, so a refactor could disable "
            "the only recovery path for that failure without failing the suite."),
        "evidence": [
            "NS-3 Simulation/src/hospital_ns3/persistent_hospital.py",
            "NS-3 Simulation/src/cpp/hospital-ns3.cc",
            "NS-3 Simulation/results/claude-final-smoke-tests/runs/arp-diagnosis/",
        ],
        "correction": (
            "None. The package cites the experiment as a single failure case, not as tested "
            "reliability, and does not claim the watchdog is regression-protected."),
        "verification": (
            "A deterministic replay of seed 9203 asserting the trigger, the reassociation and the "
            "recovered delivery count would close this gap."),
    },
]


def _read_metrics(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def measurements() -> dict:
    root = project_root()
    metrics_path = root / "outputs" / "guided-experiments-500" / "curriculum" / "metrics.jsonl"
    rows = _read_metrics(metrics_path)
    evaluations = [float(row["evaluation_aoi_s"]) for row in rows]
    best_index = min(range(len(evaluations)), key=lambda index: evaluations[index])
    training = [float(row["weighted_aoi_s"]) for row in rows]
    last = rows[-1]
    sensitivity_path = (root / "NS-3 Simulation" / "results" / "claude-final-smoke-tests" /
                        "logs" / "mahdrl-action-sensitivity.txt")
    sensitivity_rows = [line for line in sensitivity_path.read_text().splitlines() if line.strip()]
    codes = []
    for line in sensitivity_rows:
        match = re.search(r"\[\((\d+),", line)
        if match:
            codes.append(int(match.group(1)))
    return {
        "reference_run": {
            "campaign": "outputs/guided-experiments-500/curriculum",
            "episodes": len(rows),
            "elapsed_s": float(last["elapsed_s"]),
            "seconds_per_episode": float(last["elapsed_s"]) / len(rows),
            "best_validation_aoi_s": evaluations[best_index],
            "best_episode": int(rows[best_index]["episode"]),
            "median_validation_aoi_s": statistics.median(evaluations),
            "mean_validation_aoi_s": statistics.mean(evaluations),
            "max_validation_aoi_s": max(evaluations),
            "distinct_validation_values": len(set(round(value, 9) for value in evaluations)),
            "training_validation_correlation": statistics.correlation(training, evaluations),
            "identical_final_evaluations": len({round(value, 9) for value in evaluations[-10:]}) == 1,
            "final_validation_aoi_s": evaluations[-1],
            "final_pdr": float(last["pdr"]),
            "final_deadline_violations": float(last["deadline_violations"]),
            "mean_harvested_j": float(last["mean_harvested_j"]),
            "battery_depletion_rate": float(last["battery_depletion_rate"]),
        },
        "sensitivity_before": {
            "states": len(codes),
            "distinct_codes": len(set(codes)),
            "codes": codes,
            "file": str(sensitivity_path.relative_to(root)),
        },
        "campaign": {
            "episodes": 10000,
            "horizon": 32,
            "environment_steps": 320000,
            "validation_seeds": [9401, 9402, 9403],
            "validation_sweeps": 201,
            "projected_hours": float(last["elapsed_s"]) / len(rows) * 10000 / 3600,
        },
    }


def write(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    data = measurements()
    root = project_root()
    missing = [entry for finding in FINDINGS for entry in finding["evidence"] if not (root / entry).exists()]
    data["missing_evidence"] = missing
    (output / "findings.json").write_text(json.dumps(FINDINGS, indent=2) + "\n")
    (output / "measurements.json").write_text(json.dumps(data, indent=2) + "\n")
    lines = ["# Audit register", "",
             "| ID | Severity | Status | Finding |", "| --- | --- | --- | --- |"]
    for finding in FINDINGS:
        lines.append(f"| {finding['id']} | {finding['severity']} | {finding['status']} | {finding['title']} |")
    lines += ["", "## Measured facts", ""]
    reference = data["reference_run"]
    lines += [
        f"- Preserved run: {reference['episodes']} episodes in {reference['elapsed_s']:.1f} s "
        f"({reference['seconds_per_episode']:.3f} s/episode).",
        f"- Single-seed validation: best {reference['best_validation_aoi_s']:.3f} s at episode "
        f"{reference['best_episode']}, median {reference['median_validation_aoi_s']:.3f} s, "
        f"{reference['distinct_validation_values']} distinct values, r="
        f"{reference['training_validation_correlation']:.2f} against training AoI.",
        f"- Action sensitivity before the fix: {data['sensitivity_before']['distinct_codes']} distinct "
        f"code across {data['sensitivity_before']['states']} states.",
        f"- Projected 10,000-episode wall time: {data['campaign']['projected_hours']:.2f} h "
        "(extrapolated on the measured host).",
    ]
    if missing:
        lines += ["", "## Missing evidence paths", ""] + [f"- {path}" for path in missing]
    (output / "FINDINGS.md").write_text("\n".join(lines) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    write(args.output)
    print(f"wrote audit register to {args.output}")


if __name__ == "__main__":
    main()
