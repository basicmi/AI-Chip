#!/usr/bin/env python3
"""Import standard nccl-tests collective tables, bound to registered run artifacts."""
import argparse
import json
import math
import re
from pathlib import Path

from build_experiment_manifest import validate_manifest, resolve_artifact, require, digest

COLLECTIVES = {"all_reduce", "all_gather", "reduce_scatter", "broadcast", "reduce", "alltoall"}
DTYPES = {"char", "int8", "uint8", "half", "float16", "bfloat16", "int", "int32",
          "uint32", "float", "float32", "double", "float64", "int64", "uint64"}


def parse_table(text):
    rows = []
    header = False
    errors = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            if "size" in line and "count" in line and line.count("busbw") == 2 and line.count("algbw") == 2:
                header = True
            match = re.match(r"#\s*Out of bounds values\s*:\s*(\d+)", line)
            if match:
                require(errors is None, "Multiple summary blocks")
                errors = int(match.group(1))
            continue
        if not line or not re.match(r"^\d", line):
            continue
        require(header and errors is None, "Unexpected numeric row outside collective table")
        parts = line.split()
        require(len(parts) == 13, "Unsupported nccl-tests row layout")
        size, count = map(int, parts[:2])
        dtype, op, root = parts[2:5]
        require(size >= 0 and count >= 0 and dtype in DTYPES, "Invalid row size/count/type")
        root = int(root)
        modes = {}
        for mode, offset in (("out_of_place", 5), ("in_place", 9)):
            time, alg, bus = map(float, parts[offset:offset+3])
            wrong = int(parts[offset+3]) if parts[offset+3] != "N/A" else None
            require(all(math.isfinite(x) and x >= 0 for x in (time, alg, bus))
                    and (wrong is None or wrong >= 0), "Invalid timing, bandwidth or error count")
            modes[mode] = {"time_us": time, "algorithm_bandwidth_GBps": alg,
                           "bus_bandwidth_GBps": bus, "wrong_values": wrong}
        rows.append({"size_bytes": size, "count": count, "dtype": dtype,
                     "reduction_op": op, "root": root, **modes})
    require(header and rows, "No supported nccl-tests table")
    keys = [(x["size_bytes"], x["count"], x["dtype"], x["reduction_op"], x["root"]) for x in rows]
    require(len(set(keys)) == len(keys), "Duplicate rows; register separate logs for repeated tests")
    return rows, errors


def import_evidence(manifest, root, log_path, run_id, collective, ranks):
    validate_manifest(manifest, root, verify_artifacts=True)
    require(collective in COLLECTIVES, "Unsupported collective")
    require(type(ranks) is int and ranks >= 2, "Rank count must be at least two")
    runs = [x for x in manifest["execution"]["runs"] if x["run_id"] == run_id]
    require(len(runs) == 1 and manifest["execution"]["status"] != "not_run"
            and runs[0]["status"] != "skipped", "Run must be registered and attempted")
    artifacts = [x for x in manifest["artifacts"] if x["path"] == log_path]
    require(len(artifacts) == 1 and artifacts[0]["kind"] in {"log", "benchmark_output"},
            "Log must be registered as a benchmark output or log")
    artifact = artifacts[0]
    require(artifact.get("run_id") == run_id, "Artifact must explicitly bind run ID")
    require(artifact.get("collective") == collective and artifact.get("ranks") == ranks,
            "Artifact collective/rank declarations must match")
    raw = resolve_artifact(root, log_path).read_text(encoding="utf-8")
    rows, errors = parse_table(raw)
    wrong = [x[m]["wrong_values"] for x in rows for m in ("out_of_place", "in_place")]
    status = ("invalid_correctness" if (errors or 0) > 0 or any(x is not None and x > 0 for x in wrong)
              else "run_not_valid" if runs[0]["status"] != "valid"
              else "incomplete_correctness_evidence" if errors is None or any(x is None for x in wrong)
              else "reported_correctness_passed")
    packet = {"schema_version": "1.0", "report_type": "nccl_communication_evidence",
              "experiment_id": manifest["experiment_id"], "manifest_sha256": manifest["manifest_sha256"],
              "run_id": run_id, "run_status": runs[0]["status"], "condition": runs[0]["condition"],
              "collective_declared": collective, "ranks_declared": ranks,
              "artifact_path": log_path, "artifact_sha256": artifact["sha256"],
              "status": status, "reported_out_of_bounds_values": errors, "rows": rows,
              "runtime_connectivity_independently_verified": False, "physical_path_verified": False,
              "execution_performed": False,
              "limitations": [
                  "Collective and rank count are manifest declarations, not reconstructed from rank placement.",
                  "Bandwidth values are reported by nccl-tests in decimal GB/s, not measured link utilization.",
                  "Bus bandwidth is a collective-normalized metric, not proof of physical link saturation.",
                  "No cross-run ranking, timing calibration, topology inference or causal attribution is performed.",
                  "Correctness is reported by the log, not independently verified by this importer."
              ]}
    packet["evidence_sha256"] = digest(packet)
    return packet


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--log", required=True, help="Registered path relative to manifest directory")
    p.add_argument("--run-id", required=True)
    p.add_argument("--collective", required=True, choices=sorted(COLLECTIVES))
    p.add_argument("--ranks", required=True, type=int)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    packet = import_evidence(manifest, args.manifest.resolve().parent, args.log,
                             args.run_id, args.collective, args.ranks)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(packet, indent=2, ensure_ascii=False, allow_nan=False) + chr(10))


if __name__ == "__main__":
    main()
