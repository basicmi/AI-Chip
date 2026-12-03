# Experiment Registry and Reproducibility Manifest

The v1.0 manifest is a portable, content-addressed record of one performance
experiment. It binds the source revision, hardware/software environment,
workload, predeclared protocol, run outcomes and local artifacts. It does not
execute workloads or claim that declared conditions were physically verified.

## 1. Prepare a spec

Create `experiment-spec.json` beside an `artifacts/` directory. Paths in
`artifacts[].path` are relative to the spec file's directory.

```json
{
  "schema_version": "1.0",
  "experiment_id": "decode-tp8-v1",
  "project": {
    "name": "AI Chip RD Bench",
    "repository": "basicmi/AI-Chip-RD-Bench"
  },
  "source_revision": {
    "commit_sha": "0123456789abcdef0123456789abcdef01234567",
    "dirty_worktree": false
  },
  "environment": {
    "hardware": {
      "vendor": "NVIDIA",
      "accelerator_model": "RTX 3090",
      "accelerator_count": 2,
      "topology": {"nodes": 1, "interconnect": "PCIe"}
    },
    "software": {
      "os": "Ubuntu 22.04",
      "driver": "550.90.07",
      "framework": "PyTorch 2.4.1",
      "cuda": "12.1",
      "compiler": "nvcc"
    }
  },
  "workload": {
    "model": "Example model",
    "benchmark": "decode",
    "precision": "FP16",
    "isl": 4096,
    "osl": 1024,
    "concurrency": 8
  },
  "protocol": {
    "primary_metric": "median_tpot_ms",
    "intervention": {
      "parameter": "decode_tp",
      "baseline_value": 1,
      "treatment_value": 2
    },
    "fixed_context": {
      "model": "Example model",
      "hardware": "RTX 3090 x2"
    }
  },
  "execution": {
    "status": "partial",
    "started_at": "2026-12-03T10:00:00Z",
    "finished_at": "2026-12-03T10:05:00Z",
    "runs": [
      {
        "run_id": "baseline-001",
        "condition": "baseline",
        "status": "valid",
        "metrics": {"median_tpot_ms": 42.1}
      },
      {
        "run_id": "treatment-001",
        "condition": "treatment",
        "status": "timeout",
        "reason": "Runner timeout; retain this failed attempt"
      }
    ]
  },
  "artifacts": [
    {"path": "artifacts/run.log", "kind": "log"},
    {"path": "artifacts/nsys.sqlite", "kind": "profiler_capture"},
    {"path": "artifacts/config.json", "kind": "configuration"}
  ]
}
```

Use the actual full commit SHA. If the worktree is dirty, set
`dirty_worktree: true` and provide `patch_sha256`; attach the corresponding
patch as a `source_snapshot` artifact. A dirty tree without a patch digest
is rejected.

## 2. Build and verify

```bash
python3 scripts/build_experiment_manifest.py build \
  --spec ./experiment-spec.json \
  --output ./experiment-manifest.json

python3 scripts/build_experiment_manifest.py validate \
  --manifest ./experiment-manifest.json \
  --verify-artifacts
```

The builder hashes each local artifact with SHA-256 and records its byte size.
It rejects absolute paths, parent traversal, symlinks, duplicate paths, missing
files, malformed run IDs, invalid timestamps, incomplete environment fields
and failed runs without a reason. Output must not overwrite the input spec.

The manifest itself includes a canonical SHA-256 over all fields except
`manifest_sha256`. Validation recomputes that digest; `--verify-artifacts`
also re-reads every local artifact and checks its bytes against the recorded
digest and size.

## 3. What is captured

- **Identity:** experiment ID, project/repository, source commit and dirty-tree
  declaration.
- **Environment:** accelerator vendor/model/count/topology; OS, driver,
  framework, CUDA/compiler and optional runtime/container details.
- **Workload:** model, benchmark, precision and optional sequence lengths,
  concurrency, dataset/input fingerprints.
- **Protocol:** primary metric, single-factor intervention, baseline and
  treatment values, plus fixed context.
- **Execution:** overall state, timestamps, unique run IDs, per-run condition,
  status, metrics and failure reason. Failed, timed-out, invalid and skipped
  runs remain explicit rather than disappearing from the record.
- **Artifacts:** local path, type, optional source URL, byte size and SHA-256.

## 4. Integration contract

The manifest is intended to be the stable join key for experiment outcomes,
capture bundles, cross-experiment evidence graphs and the human decision
ledger. Subsequent integration should reference `experiment_id` and
`manifest_sha256`, not mutable filenames. A new environment or protocol
revision should produce a new manifest version, not silently overwrite an
existing record.

## 5. Boundaries

- SHA-256 establishes byte identity, not correctness, provenance or completeness.
- A Git commit does not prove a clean worktree. A dirty tree needs an attached
  patch artifact and matching digest.
- Hardware, clocks, power policy, topology and software versions are declared
  unless supported by independently reviewed capture artifacts.
- Source URLs are recorded but not fetched or independently authenticated.
- The builder does not execute benchmarks, inspect devices, set clocks, or
  modify benchmark registries.
- A manifest is not an approval or causal verdict. Human review remains required.
