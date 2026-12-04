#!/usr/bin/env python3
"""Prepare a non-executing reproduction packet from registered experiment data."""
import argparse
import json
from pathlib import Path

from build_experiment_manifest import validate_manifest, require, digest, nonempty
from compare_experiment_environment import compare


def prepare(reference, target, config, reference_root, target_root, environment_report=None):
    validate_manifest(reference, reference_root, verify_artifacts=True)
    validate_manifest(target, target_root, verify_artifacts=True)
    require(isinstance(config, dict) and config.get("schema_version") == "1.0",
            "Unsupported reproduction configuration")
    require(config.get("reference_manifest_sha256") == reference["manifest_sha256"]
            and config.get("target_manifest_sha256") == target["manifest_sha256"],
            "Configuration manifest digest mismatch")
    require(target["experiment_id"] != reference["experiment_id"],
            "Reproduction requires a new experiment ID")
    require(target["execution"]["status"] == "not_run" and target["execution"].get("runs") == [],
            "Target must be an unexecuted experiment with no recorded runs")
    require(isinstance(target["execution"], dict) and not target["execution"].get("started_at")
            and not target["execution"].get("finished_at"), "Target must not have execution timestamps")
    require(reference["execution"]["status"] != "not_run", "Reference must record an executed experiment")
    require(nonempty(config.get("reviewer")) and nonempty(config.get("purpose")),
            "Reviewer and purpose required")
    repetitions = config.get("repetitions_per_condition")
    timeout = config.get("timeout_seconds")
    require(type(repetitions) is int and 2 <= repetitions <= 100, "Repetitions must be 2..100")
    require(type(timeout) is int and 1 <= timeout <= 86400, "Timeout must be 1..86400 seconds")
    commands = config.get("commands")
    require(isinstance(commands, dict) and set(commands) == {"baseline", "treatment"},
            "Baseline and treatment command descriptions required")
    for argv in commands.values():
        require(isinstance(argv, list) and argv and all(nonempty(x) and chr(0) not in x for x in argv),
                "Commands must be nonempty argv arrays")
    require(commands["baseline"] != commands["treatment"], "Distinct condition commands required")
    drift = compare(reference, target)
    live_comparison = None
    live_report_sha256 = None
    if environment_report is not None:
        require(isinstance(environment_report, dict)
                and environment_report.get("schema_version") == "1.0"
                and environment_report.get("report_type") == "live_environment_inspection",
                "Unsupported live environment inspection report")
        live_report_sha256 = environment_report.get("report_sha256")
        live_payload = {key: value for key, value in environment_report.items() if key != "report_sha256"}
        require(isinstance(live_report_sha256, str) and digest(live_payload) == live_report_sha256,
                "Live environment report SHA-256 mismatch")
        require(environment_report.get("manifest_sha256") == target["manifest_sha256"],
                "Live environment report is not bound to target manifest")
        live_comparison = environment_report.get("comparison")
        require(isinstance(live_comparison, dict) and isinstance(live_comparison.get("counts"), dict),
                "Live environment report comparison is incomplete")
    blockers = []
    if drift["counts"]["unexpected_drift"]:
        blockers.append("unexpected_declared_environment_drift")
    if drift["counts"]["unknown"]:
        blockers.append("missing_declared_environment_context")
    if reference["execution"]["status"] != "completed":
        blockers.append("reference_execution_not_completed")
    for condition in ("baseline", "treatment"):
        valid = [x for x in reference["execution"]["runs"]
                 if x["condition"] == condition and x["status"] == "valid"]
        if len(valid) < repetitions:
            blockers.append("reference_valid_runs_insufficient:" + condition)
    if any(x["status"] != "valid" for x in reference["execution"]["runs"]):
        blockers.append("reference_contains_nonvalid_runs")
    if reference["source_revision"]["dirty_worktree"] or target["source_revision"]["dirty_worktree"]:
        blockers.append("dirty_worktree_requires_separate_review")
    if live_comparison is not None:
        live_counts = live_comparison["counts"]
        if live_counts.get("mismatch", 0):
            blockers.append("live_environment_mismatch_detected")
        if live_counts.get("unknown", 0) or live_counts.get("not_comparable", 0):
            blockers.append("live_environment_evidence_incomplete")
    # Always require actual runtime inspection and command review, even if declarations match.
    pending = ["live_hardware_software_inspection", "command_protocol_alignment",
               "capture_configuration_review", "explicit_execution_approval"]
    schedule = [{"run_id": f"{target['experiment_id']}:{condition}:{i:03d}",
                 "condition": condition, "attempt": i, "status": "not_run"}
                for i in range(1, repetitions + 1) for condition in ("baseline", "treatment")]
    packet = {
        "schema_version": "1.0", "report_type": "reproduction_preflight",
        "reference_experiment_id": reference["experiment_id"],
        "target_experiment_id": target["experiment_id"],
        "reference_manifest_sha256": reference["manifest_sha256"],
        "target_manifest_sha256": target["manifest_sha256"],
        "live_environment_report_sha256": live_report_sha256,
        "live_environment_comparison": live_comparison,
        "configuration_sha256": digest(config), "reviewer_declared": config["reviewer"],
        "purpose": config["purpose"], "environment_comparison": drift,
        "artifact_bytes_verified": True, "live_environment_verified": False,
        "status": "blocked" if blockers else "ready_for_manual_preflight_review",
        "blockers": blockers, "pending_manual_checks": pending,
        "commands_for_review_only": commands, "timeout_seconds_proposed": timeout,
        "schedule": schedule, "execution_performed": False, "execution_authorized": False,
        "automatic_retry": False, "capture_performed": False,
        "limitations": [
            "Dry run only: no command is executed, timeout enforced, collector launched or hardware queried.",
            "Commands are untrusted analyst declarations, not generated or validated executable recipes.",
            "Manifest and artifact checks establish declared identity, not physical environment equivalence.",
            "Alternating condition order is a proposal, not randomization or statistical power analysis.",
            "No new outcome manifest or causal conclusion is generated."
        ]
    }
    packet["packet_sha256"] = digest(packet)
    return packet


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "target", "config", "output"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--environment-report", type=Path)
    args = p.parse_args()
    require(args.output.resolve() not in {args.reference.resolve(), args.target.resolve(), args.config.resolve()},
            "Output must not overwrite inputs")
    ref, target, config = [json.loads(path.read_text(encoding="utf-8"))
                           for path in (args.reference, args.target, args.config)]
    env_report = json.loads(args.environment_report.read_text(encoding="utf-8")) if args.environment_report else None
    result = prepare(ref, target, config, args.reference.resolve().parent, args.target.resolve().parent, env_report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + chr(10))


if __name__ == "__main__":
    main()
