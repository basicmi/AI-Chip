import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_experiment_manifest import build_manifest, validate_manifest, digest


def spec():
    return {
        "schema_version": "1.0",
        "experiment_id": "decode-tp8-v1",
        "project": {"name": "AI Chip RD Bench", "repository": "basicmi/AI-Chip-RD-Bench"},
        "source_revision": {"commit_sha": "a" * 40, "dirty_worktree": False},
        "environment": {
            "hardware": {"vendor": "NVIDIA", "accelerator_model": "RTX 3090", "accelerator_count": 2,
                         "topology": {"nodes": 1, "interconnect": "PCIe"}},
            "software": {"os": "Ubuntu 22.04", "driver": "550.90.07", "framework": "PyTorch 2.4.1",
                         "cuda": "12.1", "compiler": "nvcc"}
        },
        "workload": {"model": "Fixture Model", "benchmark": "decode", "precision": "FP16",
                     "isl": 4096, "osl": 1024, "concurrency": 8},
        "protocol": {"primary_metric": "median_tpot_ms",
                     "intervention": {"parameter": "decode_tp", "baseline_value": 1, "treatment_value": 2},
                     "fixed_context": {"model": "Fixture Model", "hardware": "RTX 3090 x2"}},
        "execution": {"status": "partial", "started_at": "2026-12-03T10:00:00Z",
                      "finished_at": "2026-12-03T10:05:00Z",
                      "runs": [
                          {"run_id": "baseline-001", "condition": "baseline", "status": "valid",
                           "started_at": "2026-12-03T10:00:00Z", "finished_at": "2026-12-03T10:01:00Z",
                           "metrics": {"median_tpot_ms": 42.1}},
                          {"run_id": "treatment-001", "condition": "treatment", "status": "timeout",
                           "reason": "CI synthetic timeout"}
                      ]},
        "artifacts": [{"path": "artifacts/run.log", "kind": "log"},
                      {"path": "artifacts/config.json", "kind": "configuration",
                       "source_url": "https://example.org/config"}]
    }


class ExperimentManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "artifacts").mkdir()
        (self.root / "artifacts" / "run.log").write_text("synthetic run log\n", encoding="utf-8")
        (self.root / "artifacts" / "config.json").write_text('{"fixture":true}\n', encoding="utf-8")

    def build(self, source=None):
        return build_manifest(source or spec(), self.root)

    def test_builds_manifest_with_artifact_hashes_and_round_trips(self):
        manifest = self.build()
        self.assertEqual(manifest["manifest_type"], "ai_chip_experiment_reproducibility_manifest")
        self.assertEqual(manifest["experiment_id"], "decode-tp8-v1")
        self.assertEqual(len(manifest["manifest_sha256"]), 64)
        self.assertEqual(manifest["artifacts"][0]["sha256"],
                         hashlib.sha256(b"synthetic run log\n").hexdigest())
        self.assertTrue(validate_manifest(manifest, self.root, verify_artifacts=True))

    def test_detects_artifact_tampering(self):
        manifest = self.build()
        (self.root / "artifacts" / "run.log").write_text("changed\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Artifact bytes do not match"):
            validate_manifest(manifest, self.root, verify_artifacts=True)

    def test_detects_manifest_tampering(self):
        manifest = self.build()
        manifest["environment"]["hardware"]["accelerator_count"] = 8
        with self.assertRaisesRegex(ValueError, "Manifest SHA-256 mismatch"):
            validate_manifest(manifest)

    def test_rejects_dirty_worktree_without_patch_digest(self):
        data = spec()
        data["source_revision"]["dirty_worktree"] = True
        with self.assertRaisesRegex(ValueError, "patch_sha256"):
            self.build(data)

    def test_rejects_duplicate_run_ids(self):
        data = spec()
        data["execution"]["runs"].append(copy.deepcopy(data["execution"]["runs"][0]))
        with self.assertRaisesRegex(ValueError, "unique"):
            self.build(data)

    def test_rejects_failed_run_without_reason(self):
        data = spec()
        data["execution"]["runs"][1].pop("reason")
        with self.assertRaisesRegex(ValueError, "require a reason"):
            self.build(data)

    def test_rejects_parent_traversal_and_duplicate_artifacts(self):
        data = spec()
        data["artifacts"][0]["path"] = "../outside.log"
        with self.assertRaisesRegex(ValueError, "must be relative"):
            self.build(data)
        data = spec()
        data["artifacts"].append(copy.deepcopy(data["artifacts"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate artifact"):
            self.build(data)

    def test_rejects_symlink_artifacts(self):
        target = self.root / "outside.log"
        target.write_text("outside", encoding="utf-8")
        link = self.root / "artifacts" / "linked.log"
        link.symlink_to(target)
        data = spec()
        data["artifacts"] = [{"path": "artifacts/linked.log", "kind": "log"}]
        with self.assertRaisesRegex(ValueError, "symlinks"):
            self.build(data)

    def test_rejects_nonfinite_metric_payload(self):
        data = spec()
        data["execution"]["runs"][0]["metrics"] = {"median_tpot_ms": float("nan")}
        with self.assertRaisesRegex(ValueError, "Out of range float values"):
            self.build(data)


if __name__ == "__main__":
    unittest.main()
