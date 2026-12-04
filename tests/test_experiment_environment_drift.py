import copy
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_experiment_manifest import spec
from build_experiment_manifest import build_manifest
from compare_experiment_environment import compare, REVIEW_FIELDS


class DriftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = spec()
        self.a["artifacts"] = []
        self.b = copy.deepcopy(self.a)

    def report(self, path=None):
        return compare(build_manifest(self.a, self.root),
                       build_manifest(self.b, self.root), path)

    def test_missing_fields_never_certify_match(self):
        result = self.report()
        self.assertEqual(result["status"], "insufficient_declared_context")
        self.assertFalse(result["physical_controls_verified"])
        self.assertGreater(result["counts"]["unknown"], 0)

    def test_declared_complete_match(self):
        for path in REVIEW_FIELDS:
            for source in (self.a, self.b):
                parent = source
                for key in path[:-1]:
                    parent = parent.setdefault(key, {})
                parent[path[-1]] = "fixture"
        self.assertEqual(self.report()["status"], "declared_conditions_match")

    def test_driver_drift(self):
        self.b["environment"]["software"]["driver"] = "different"
        result = self.report()
        self.assertEqual(result["status"], "unexpected_drift_detected")
        self.assertEqual(result["counts"]["unexpected_drift"], 1)

    def test_expected_intervention_and_extra_drift(self):
        path = ["environment", "hardware", "accelerator_count"]
        for source in (self.a, self.b):
            source["protocol"]["intervention"] = {
                "parameter": ".".join(path), "baseline_value": 2, "treatment_value": 4}
        self.b["environment"]["hardware"]["accelerator_count"] = 4
        self.b["environment"]["software"]["driver"] = "different"
        result = self.report(path)
        self.assertEqual(result["counts"]["declared_intervention"], 1)
        self.assertEqual(result["counts"]["unexpected_drift"], 1)

    def test_cannot_exempt_unmatched_protocol(self):
        self.b["environment"]["hardware"]["accelerator_count"] = 4
        with self.assertRaisesRegex(ValueError, "Protocol parameter"):
            self.report(["environment", "hardware", "accelerator_count"])

    def test_missing_field_not_zero(self):
        self.a["workload"]["seed"] = 0
        result = self.report()
        row = next(x for x in result["fields"] if x["path"] == ["workload", "seed"])
        self.assertEqual(row["status"], "unknown")
        self.assertEqual(row["baseline"], 0)
        self.assertFalse(row["treatment_present"])

    def test_tampered_manifest_rejected(self):
        a = build_manifest(self.a, self.root)
        b = build_manifest(self.b, self.root)
        b["workload"]["precision"] = "different"
        with self.assertRaisesRegex(ValueError, "Manifest SHA-256"):
            compare(a, b)


if __name__ == "__main__":
    unittest.main()
