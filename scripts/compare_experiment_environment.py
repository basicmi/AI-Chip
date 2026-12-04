#!/usr/bin/env python3
"""Compare declared experiment conditions, not measured performance or causality."""
import argparse
import json
from pathlib import Path

from build_experiment_manifest import validate_manifest, require, digest

MISSING = object()
SECTIONS = ("project", "source_revision", "environment", "workload", "protocol")
# These optional fields are important even if absent from both manifests.
REVIEW_FIELDS = (
    ("environment", "hardware", "clock_policy"),
    ("environment", "hardware", "power_policy"),
    ("environment", "software", "compiler"),
    ("environment", "software", "firmware"),
    ("workload", "dataset_sha256"),
    ("protocol", "measurement_boundary"),
    ("protocol", "random_seed"),
)


def lookup(obj, path):
    for part in path:
        if not isinstance(obj, dict) or part not in obj:
            return MISSING
        obj = obj[part]
    return obj


def unknown(value):
    return value is MISSING or value is None or (
        isinstance(value, str) and value.strip().lower() in ("", "unknown", "unspecified", "n/a")
    ) or (isinstance(value, (dict, list)) and not value)


def equal(a, b):
    return digest(a) == digest(b)


def differences(a, b, path=()):
    if isinstance(a, dict) and isinstance(b, dict) and (a or b):
        for key in sorted(set(a) | set(b)):
            yield from differences(a.get(key, MISSING), b.get(key, MISSING), path + (key,))
    else:
        yield path, a, b


def compare(baseline, treatment, intervention_path=None):
    validate_manifest(baseline)
    validate_manifest(treatment)
    expected = None
    if intervention_path is not None:
        require(isinstance(intervention_path, list) and len(intervention_path) >= 2
                and all(isinstance(x, str) and x for x in intervention_path),
                "Intervention path must be a JSON array of field names")
        expected = tuple(intervention_path)
        require(expected[0] in ("environment", "workload", "source_revision"),
                "Intervention must refer to an actual environment, workload or revision field")
        a = baseline["protocol"]["intervention"]
        b = treatment["protocol"]["intervention"]
        require(equal(a, b), "Intervention declarations differ")
        require(a["parameter"] == ".".join(expected), "Protocol parameter must match the full intervention path")
        left, right = lookup(baseline, expected), lookup(treatment, expected)
        require(not unknown(left) and not unknown(right)
                and equal(left, a["baseline_value"]) and equal(right, a["treatment_value"]),
                "Actual intervention values do not match declared baseline/treatment")
        require(not isinstance(left, dict) and not isinstance(right, dict),
                "Intervention must be a single leaf field")
    rows = []
    seen = set()
    for section in SECTIONS:
        for path, left, right in differences(baseline[section], treatment[section], (section,)):
            seen.add(path)
            if unknown(left) or unknown(right):
                state = "unknown"
            elif equal(left, right):
                state = "match"
            elif path == expected:
                state = "declared_intervention"
            else:
                state = "unexpected_drift"
            rows.append({"path": list(path), "status": state,
                         "baseline": None if left is MISSING else left,
                         "treatment": None if right is MISSING else right,
                         "baseline_present": left is not MISSING,
                         "treatment_present": right is not MISSING})
    for path in REVIEW_FIELDS:
        if path not in seen:
            left, right = lookup(baseline, path), lookup(treatment, path)
            if unknown(left) or unknown(right):
                rows.append({"path": list(path), "status": "unknown",
                             "baseline": None if left is MISSING else left,
                             "treatment": None if right is MISSING else right,
                             "baseline_present": left is not MISSING,
                             "treatment_present": right is not MISSING})
    counts = {s: sum(row["status"] == s for row in rows)
              for s in ("match", "unknown", "unexpected_drift", "declared_intervention")}
    status = ("unexpected_drift_detected" if counts["unexpected_drift"] else
              "insufficient_declared_context" if counts["unknown"] else "declared_conditions_match")
    return {"schema_version": "1.0", "report_type": "experiment_environment_drift",
            "baseline_manifest_sha256": baseline["manifest_sha256"],
            "treatment_manifest_sha256": treatment["manifest_sha256"],
            "baseline_experiment_id": baseline["experiment_id"],
            "treatment_experiment_id": treatment["experiment_id"],
            "intervention_path": intervention_path, "status": status,
            "counts": counts, "fields": rows,
            "artifact_bytes_verified": False, "physical_controls_verified": False,
            "causal_attribution": False, "automatic_comparison_approval": False,
            "limitations": [
                "Exact declared values only; arrays are atomic and no unit conversion or semantic matching is inferred.",
                "Missing optional review fields remain unknown even when absent on both sides.",
                "Only one explicitly selected and protocol-matched leaf can be exempted.",
                "Execution outcomes and artifact inventories are not environment controls and are not compared here.",
                "Matching declarations do not prove physical equivalence or reproducibility."
            ]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "treatment", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--intervention-path", help="JSON array of exact field names")
    args = p.parse_args()
    require(args.output.resolve() not in {args.baseline.resolve(), args.treatment.resolve()},
            "Output must not overwrite inputs")
    report = compare(json.loads(args.baseline.read_text(encoding="utf-8")),
                     json.loads(args.treatment.read_text(encoding="utf-8")),
                     json.loads(args.intervention_path) if args.intervention_path else None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + chr(10))


if __name__ == "__main__":
    main()
