# Experiment capture integration

Run the existing offline capture harness first, using a run ID registered in the experiment spec. Register the raw inputs (OTLP JSON as raw_trace, Nsight SQLite as profiler_capture, DCGM JSON as telemetry), with the same source URLs used by the harness. Register capture-report.json and every generated output as artifacts. Build the experiment manifest with all paths relative to its directory.

Then run:

```bash
python3 scripts/link_experiment_capture.py --manifest experiment-manifest.json --capture-report capture/capture-report.json --output capture-link.json
```

The link builder validates the manifest and rehashes its registered files. It checks run identity, input filename/kind/hash/size/source URL, and the capture report's output inventory against the registered files. It writes a new link packet with experiment ID, run ID, manifest digest, capture report digest and link digest. Existing output files are not overwritten.

Single-file OTLP, Nsight and DCGM inputs are supported. Batch OTLP directories and operator identity maps are explicitly partial verification, not verified inputs. The harness does not inventory every auxiliary configuration (such as clock anchors or category maps); register these separately where available. Matching declared run IDs and bytes does not prove simultaneous physical capture, common GPU identity, measurement validity or causal attribution. Failed and timed-out runs remain visible. No collector or workload is executed by this tool.
