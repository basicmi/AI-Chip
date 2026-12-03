#!/usr/bin/env python3
"""Build and validate a reproducibility manifest without executing an experiment."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

SHA256 = re.compile(r"^[a-f0-9]{64}$")
COMMIT = re.compile(r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")
EXPERIMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
STATUSES = {"not_run", "completed", "partial", "failed", "timeout", "invalid"}
CONDITIONS = {"baseline", "treatment", "control", "other"}
RUN_STATUSES = {"valid", "failed", "invalid", "timeout", "skipped"}
ARTIFACT_KINDS = {"raw_trace", "profiler_capture", "telemetry", "benchmark_output",
                  "configuration", "log", "source_snapshot", "container_image", "other"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_time(value, label):
    require(nonempty(value), label + " must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(label + " must be an ISO-8601 timestamp") from exc
    require(parsed.tzinfo is not None, label + " must include a timezone")
    return parsed


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            h.update(chunk)
    return h.hexdigest(), size


def resolve_artifact(root, relative):
    require(nonempty(relative), "Artifact path must be non-empty")
    rel = PurePosixPath(relative)
    require(not rel.is_absolute() and ".." not in rel.parts, "Artifact path must be relative and must not traverse parent directories")
    candidate = root.joinpath(*rel.parts)
    current = root
    for part in rel.parts:
        current = current / part
        require(not current.is_symlink(), "Artifact path must not traverse symlinks: " + relative)
    require(candidate.is_file(), "Artifact must be an existing regular file: " + relative)
    return candidate


def validate_spec(spec):
    require(isinstance(spec, dict) and spec.get("schema_version") == "1.0", "Unsupported experiment spec schema")
    require(EXPERIMENT_ID.fullmatch(spec.get("experiment_id", "")) is not None, "Invalid experiment_id")
    project = spec.get("project")
    require(isinstance(project, dict) and nonempty(project.get("name")) and nonempty(project.get("repository")), "Project name and repository required")
    revision = spec.get("source_revision")
    require(isinstance(revision, dict) and COMMIT.fullmatch(revision.get("commit_sha", "")) is not None, "Source commit SHA must be 40 or 64 lowercase hex characters")
    require(type(revision.get("dirty_worktree")) is bool, "source_revision.dirty_worktree must be boolean")
    if revision["dirty_worktree"]:
        require(SHA256.fullmatch(revision.get("patch_sha256", "")) is not None, "Dirty worktree requires patch_sha256")
    hardware = spec.get("environment", {}).get("hardware", {})
    software = spec.get("environment", {}).get("software", {})
    for key in ("vendor", "accelerator_model", "accelerator_count", "topology"):
        require(key in hardware and hardware[key] not in (None, ""), "Missing hardware." + key)
    require(type(hardware["accelerator_count"]) is int and hardware["accelerator_count"] > 0, "hardware.accelerator_count must be a positive integer")
    for key in ("os", "driver", "framework"):
        require(nonempty(software.get(key)), "Missing software." + key)
    workload = spec.get("workload")
    require(isinstance(workload, dict), "Workload object required")
    for key in ("model", "benchmark", "precision"):
        require(nonempty(workload.get(key)), "Missing workload." + key)
    protocol = spec.get("protocol")
    require(isinstance(protocol, dict) and nonempty(protocol.get("primary_metric")), "Protocol primary_metric required")
    intervention = protocol.get("intervention")
    require(isinstance(intervention, dict) and nonempty(intervention.get("parameter")) and
            "baseline_value" in intervention and "treatment_value" in intervention, "Protocol intervention parameter and values required")
    require(intervention["baseline_value"] != intervention["treatment_value"], "Baseline and treatment values must differ")
    require(isinstance(protocol.get("fixed_context"), dict), "Protocol fixed_context object required")
    execution = spec.get("execution")
    require(isinstance(execution, dict) and execution.get("status") in STATUSES, "Unknown execution status")
    runs = execution.get("runs", [])
    require(isinstance(runs, list), "Execution runs must be an array")
    seen = set()
    for run in runs:
        require(isinstance(run, dict) and nonempty(run.get("run_id")) and run["run_id"] not in seen, "Run IDs must be non-empty and unique")
        seen.add(run["run_id"])
        require(run.get("condition") in CONDITIONS and run.get("status") in RUN_STATUSES, "Invalid run condition or status")
        if run["status"] in {"failed", "invalid", "timeout"}:
            require(nonempty(run.get("reason")), "Failed, invalid or timeout runs require a reason")
        if run.get("started_at") is not None:
            parse_time(run["started_at"], "run.started_at")
        if run.get("finished_at") is not None:
            parse_time(run["finished_at"], "run.finished_at")
    if execution.get("started_at") is not None:
        parse_time(execution["started_at"], "execution.started_at")
    if execution.get("finished_at") is not None:
        parse_time(execution["finished_at"], "execution.finished_at")
    artifacts = spec.get("artifacts")
    require(isinstance(artifacts, list), "Artifacts array required")
    paths = set()
    for artifact in artifacts:
        require(isinstance(artifact, dict) and nonempty(artifact.get("path")) and
                artifact.get("kind") in ARTIFACT_KINDS, "Each artifact needs a relative path and supported kind")
        require(artifact["path"] not in paths, "Duplicate artifact path")
        paths.add(artifact["path"])
        if artifact.get("source_url") is not None:
            u = urlsplit(artifact["source_url"]) if isinstance(artifact["source_url"], str) else None
            require(u is not None and u.scheme in ("https", "http") and bool(u.hostname), "Artifact source_url must be HTTP(S)")
    return spec


def build_manifest(spec, artifact_root):
    validate_spec(spec)
    artifacts = []
    for item in spec["artifacts"]:
        path = resolve_artifact(artifact_root, item["path"])
        sha, size = file_digest(path)
        artifacts.append({**item, "size_bytes": size, "sha256": sha})
    manifest = {
        "schema_version": "1.0",
        "manifest_type": "ai_chip_experiment_reproducibility_manifest",
        "generated_at": utc_now(),
        "experiment_id": spec["experiment_id"],
        "project": spec["project"],
        "source_revision": spec["source_revision"],
        "environment": spec["environment"],
        "workload": spec["workload"],
        "protocol": spec["protocol"],
        "execution": spec["execution"],
        "artifacts": artifacts,
        "limitations": [
            "A Git commit identifies a source revision but does not prove the worktree was clean; dirty changes require an attached patch artifact and digest.",
            "Hardware, topology, clocks, power policy, driver and software versions are declarations unless supported by attached capture artifacts.",
            "Artifact digests establish byte identity only; they do not establish measurement validity, provenance or completeness.",
            "This manifest builder does not execute experiments, inspect hardware or verify external source URLs."
        ]
    }
    manifest["manifest_sha256"] = digest(manifest)
    return manifest


def validate_manifest(manifest, artifact_root=None, verify_artifacts=False):
    require(isinstance(manifest, dict) and manifest.get("schema_version") == "1.0" and
            manifest.get("manifest_type") == "ai_chip_experiment_reproducibility_manifest", "Unsupported manifest type or version")
    claimed = manifest.get("manifest_sha256")
    payload = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    require(SHA256.fullmatch(claimed or "") is not None and digest(payload) == claimed, "Manifest SHA-256 mismatch")
    spec = {key: manifest.get(key) for key in (
        "schema_version", "experiment_id", "project", "source_revision", "environment",
        "workload", "protocol", "execution", "artifacts")}
    validate_spec(spec)
    require(parse_time(manifest.get("generated_at"), "generated_at") is not None, "Invalid generated_at")
    for artifact in manifest["artifacts"]:
        require(SHA256.fullmatch(artifact.get("sha256", "")) is not None and
                type(artifact.get("size_bytes")) is int and artifact["size_bytes"] >= 0,
                "Artifact digest or size is malformed")
        if verify_artifacts:
            require(artifact_root is not None, "Artifact root required for artifact verification")
            path = resolve_artifact(artifact_root, artifact["path"])
            sha, size = file_digest(path)
            require(sha == artifact["sha256"] and size == artifact["size_bytes"],
                    "Artifact bytes do not match manifest: " + artifact["path"])
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--spec", required=True, type=Path)
    build.add_argument("--output", required=True, type=Path)
    check = sub.add_parser("validate")
    check.add_argument("--manifest", required=True, type=Path)
    check.add_argument("--verify-artifacts", action="store_true")
    args = parser.parse_args()
    if args.command == "build":
        spec_path = args.spec.resolve()
        output_path = args.output.resolve()
        require(output_path != spec_path, "Output must not overwrite the input spec")
        manifest = build_manifest(json.loads(spec_path.read_text(encoding="utf-8")), spec_path.parent)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps({"experiment_id": manifest["experiment_id"], "manifest_sha256": manifest["manifest_sha256"], "artifact_count": len(manifest["artifacts"]), "output": str(args.output)}, ensure_ascii=False))
    else:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        validate_manifest(manifest, args.manifest.parent, args.verify_artifacts)
        print(json.dumps({"valid": True, "experiment_id": manifest["experiment_id"], "manifest_sha256": manifest["manifest_sha256"], "artifacts_verified": args.verify_artifacts}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        raise SystemExit(2)
