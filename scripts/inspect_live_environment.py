#!/usr/bin/env python3
"""Read-only Linux/GPU environment inspection; never changes device or host settings."""
from __future__ import annotations
import argparse
import csv
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import socket
import subprocess
from pathlib import Path

from build_experiment_manifest import validate_manifest, require, digest


def run_probe(argv, timeout=5):
    """Run a fixed, read-only probe without a shell; return bounded output."""
    executable = shutil.which(argv[0])
    if not executable:
        return {"available": False, "returncode": None, "stdout": "", "stderr": "command not found"}
    try:
        result = subprocess.run([executable, *argv[1:]], capture_output=True, text=True,
                                timeout=timeout, check=False, shell=False)
        return {"available": True, "returncode": result.returncode,
                "stdout": result.stdout[:200000], "stderr": result.stderr[:4000]}
    except subprocess.TimeoutExpired:
        return {"available": True, "returncode": None, "stdout": "", "stderr": "probe timed out"}
    except OSError as exc:
        return {"available": True, "returncode": None, "stdout": "", "stderr": str(exc)[:1000]}


def read_os_release(path=Path("/etc/os-release")):
    values = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return values


def package_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def collect_environment(repo_root, probe=run_probe, os_release_path=Path("/etc/os-release")):
    os_release = read_os_release(os_release_path)
    gpu = probe(["nvidia-smi", "--query-gpu=index,uuid,name,pci.bus_id,memory.total,driver_version,pstate,clocks.gr,clocks.mem,power.limit", "--format=csv,noheader,nounits"])
    gpus = []
    if gpu.get("returncode") == 0:
        for row in csv.reader(gpu["stdout"].splitlines(), skipinitialspace=True):
            if len(row) == 10:
                gpus.append(dict(zip(("index", "uuid", "name", "pci_bus_id", "memory_total_mib",
                                      "driver_version", "pstate", "graphics_clock_mhz",
                                      "memory_clock_mhz", "power_limit_w"), [x.strip() for x in row])))
    topo = probe(["nvidia-smi", "topo", "-m"])
    nvcc = probe(["nvcc", "--version"])
    git_head = probe(["git", "-C", str(repo_root), "rev-parse", "HEAD"])
    git_status = probe(["git", "-C", str(repo_root), "status", "--porcelain", "--untracked-files=no"])
    git_diff = probe(["git", "-C", str(repo_root), "diff", "HEAD", "--binary"])
    network = probe(["ip", "-j", "-s", "link"])
    rdma = probe(["rdma", "link", "show"])
    ib = probe(["ibstat"])
    clock = probe(["chronyc", "tracking"])
    driver_versions = sorted({x["driver_version"] for x in gpus if x["driver_version"]})
    models = sorted({x["name"] for x in gpus if x["name"]})
    try:
        numa_nodes = sorted(x.name for x in Path("/sys/devices/system/node").glob("node[0-9]*"))
    except OSError:
        numa_nodes = []
    try:
        meminfo = Path("/proc/meminfo").read_text(encoding="ascii")
        match = re.search(r"^MemTotal:\s+(\d+)\s+kB", meminfo, re.M)
        memory_kib = int(match.group(1)) if match else None
    except OSError:
        memory_kib = None
    dirty = bool(git_status.get("stdout", "").strip()) if git_status.get("returncode") == 0 else None
    diff_bytes = git_diff.get("stdout", "").encode("utf-8")
    tracked_patch_sha = hashlib.sha256(diff_bytes).hexdigest() if dirty and git_diff.get("returncode") == 0 else None
    torch = package_version("torch")
    nccl = package_version("nvidia-nccl-cu12") or package_version("nvidia-nccl-cu11")
    nvcc_release = re.search(r"release\s+([0-9.]+)", nvcc.get("stdout", ""))
    return {
        "node_id": socket.gethostname(),\n        "host": {"os": os_release.get("PRETTY_NAME") or platform.platform(),
                 "kernel": platform.release(), "architecture": platform.machine(),
                 "cpu_model": platform.processor() or None, "logical_cpu_count": os.cpu_count(),
                 "memory_total_kib": memory_kib, "numa_nodes": numa_nodes},
        "gpu": {"probe_available": gpu.get("available", False), "probe_returncode": gpu.get("returncode"),
                "devices": gpus, "device_count": len(gpus), "models": models,
                "driver_versions": driver_versions,
                "topology_raw": topo.get("stdout") if topo.get("returncode") == 0 else None,
                "topology_probe_available": topo.get("returncode") == 0},\n        "network": {"interfaces_json": network.get("stdout") if network.get("returncode") == 0 else None,\n                    "rdma_link_raw": rdma.get("stdout") if rdma.get("returncode") == 0 else None,\n                    "ibstat_raw": ib.get("stdout") if ib.get("returncode") == 0 else None,\n                    "ip_probe_available": network.get("returncode") == 0,\n                    "rdma_probe_available": rdma.get("returncode") == 0,\n                    "ibstat_probe_available": ib.get("returncode") == 0},\n        "clock_sync": {"chrony_tracking_raw": clock.get("stdout") if clock.get("returncode") == 0 else None,\n                       "chrony_probe_available": clock.get("returncode") == 0},
        "software": {"python": platform.python_version(), "torch": torch, "nccl_package": nccl,
                     "nvcc_available": nvcc.get("returncode") == 0,
                     "nvcc_release": nvcc_release.group(1) if nvcc_release else None,
                     "nvcc_output": nvcc.get("stdout", "")[:4000]},
        "repository": {"commit_sha": git_head.get("stdout", "").strip() if git_head.get("returncode") == 0 else None,
                       "git_probe_available": git_head.get("returncode") == 0,
                       "dirty_tracked_worktree": dirty, "tracked_diff_sha256": tracked_patch_sha,
                       "untracked_files_checked": False},
        "probe_diagnostics": {"nvidia_smi": gpu.get("stderr", "")[:1000],
                              "nvidia_topology": topo.get("stderr", "")[:1000],
                              "nvcc": nvcc.get("stderr", "")[:1000],\n                              "network": network.get("stderr", "")[:1000],\n                              "rdma": rdma.get("stderr", "")[:1000],\n                              "ibstat": ib.get("stderr", "")[:1000],\n                              "clock": clock.get("stderr", "")[:1000],
                              "git": git_head.get("stderr", "")[:1000]}
    }


