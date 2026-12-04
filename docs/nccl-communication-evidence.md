# NCCL communication evidence

Import one existing standard nccl-tests text table per registered experiment run. The importer does not launch MPI, NCCL or GPU workloads.

Register the raw log in the experiment spec artifacts array before building the manifest, for example:

```json
{"path":"artifacts/all-reduce.log","kind":"benchmark_output","run_id":"baseline-001","collective":"all_reduce","ranks":4}
```

The run must be registered and attempted. Use a separate log for each repetition. The collective and rank count are operator declarations; the importer does not infer rank placement from the table.

```bash
python3 scripts/import_nccl_communication_evidence.py \
  --manifest experiment-manifest.json \
  --log artifacts/all-reduce.log --run-id baseline-001 \
  --collective all_reduce --ranks 4 --output communication-evidence.json
```

The supported layout has size, count, type, reduction operation, root and two groups of time (microseconds), algorithm bandwidth (decimal GB/s), bus bandwidth (decimal GB/s) and wrong-value count. Both in-place and out-of-place measurements are preserved. Unsupported layouts, duplicate rows and nonfinite values are rejected. Missing correctness summaries or N/A wrong-value counts are incomplete evidence, not zero errors. Nonzero wrong-value counts or summary errors are invalid correctness. Failed/timeout runs are not promoted to valid runs.

The packet binds the manifest digest, run ID and exact registered log SHA-256 after checking all registered artifacts. The packet has its own digest. The tool does not independently authenticate logs or verify correctness, rank placement, physical routes, clock alignment or runtime connectivity. Bus bandwidth is a collective-normalized quantity, not a physical link utilization measurement. No benchmark registry mutation or performance ranking is performed.

Synthetic tests exercise the supported layout; compatibility with other nccl-tests versions and actual cluster logs requires field validation.
