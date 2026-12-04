# Live environment inspector

Run from the machine whose environment is being reviewed. Linux is the initial supported target. The inspector uses fixed read-only probes only: `nvidia-smi --query-gpu`, `nvidia-smi topo -m`, `nvcc --version`, Git revision/status/diff, OS release files, and Python package metadata. It does not invoke a shell, accept arbitrary commands, change clocks or power limits, launch workloads, or start capture collectors.

```bash
python3 scripts/inspect_live_environment.py \
  --manifest experiment-manifest.json \
  --repo /path/to/AI-Chip \
  --output live-environment-report.json
```

The report is bound to the manifest SHA-256 and records GPU UUID, PCI Bus ID, model, memory, driver, current P-state/clocks/power limit, topology output, CPU/NUMA/memory, OS/kernel/architecture, Python/PyTorch/NCCL package metadata, nvcc release, Git commit and tracked worktree status. Sensitive host identifiers are not collected. Raw GPU UUIDs and topology remain in the local report; review before sharing.

The comparison uses exact declared fields only. It compares a single GPU model and driver version, GPU count, OS release, PyTorch package version, nvcc release and Git state. Mixed models/driver versions are unknown. Topology output is retained but marked not_comparable because the manifest topology is structured and no canonical topology equivalence algorithm is defined. Missing probes remain unknown, never zero. Tracked Git changes are hashed; untracked files are not inspected.

Attach the report to the reproduction preflight:

```bash
python3 scripts/prepare_reproduction_run.py \
  --reference reference-manifest.json \
  --target target-manifest.json \
  --config reproduction-config.json \
  --environment-report live-environment-report.json \
  --output reproduction-preflight.json
```

A report with mismatches or incomplete live evidence adds blocking reasons. The report must have a valid digest and match the target manifest SHA-256. Even a clean report does not authorize execution: live observations are point-in-time snapshots and may change before launch. Human command/protocol review, capture review and explicit execution approval remain mandatory.

## Interpretation boundaries

- The inspector is Linux/NVIDIA-oriented; missing NVIDIA tooling is reported as unknown.
- A current clock or power reading is not a sustained operating point.
- CUDA/NCCL package metadata does not prove which runtime libraries a future process will load.
- PCI Bus IDs are host-local; GPU UUIDs are identifiers, not independent physical attestation.
- No thermal stability, ECC state, MIG partitioning, container visibility or inter-host fabric health is certified by this initial version.
- No telemetry is sent anywhere. Reports are written locally and may contain hardware identifiers.