def compare_declared(manifest, observed):
    checks = []
    def add(path, value, comparable=True):
        expected = manifest
        for part in path:
            if not isinstance(expected, dict) or part not in expected:
                expected = None
                break
            expected = expected[part]
        if expected is None or value is None:
            state = "unknown"
        elif not comparable:
            state = "not_comparable"
        elif expected == value:
            state = "match"
        else:
            state = "mismatch"
        checks.append({"path": ".".join(path), "expected": expected, "observed": value, "status": state})
    gpu = observed["gpu"]
    host = observed["host"]
    sw = observed["software"]
    repo = observed["repository"]
    add(("environment", "hardware", "vendor"), "NVIDIA" if gpu["probe_available"] else None)
    add(("environment", "hardware", "accelerator_count"), gpu["device_count"] if gpu["probe_returncode"] == 0 else None)
    add(("environment", "hardware", "accelerator_model"),
        gpu["models"][0] if len(gpu["models"]) == 1 else None)
    add(("environment", "hardware", "topology"), gpu["topology_raw"], comparable=False)
    add(("environment", "software", "os"), host["os"])
    add(("environment", "software", "driver"),
        gpu["driver_versions"][0] if len(gpu["driver_versions"]) == 1 else None)
    add(("environment", "software", "framework"), "PyTorch " + sw["torch"] if sw["torch"] else None)
    add(("environment", "software", "compiler"),
        "nvcc " + sw["nvcc_release"] if sw["nvcc_release"] else None)
    add(("source_revision", "commit_sha"), repo["commit_sha"])
    add(("source_revision", "dirty_worktree"), repo["dirty_tracked_worktree"])
    counts = {state: sum(x["status"] == state for x in checks)
              for state in ("match", "mismatch", "unknown", "not_comparable")}
    status = "mismatch_detected" if counts["mismatch"] else (
        "insufficient_live_evidence" if counts["unknown"] or counts["not_comparable"]
        else "declared_environment_matches")
    return {"status": status, "counts": counts, "checks": checks,
            "untracked_files_checked": False,
            "limitations": [
                "Read-only probes are observations at collection time, not a lock on the environment during a later run.",
                "GPU clocks and power limits are instantaneous or configured values, not proof of sustained operating conditions.",
                "Topology is emitted as raw evidence and is not semantically compared to the manifest topology object.",
                "Only one GPU model and one driver version can be directly compared; mixed devices require manual review.",
                "Dirty status covers tracked changes only; untracked files are not inspected.",
                "NCCL package metadata may not represent the loaded runtime library version.",
                "No settings are changed and no benchmark, capture collector or GPU workload is launched."
            ]}


def inspect(manifest, repo_root, probe=run_probe, os_release_path=Path("/etc/os-release"), node_id=None):
    validate_manifest(manifest)
    observed = collect_environment(repo_root, probe, os_release_path)
    comparison = compare_declared(manifest, observed)
    report = {"schema_version": "1.0", "report_type": "live_environment_inspection",
              "experiment_id": manifest["experiment_id"], "manifest_sha256": manifest["manifest_sha256"],\n              "node_id": node_id or os.environ.get("AI_CHIP_NODE_ID") or socket.gethostname(),
              "collected_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
              "observed": observed, "comparison": comparison,
              "execution_authorized": False, "hardware_modified": False}
    report["report_sha256"] = digest(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--repo", type=Path, default=Path.cwd())\n    parser.add_argument("--node-id", help="Stable operator-assigned cluster node ID")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    require(args.output.resolve() not in (args.manifest.resolve(),), "Output must not overwrite manifest")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    report = inspect(manifest, args.repo.resolve(), node_id=args.node_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + chr(10))
    print(json.dumps({"status": report["comparison"]["status"],
                      "counts": report["comparison"]["counts"],
                      "execution_authorized": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
