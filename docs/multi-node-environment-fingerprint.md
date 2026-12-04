# Multi-node environment fingerprint

The workflow is deliberately split into per-node collection and offline aggregation. Run the inspector independently on every node; no SSH, remote execution, scheduler integration or synchronized collection is performed.

## 1. Collect one report per node

Use the same experiment manifest on every node. Supply an operator-assigned stable node ID:

```bash
python3 scripts/inspect_live_environment.py \
  --manifest experiment-manifest.json \
  --repo /path/to/AI-Chip \
  --node-id gpu-node-01 \
  --output gpu-node-01.environment.json
```

Repeat on each host, changing node ID and output path. The report records GPU UUID/model/count/driver and local nvidia-smi topology, OS/kernel/CPU/NUMA, Python/PyTorch/NCCL package metadata, CUDA compiler, Git revision, plus read-only raw evidence from `ip -j -s link`, `rdma link show`, `ibstat` and `chronyc tracking` when installed. No arbitrary command is accepted. Network and clock output may include host/interface identifiers; review before sharing.

## 2. Declare the expected node set

Create a JSON array of stable IDs, for example:

```json
["gpu-node-01", "gpu-node-02"]
```

## 3. Aggregate reports

```bash
python3 scripts/aggregate_cluster_environment.py \
  --manifest experiment-manifest.json \
  --expected-nodes expected-nodes.json \
  --reports gpu-node-01.environment.json gpu-node-02.environment.json \
  --output cluster-environment-fingerprint.json
```

Each node report must have a valid report digest and reference the exact same experiment manifest digest. Duplicate and unexpected node IDs are rejected. Missing expected nodes or unavailable fields remain unknown. The aggregate compares exact selected values: OS, kernel, architecture, GPU count/models, driver versions, Python, PyTorch, NCCL package metadata and CUDA compiler release. It retains each node's GPU topology, network/RDMA and clock-sync output as raw evidence.

## Interpretation

- `declared_cluster_fingerprint_consistent` means only that selected reported fields match across all expected nodes; it does not certify the cluster as healthy.
- `inconsistent_cluster_environment` identifies selected fields that differ.
- `incomplete_cluster_evidence` means a node or selected value is missing.
- Network/RDMA state is not an end-to-end connectivity test. No NCCL collective, bandwidth test, ping or RDMA traffic is generated.
- Chrony output is retained but not parsed into a cross-node clock-offset verdict. PTP and scheduler timing are not certified.
- GPU topology is node-local and retained verbatim; no cross-host topology equivalence is inferred.
- A consistent fingerprint does not prove that runtime libraries loaded by a workload match package metadata, nor does it authorize execution.

Reports are point-in-time observations. Collect close to the experiment start and repeat if nodes, drivers, network links or workloads change. The tools never change GPU clocks, power limits, network settings or host configuration.
