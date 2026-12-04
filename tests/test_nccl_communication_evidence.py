import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_experiment_manifest import spec
from build_experiment_manifest import build_manifest
from import_nccl_communication_evidence import parse_table, import_evidence

LOG = """# size count type redop root time algbw busbw #wrong time algbw busbw #wrong
1024 256 float sum -1 10.0 0.10 0.15 0 11.0 0.09 0.14 0
2048 512 float sum -1 12.0 0.17 0.25 0 13.0 0.16 0.24 0
# Out of bounds values : 0 OK
"""


class CommunicationEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = spec()
        self.data["artifacts"] = [{"path":"nccl.log","kind":"benchmark_output",
                                   "run_id":"baseline-001","collective":"all_reduce","ranks":4}]

    def load(self, log=LOG, run="baseline-001"):
        (self.root / "nccl.log").write_text(log)
        self.data["artifacts"][0]["run_id"] = run
        manifest = build_manifest(self.data, self.root)
        return import_evidence(manifest, self.root, "nccl.log", run, "all_reduce", 4)

    def test_preserves_both_modes_and_units(self):
        packet = self.load()
        self.assertEqual(packet["status"], "reported_correctness_passed")
        self.assertEqual(packet["rows"][0]["out_of_place"]["time_us"], 10)
        self.assertEqual(packet["rows"][0]["in_place"]["bus_bandwidth_GBps"], .14)
        self.assertFalse(packet["physical_path_verified"])

    def test_wrong_values_block(self):
        self.assertEqual(self.load(LOG.replace("0.15 0", "0.15 1"))["status"], "invalid_correctness")

    def test_missing_summary_is_incomplete(self):
        self.assertEqual(self.load(LOG.split("# Out")[0])["status"], "incomplete_correctness_evidence")

    def test_unchecked_values_are_not_zero(self):
        self.assertEqual(self.load(LOG.replace("0.15 0", "0.15 N/A"))["status"], "incomplete_correctness_evidence")

    def test_timeout_preserved(self):
        self.assertEqual(self.load(run="treatment-001")["status"], "run_not_valid")

    def test_nonfinite_and_duplicate_rows_rejected(self):
        with self.assertRaises(ValueError):
            parse_table(LOG.replace("10.0", "nan"))
        with self.assertRaisesRegex(ValueError, "Duplicate rows"):
            parse_table(LOG.replace("2048 512", "1024 256"))

    def test_artifact_tamper_rejected(self):
        (self.root / "nccl.log").write_text(LOG)
        manifest = build_manifest(self.data, self.root)
        (self.root / "nccl.log").write_text(LOG + "# changed")
        with self.assertRaisesRegex(ValueError, "Artifact bytes"):
            import_evidence(manifest, self.root, "nccl.log", "baseline-001", "all_reduce", 4)

    def test_wrong_rank_declaration_rejected(self):
        (self.root / "nccl.log").write_text(LOG)
        manifest = build_manifest(self.data, self.root)
        with self.assertRaisesRegex(ValueError, "collective/rank"):
            import_evidence(manifest, self.root, "nccl.log", "baseline-001", "all_reduce", 8)


if __name__ == "__main__":
    unittest.main()
