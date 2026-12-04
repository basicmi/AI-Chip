import copy
import tempfile
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_experiment_manifest import spec
from build_experiment_manifest import build_manifest
from compare_experiment_environment import REVIEW_FIELDS
from prepare_reproduction_run import prepare


class ReproductionPreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = spec()
        self.a["artifacts"] = []
        for path in REVIEW_FIELDS:
            obj = self.a
            for key in path[:-1]:
                obj = obj.setdefault(key, {})
            obj[path[-1]] = "fixture"
        self.a["execution"] = {"status": "completed", "runs": [
            {"run_id": f"{condition}-{i}", "condition": condition, "status": "valid"}
            for condition in ("baseline", "treatment") for i in range(2)]}
        self.b = copy.deepcopy(self.a)
        self.b["experiment_id"] = "reproduction-001"
        self.b["execution"] = {"status": "not_run", "runs": []}

    def inputs(self):
        a = build_manifest(self.a, self.root)
        b = build_manifest(self.b, self.root)
        c = {"schema_version": "1.0", "reference_manifest_sha256": a["manifest_sha256"],
             "target_manifest_sha256": b["manifest_sha256"], "reviewer": "fixture",
             "purpose": "Synthetic test", "repetitions_per_condition": 2, "timeout_seconds": 60,
             "commands": {"baseline": ["fixture", "--tp", "1"], "treatment": ["fixture", "--tp", "2"]}}
        return a, b, c

    def report(self):
        return prepare(*self.inputs(), self.root, self.root)

    def test_clean_preflight_never_authorizes_execution(self):
        report = self.report()
        self.assertEqual(report["status"], "ready_for_manual_preflight_review")
        self.assertFalse(report["execution_authorized"])
        self.assertFalse(report["live_environment_verified"])
        self.assertEqual(len(report["schedule"]), 4)
        self.assertTrue(all(x["status"] == "not_run" for x in report["schedule"]))
        self.assertEqual(len({x["run_id"] for x in report["schedule"]}), 4)

    def test_drift_blocks(self):
        self.b["environment"]["software"]["driver"] = "different"
        self.assertIn("unexpected_declared_environment_drift", self.report()["blockers"])

    def test_missing_context_blocks(self):
        del self.b["protocol"]["random_seed"]
        self.assertIn("missing_declared_environment_context", self.report()["blockers"])

    def test_failed_reference_blocks(self):
        self.a["execution"]["runs"][0].update(status="timeout", reason="fixture")
        report = self.report()
        self.assertIn("reference_contains_nonvalid_runs", report["blockers"])
        self.assertIn("reference_valid_runs_insufficient:baseline", report["blockers"])

    def test_digest_mismatch(self):
        a, b, c = self.inputs()
        c["target_manifest_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            prepare(a, b, c, self.root, self.root)

    def test_target_must_not_be_executed(self):
        self.b["execution"] = copy.deepcopy(self.a["execution"])
        with self.assertRaisesRegex(ValueError, "unexecuted"):
            self.report()

    def test_rejects_shell_string(self):
        a, b, c = self.inputs()
        c["commands"]["baseline"] = "fixture --tp 1"
        with self.assertRaisesRegex(ValueError, "argv arrays"):
            prepare(a, b, c, self.root, self.root)

    def test_live_environment_mismatch_blocks_preflight(self):
        a, b, c = self.inputs()
        report = {"schema_version":"1.0","report_type":"live_environment_inspection",
                  "manifest_sha256":b["manifest_sha256"],
                  "comparison":{"counts":{"mismatch":1,"unknown":0,"not_comparable":0}}}
        from build_experiment_manifest import digest
        report["report_sha256"] = digest(report)
        result = prepare(a, b, c, self.root, self.root, report)
        self.assertIn("live_environment_mismatch_detected", result["blockers"])

    def test_live_environment_report_must_bind_to_target_manifest(self):
        a, b, c = self.inputs()
        report = {"schema_version":"1.0","report_type":"live_environment_inspection",
                  "manifest_sha256":"wrong",
                  "comparison":{"counts":{"mismatch":0,"unknown":0,"not_comparable":0}}}
        from build_experiment_manifest import digest
        report["report_sha256"] = digest(report)
        with self.assertRaisesRegex(ValueError, "not bound to target"):
            prepare(a, b, c, self.root, self.root, report)

    def test_invalid_timeout_and_repetitions(self):
        for key, value in (("timeout_seconds", 0), ("repetitions_per_condition", True)):
            a, b, c = self.inputs()
            c[key] = value
            with self.assertRaises(ValueError):
                prepare(a, b, c, self.root, self.root)


if __name__ == "__main__":
    unittest.main()
