# Performance experiment outcome interpretation

Interpret externally supplied outcomes from a discriminating measurement plan.
This is an evidence review packet, not a benchmark runner or causal engine.

## Example

```bash
python3 scripts/interpret_performance_experiment_outcomes.py \
  --comparison hypothesis-comparison.json \
  --plan discriminating-plan.json \
  --submission outcome-submission.json \
  --output outcome-review.json
```

The submission binds the exact comparison and plan using canonical SHA-256
digests, identifies a reviewer and review source, and supplies one outcome per
collected measurement. Each outcome includes a unique evidence ID, source URLs,
an observation, and an explicit assessment for every hypothesis:
`supports`, `weakens`, `inconclusive`, or `not_measured`.

A missing measurement must be reported as `not_collected`, with every
hypothesis marked `not_measured`. The tool does not infer directional
assessments from free text. Duplicate measurements and reused source URLs are
rejected. Distinct URLs do not prove independent experiments.

## Optional Bayesian update

Bayesian updating is opt-in. Supply positive prior weights for every
hypothesis, a prior source and rationale, and for each evidence item a
likelihood in (0, 1] for every hypothesis, plus a calibration source and
method. The posterior is normalized in log space.

Each Bayesian evidence item must have a unique `independence_group`. This is a
submitter assertion that the evidence items are conditionally independent; the
tool rejects repeated group labels but cannot verify the assumption. Bayesian
evidence cannot reuse source URLs already included in descriptive outcomes.
Likelihoods and priors are not estimated or calibrated by this tool. Without
appropriate empirical calibration, do not use the posterior as an objective
confidence score.

The report preserves mixed evidence, reviewer rationale, provenance and
limitations. It leaves the overall verdict undetermined and does not select a
hypothesis, attribute causality, promote knowledge or modify the review ledger.
Human review and the existing append-only performance decision ledger remain
separate steps.
