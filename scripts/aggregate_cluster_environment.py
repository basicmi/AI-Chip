#!/usr/bin/env python3
"""Aggregate signed-by-digest per-node inspection reports; never SSH or probe remote hosts."""
import argparse
import json
from pathlib import Path

from build_experiment_manifest import validate_manifest, require, digest


FINGERPRINT_PATHS = {
    "os": ("observed", "host", "os"),
    "kernel": ("observed", "host", "kernel"),
    "architecture": ("observed", "host", "architecture"),
    "gpu_count": ("observed", "gpu", "device_count"),
    "gpu_models": ("observed", "gpu", "models"),
    "driver_versions": ("observed", "gpu", "driver_versions"),
    "python": ("observed", "software", "python"),
    "pytorch": ("observed", "software", "torch"),
    "nccl_package": ("observed", "software", "nccl_package"),
    "cuda_compiler": ("observed", "software", "nvcc_release"),
}


def at(obj, path):
    for key in path:
        if not isinstance(obj, dict) or key not in obj:
            return None
        obj = obj[key]
    return obj


def verify_report(report, manifest_sha):
    require(isinstance(report, dict) and report.get("schema_version") == "1.0"
            and report.get("report_type") == "live_environment_inspection",
            "Unsupported node inspection report")
    require(report.get("manifest_sha256") == manifest_sha,
            "Node report is bound to a different experiment manifest")
    claimed = report.get("report_sha256")
    payload = {key: value for key, value in report.items() if key != "report_sha256"}
    require(isinstance(claimed, str) and digest(payload) == claimed,
            "Node inspection report SHA-256 mismatch")
    node_id = report.get("node_id")
    require(isinstance(node_id, str) and node_id.strip() and len(node_id) <= 128,
            "Node report requires a stable node_id")
    return node_id


def aggregate(manifest, reports, expected_nodes):
    validate_manifest(manifest)
    require(isinstance(expected_nodes, list) and expected_nodes
            and all(isinstance(x, str) and x.strip() for x in expected_nodes)
            and len(set(expected_nodes)) == len(expected_nodes),
            "expected_nodes must be a non-empty unique list of node IDs")
    by_id = {}
    for report in reports:
        node_id = verify_report(report, manifest["manifest_sha256"])
        require(node_id not in by_id, "Duplicate node inspection report: " + node_id)
        by_id[node_id] = report
    unexpected = sorted(set(by_id) - set(expected_nodes))
    missing = sorted(set(expected_nodes) - set(by_id))
    require(not unexpected, "Unexpected node IDs: " + ", ".join(unexpected))
    rows = []
    for field, path in FINGERPRINT_PATHS.items():
        values = {node: at(report, path) for node, report in sorted(by_id.items())}
        present = {node: value for node, value in values.items() if value is not None}
        unique = {json.dumps(value, sort_keys=True) for value in present.values()}
        status = "unknown" if missing or len(present) != len(expected_nodes) else (
            "consistent" if len(unique) <= 1 else "inconsistent")
        rows.append({"field": field, "status": status, "values_by_node": values})
    inconsistent = [x["field"] for x in rows if x["status"] == "inconsistent"]
    unknown = [x["field"] for x in rows if x["status"] == "unknown"]
    network = {}
    clock = {}
    topology = {}
    for node, report in sorted(by_id.items()):
        observed = report.get("observed", {})
        network[node] = observed.get("network", {})
        clock[node] = observed.get("clock_sync", {})
        topology[node] = observed.get("gpu", {}).get("topology_raw")
    status = "inconsistent_cluster_environment" if inconsistent else (
        "incomplete_cluster_evidence" if missing or unknown else "declared_cluster_fingerprint_consistent")
    payload = {
        "schema_version": "1.0", "report_type": "multi_node_environment_fingerprint",
        "experiment_id": manifest["experiment_id"], "manifest_sha256": manifest["manifest_sha256"],
        "expected_nodes": expected_nodes, "observed_nodes": sorted(by_id),
        "missing_nodes": missing, "node_report_sha256": {
            node: report["report_sha256"] for node, report in sorted(by_id.items())},
        "status": status, "inconsistent_fields": inconsistent, "unknown_fields": unknown,
        "fingerprint_comparison": rows, "gpu_topology_raw_by_node": topology,
        "network_evidence_by_node": network, "clock_sync_evidence_by_node": clock,
        "cross_node_connectivity_verified": False, "clock_offset_verified": False,
        "execution_authorized": False,
        "limitations": [
            "Reports are collected independently; this aggregator does not SSH, schedule simultaneous probes or lock node state.",
            "Matching software/hardware declarations do not prove runtime library identity or physical fabric health.",
            "Network, RDMA, InfiniBand and chrony outputs are raw per-node evidence; no end-to-end traffic or clock-offset test is performed.",
            "GPU topology strings are retained per node and are not semantically compared across hosts.",
            "A missing probe is unknown, not an empty or healthy result.",
            "The fingerprint covers selected fields only; thermal, ECC, MIG, container, firmware and switch state need separate evidence."
        ]
    }
    payload["cluster_fingerprint_sha256"] = digest(payload)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--expected-nodes", required=True, type=Path,
                        help="JSON array of stable node IDs")
    parser.add_argument("--reports", required=True, nargs="+", type=Path,
                        help="Per-node live-environment inspection JSON reports")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    inputs = {args.manifest.resolve(), args.expected_nodes.resolve(), *(x.resolve() for x in args.reports)}
    require(args.output.resolve() not in inputs, "Output must not overwrite an input")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    expected = json.loads(args.expected_nodes.read_text(encoding="utf-8"))
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.reports]
    result = aggregate(manifest, reports, expected)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + chr(10))
    print(json.dumps({"status": result["status"], "missing_nodes": result["missing_nodes"],
                      "inconsistent_fields": result["inconsistent_fields"],
                      "execution_authorized": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
