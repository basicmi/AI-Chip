# Experiment environment drift

Compare two v1.0 experiment manifests without executing either experiment.

```bash
python3 scripts/compare_experiment_environment.py --baseline baseline.json --treatment treatment.json --output drift.json
```

The tool validates both manifest digests, then compares project, source revision, environment, workload and protocol declarations. Fields are classified as match, unknown, unexpected_drift or declared_intervention. Missing values are not zero; optional review fields for clock/power policy, compiler, firmware, dataset digest, measurement boundary and random seed remain unknown even when absent from both inputs.

To exempt a single intended intervention, both protocols must declare the same parameter and baseline/treatment values. The parameter must be the full dotted path, and actual field values must match the declared values exactly:

```bash
python3 scripts/compare_experiment_environment.py --baseline baseline.json --treatment treatment.json --intervention-path '["environment","hardware","accelerator_count"]' --output drift.json
```

For this example, both protocols must name environment.hardware.accelerator_count and specify the actual baseline/treatment counts. Other changes remain visible. Legacy short parameter names are not automatically mapped; omit the exemption or explicitly prepare a new protocol version. Arrays are atomic; no fuzzy matching or unit conversion is applied.

The report is descriptive, not an approval gate. A matching declaration is not evidence of actual physical controls, reproducibility, statistical significance or causality. Artifact bytes, execution outcomes and unrecorded conditions are outside this comparison. The optional review field set is not exhaustive. Output never overwrites existing files.
