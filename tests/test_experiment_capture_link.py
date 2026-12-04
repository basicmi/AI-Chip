import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_experiment_manifest import spec
from build_experiment_manifest import build_manifest, file_digest
from link_experiment_capture import link_capture


class CaptureLinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "capture").mkdir()
        (self.root / "trace.json").write_text("{}")
        (self.root / "capture/result.json").write_text("{}")
        sha, size = file_digest(self.root / "trace.json")
        out_sha, out_size = file_digest(self.root / "capture/result.json")
        self.report = {
            "schema_version": "1.0", "generated_by": "scripts/run_capture_harness.py",
            "run_id": "baseline-001",
            "inputs": [{"source_format": "opentelemetry_otlp_json", "artifact": "trace.json",
                        "source_url": "https://example.org/trace", "sha256": sha, "size_bytes": size}],
            "outputs": ["result.json"],
            "artifacts": [{"file": "result.json", "sha256": out_sha, "size_bytes": out_size}]
        }
        self.spec = spec()
        self.spec["artifacts"] = [
            {"path": "trace.json", "kind": "raw_trace", "source_url": "https://example.org/trace"},
            {"path": "capture/result.json", "kind": "other"},
            {"path": "capture/capture-report.json", "kind": "log"}
        ]

    def manifest(self):
        (self.root / "capture/capture-report.json").write_text(json.dumps(self.report))
        return build_manifest(self.spec, self.root)

    def link(self):
        return link_capture(self.manifest(), self.root, "capture/capture-report.json")

    def test_matching_capture(self):
        result = self.link()
        self.assertEqual(result["status"], "declared_link_verified")
        self.assertEqual(result["run_id"], "baseline-001")
        self.assertFalse(result["physical_identity_verified"])

    def test_unknown_run(self):
        self.report["run_id"] = "unknown"
        with self.assertRaisesRegex(ValueError, "run ID"):
            self.link()

    def test_raw_source_mismatch(self):
        self.report["inputs"][0]["source_url"] = "https://example.org/other"
        with self.assertRaisesRegex(ValueError, "registered capture input"):
            self.link()

    def test_output_mismatch(self):
        self.report["artifacts"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "registered capture output"):
            self.link()

    def test_modified_bytes(self):
        manifest = self.manifest()
        (self.root / "trace.json").write_text("changed")
        with self.assertRaisesRegex(ValueError, "Artifact bytes"):
            link_capture(manifest, self.root, "capture/capture-report.json")

    def test_unsupported_input_explicitly_partial(self):
        self.report["inputs"].append({"source_format": "opentelemetry_otlp_json_batches"})
        result = self.link()
        self.assertEqual(result["status"], "partial_input_verification")

    def test_failed_run_preserved(self):
        self.report["run_id"] = "treatment-001"
        self.assertEqual(self.link()["run_status"], "timeout")


if __name__ == "__main__":
    unittest.main()
