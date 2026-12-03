# Performance Research Workbench

The GitHub Pages route `/research-workbench/` is a local coordination layer
for the performance diagnosis and experiment evidence tools. It does not
replace their Python validation contracts or execute hardware experiments.

## Workflow coordination

The page links the existing stages:

1. Benchmark observation and hardware performance diagnosis.
2. Competing hypothesis comparison.
3. Discriminating measurement planning.
4. Experiment outcome interpretation and single-experiment review.
5. Cross-experiment evidence graph construction.
6. Human decision and append-only review ledger.

The six checkboxes are self-reported progress markers stored in browser
localStorage. They are not synchronized, signed, or evidence that an action
actually occurred. Reset removes only this page's checklist key.

## Cross-experiment graph explorer

Load the JSON output of:

```bash
python3 scripts/build_cross_experiment_performance_evidence_graph.py \
  --input reviewed-experiment-cases.json \
  --output cross-experiment-evidence-graph.json
```

The browser checks the report type and schema version, summary counts,
unique case/evidence/node IDs, edge endpoints, allowed comparison states,
referenced cases/evidence and the explicit zero-causal-verification and
zero-independent-replication guardrails. It supports text search and status
filtering, then exports a Markdown summary of the loaded graph and optional
research notes.

This client-side check is a display safeguard, not a cryptographic verifier.
It does not recompute dataset SHA-256, fetch source URLs, inspect raw telemetry
or validate the physical experiment. Use the Python builders and review
validators for authoritative structural and digest checks.

## Data handling

- Graph JSON is parsed in the current browser tab only.
- No graph, note or benchmark file is sent to a server.
- Checklist state is stored locally in the browser; notes are not persisted.
- Markdown export is generated locally from the currently loaded graph.
- The page never writes the production benchmark registry, evidence graph,
  hypothesis catalog or human decision ledger.

## Interpretation limits

A consistent cross-experiment direction is a review candidate, not causal
identification or independent replication. Divergent directions must remain
visible and prompt context review. Reviewer-assigned labels do not prove that
workload, software, topology, sampling windows or measurement boundaries are
equivalent.
