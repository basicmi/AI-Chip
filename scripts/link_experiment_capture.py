#!/usr/bin/env python3
"""Bind existing capture outputs to a declared experiment run; never execute collectors."""
import argparse
import json
from pathlib import Path

from build_experiment_manifest import (
    validate_manifest, resolve_artifact, file_digest, require, digest
)

KINDS = {
    "opentelemetry_otlp_json": "raw_trace",
    "nsight_systems_sqlite": "profiler_capture",
    "dcgm_exporter_prometheus_text": "telemetry",
}


def link_capture(manifest, root, report_path):
    validate_manifest(manifest, root, verify_artifacts=True)
    artifacts = {item["path"]: item for item in manifest["artifacts"]}
    report_file = resolve_artifact(root, report_path)
    require(report_path in artifacts, "Capture report must be registered in manifest")
    report = json.loads(report_file.read_text(encoding="utf-8"))
    require(report.get("schema_version") == "1.0" and
            report.get("generated_by") == "scripts/run_capture_harness.py",
            "Unsupported capture report")
    runs = [run for run in manifest["execution"]["runs"]
            if run["run_id"] == report.get("run_id")]
    require(len(runs) == 1, "Capture run ID does not match a registered experiment run")
    require(manifest["execution"]["status"] != "not_run" and runs[0]["status"] != "skipped",
            "Cannot link captures to unexecuted or skipped runs")
    inputs = report.get("inputs")
    require(isinstance(inputs, list) and inputs, "Capture inputs required")
    matched = []
    unsupported = []
    for item in inputs:
        fmt = item.get("source_format")
        if fmt not in KINDS:
            unsupported.append(fmt)
            continue
        candidates = [a for a in artifacts.values()
                      if a["kind"] == KINDS[fmt]
                      and Path(a["path"]).name == item.get("artifact")
                      and a["sha256"] == item.get("sha256")
                      and a["size_bytes"] == item.get("size_bytes")
                      and a.get("source_url") == item.get("source_url")
                      and isinstance(a.get("source_url"), str)]
        require(len(candidates) == 1, "Missing or ambiguous registered capture input: " + str(item.get("artifact")))
        matched.append({"source_format": fmt, "path": candidates[0]["path"],
                        "sha256": candidates[0]["sha256"], "source_url": candidates[0]["source_url"]})
    outputs = report.get("artifacts")
    require(isinstance(outputs, list) and outputs, "Capture output inventory required")
    names = [item.get("file") for item in outputs]
    require(all(isinstance(name, str) and name and Path(name).name == name for name in names)
            and len(set(names)) == len(names), "Invalid or duplicate output filenames")
    require(sorted(names) == sorted(report.get("outputs", [])), "Capture output inventory mismatch")
    linked_outputs = []
    for item in outputs:
        path = (Path(report_path).parent / item["file"]).as_posix()
        registered = artifacts.get(path)
        require(registered is not None and registered["sha256"] == item.get("sha256")
                and registered["size_bytes"] == item.get("size_bytes"),
                "Missing or mismatched registered capture output: " + path)
        linked_outputs.append({"path": path, "sha256": registered["sha256"]})
    require(matched or unsupported, "No capture inputs")
    packet = {
        "schema_version": "1.0", "report_type": "experiment_capture_link",
        "experiment_id": manifest["experiment_id"], "manifest_sha256": manifest["manifest_sha256"],
        "run_id": runs[0]["run_id"], "run_status": runs[0]["status"],
        "capture_report_path": report_path, "capture_report_sha256": artifacts[report_path]["sha256"],
        "matched_inputs": matched, "matched_outputs": linked_outputs,
        "unsupported_input_formats": unsupported,
        "status": "partial_input_verification" if unsupported else "declared_link_verified",
        "physical_identity_verified": False, "causal_attribution": False,
        "limitations": [
            "File bytes, declared run identity and source references are checked, not physical co-capture.",
            "OTLP batch directories and operator identity manifests need separate input verification.",
            "No collectors or workloads were executed; failed runs remain failed."
        ]
    }
    packet["link_sha256"] = digest(packet)
    return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--capture-report", required=True, help="Path relative to manifest directory")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = args.manifest.resolve().parent
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    packet = link_capture(manifest, root, args.capture_report)
    protected = {args.manifest.resolve()} | {resolve_artifact(root, a["path"]).resolve() for a in manifest["artifacts"]}
    require(args.output.resolve() not in protected, "Output must not overwrite inputs")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(packet, indent=2, ensure_ascii=False, allow_nan=False) + chr(10))


if __name__ == "__main__":
    main()
