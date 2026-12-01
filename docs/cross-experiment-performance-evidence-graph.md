# Cross-experiment performance evidence graph

Build a provenance graph from multiple reviewed performance experiment outcome
packets. This is a read-only evidence navigation and comparison tool, not a
causal discovery engine.

## Input

The input dataset is a version 1.0 JSON object with a `cases` array. Each case
contains:

- A stable unique `case_id`.
- The exact hypothesis comparison and discriminating measurement plan.
- The outcome interpretation produced by
  `interpret_performance_experiment_outcomes.py`.
- Reviewer annotations with a stable `experiment_key`, `context_key`, and
  one annotation for every evidence ID.

Each evidence annotation must explicitly assign an intervention, mechanism,
metric, evidence origin, causal role, observed direction and relation kind.
The accepted causal roles are intervention, measurement, mediator and outcome.
Directions are improved, degraded, no_change, mixed or unknown. Relation kinds
are measured_association, intervention_response and temporal_order.

## Example

```bash
python3 scripts/build_cross_experiment_performance_evidence_graph.py \
  --input reviewed-experiment-cases.json \
  --output cross-experiment-evidence-graph.json
```

## Cross-experiment comparison

Evidence is grouped only when the reviewer-assigned experiment family,
context, intervention, mechanism, metric and causal role all match exactly.
When at least two cases match, the graph reports one of:

- `directional_pattern_candidate`: all non-unknown directions agree.
- `divergent_direction_requires_context_review`: directions differ.
- `no_directional_comparison`: all directions are unknown.

A directional pattern is not proof of causality or independent replication.
Different directions are not automatically a contradiction: workload,
software, topology, sampling and measurement boundaries may differ. The graph
never averages away divergent outcomes.

## Graph semantics and safeguards

Nodes represent experiment cases, evidence, hypotheses and reviewer-assigned
references. Edges represent provenance or reviewer assertions. No edge is
automatically labeled as a discovered causal relationship.

The builder verifies comparison/plan/interpretation digest linkage, unique
case and evidence IDs, HTTPS source references, complete annotations and
cross-case source de-duplication. Reviewer keys and evidence-origin labels are
not independently verified. The graph does not verify the source contents,
physical experimental controls, or statistical independence.

The output reports zero verified causal relationships and zero verified
independent replications. It does not modify benchmark records, knowledge
catalogs, hypothesis verdicts or human decision ledgers.
