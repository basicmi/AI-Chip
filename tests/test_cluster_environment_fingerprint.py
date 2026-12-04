import copy
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_experiment_manifest import spec
from build_experiment_manifest import build_manifest, digest
from aggregate_cluster_environment import aggregate


def node_report(manifest, node, driver="550.90.07", count=2):
    observed = {
        "host": {"os":"Ubuntu 22.04.5 LTS", "kernel":"6.8.0", "architecture":"x86_64"},
        "gpu": {"device_count":count, "models":["NVIDIA RTX 3090"],
                "driver_versions":[driver], "topology_raw":"GPU0 GPU1"},
        "software":{"python":"3.12.1","torch":"2.4.1","nccl_package":"2.23.4","nvcc_release":"12.4"},
        "network":{"rdma_link_raw":"link mlx5_0/1 state ACTIVE"},
        "clock_sync":{"chrony_tracking_raw":"Leap status     : Normal"}
    }
    report = {"schema_version":"1.0","report_type":"live_environment_inspection",
              "experiment_id":manifest["experiment_id"],"manifest_sha256":manifest["manifest_sha256"],
              "node_id":node,"observed":observed,"comparison":{"status":"insufficient_live_evidence"}}
    report["report_sha256"] = digest(report)
    return report


class ClusterEnvironmentFingerprintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        spec_data = spec()
        spec_data["artifacts"] = []
        self.manifest = build_manifest(spec_data, self.root)
        self.a = node_report(self.manifest, "node-a")
        self.b = node_report(self.manifest, "node-b")

    def test_consistent_cluster_fingerprint(self):
        result = aggregate(self.manifest, [self.a,self.b], ["node-a","node-b"])
        self.assertEqual(result["status"], "declared_cluster_fingerprint_consistent")
        self.assertEqual(len(result["cluster_fingerprint_sha256"]), 64)
        self.assertFalse(result["cross_node_connectivity_verified"])
        self.assertIn("node-a", result["network_evidence_by_node"])

    def test_driver_drift_detected(self):
        self.b = node_report(self.manifest, "node-b", driver="570.00")
        result = aggregate(self.manifest, [self.a,self.b], ["node-a","node-b"])
        self.assertEqual(result["status"], "inconsistent_cluster_environment")
        self.assertIn("driver_versions", result["inconsistent_fields"])

    def test_missing_node_is_unknown(self):
        result = aggregate(self.manifest, [self.a], ["node-a","node-b"])
        self.assertEqual(result["status"], "incomplete_cluster_evidence")
        self.assertEqual(result["missing_nodes"], ["node-b"])

    def test_manifest_binding_required(self):
        wrong = copy.deepcopy(self.b)
        wrong["manifest_sha256"] = "0" * 64
        wrong["report_sha256"] = digest({k:v for k,v in wrong.items() if k != "report_sha256"})
        with self.assertRaisesRegex(ValueError, "different experiment manifest"):
            aggregate(self.manifest, [self.a,wrong], ["node-a","node-b"])

    def test_report_digest_tamper_rejected(self):
        bad = copy.deepcopy(self.a)
        bad["observed"]["gpu"]["device_count"] = 4
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            aggregate(self.manifest, [bad,self.b], ["node-a","node-b"])

    def test_duplicate_node_rejected(self):
        duplicate = node_report(self.manifest, "node-a")
        with self.assertRaisesRegex(ValueError, "Duplicate node"):
            aggregate(self.manifest, [self.a,duplicate], ["node-a","node-b"])

    def test_unexpected_node_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unexpected node"):
            aggregate(self.manifest, [self.a,self.b], ["node-a","node-c"])


if __name__ == "__main__":
    unittest.main()
