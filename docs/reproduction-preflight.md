# Reproduction preflight

Prepare a review packet without executing workloads. Provide the reference manifest and a new target manifest (new experiment ID, execution status not_run, empty runs and no execution timestamps). All registered artifact files must be present relative to their respective manifest directories.

Create config.json with schema_version "1.0", reference_manifest_sha256 and target_manifest_sha256 from those manifests, reviewer, purpose, repetitions_per_condition (2–100), timeout_seconds (1–86400), and commands containing baseline and treatment argv arrays. Commands are analyst-supplied descriptions, not executed or interpreted by this tool. Do not include credentials.

```bash
python3 scripts/prepare_reproduction_run.py --reference reference.json --target target.json --config config.json --output preflight.json
```

The packet rehashes registered artifacts, compares declared conditions, flags drift and missing context, checks reference execution status and valid repetition counts, and proposes alternating baseline/treatment runs with unique IDs within the packet. Dirty worktrees require separate review. The conservative gate blocks references with any nonvalid run or insufficient valid repetitions; it does not delete those runs.

A ready_for_manual_preflight_review status is not permission to execute. Live hardware/software inspection, command-to-protocol alignment, capture configuration and explicit execution approval always remain outstanding. There is no subprocess execution, timeout enforcement, retry, GPU inspection, hardware configuration change or capture orchestration. No new result manifest is generated. Empty artifact inventories verify no bytes; completeness is not established. Timeout is only a proposed parameter. Existing output files are never overwritten.
