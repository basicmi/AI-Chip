import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from test_experiment_manifest import spec
from build_experiment_manifest import build_manifest
from inspect_live_environment import collect_environment, compare_declared, inspect


GPU = "0, GPU-aaaa1111, NVIDIA RTX 3090, 00000000:41:00.0, 24576, 550.90.07, P0, 1800, 9751, 350\n1, GPU-bbbb2222, NVIDIA RTX 3090, 00000000:42:00.0, 24576, 550.90.07, P0, 1800, 9751, 350\n"


class LiveEnvironmentInspectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.os_release = self.root / "os-release"
        self.os_release.write_text('PRETTY_NAME="Ubuntu 22.04.5 LTS"\n')
        self.manifest_spec = spec()
        self.manifest_spec["artifacts"] = []
        self.manifest_spec["environment"]["hardware"]["accelerator_model"] = "NVIDIA RTX 3090"
        self.manifest_spec["environment"]["hardware"]["accelerator_count"] = 2
        self.manifest_spec["environment"]["software"]["os"] = "Ubuntu 22.04.5 LTS"
        self.manifest_spec["environment"]["software"]["driver"] = "550.90.07"
        self.manifest_spec["source_revision"]["commit_sha"] = "a" * 40
        self.manifest_spec["source_revision"]["dirty_worktree"] = False

    def probe(self, argv, timeout=5):
        key = argv[0]
        if key == "nvidia-smi" and argv[1] == "--query-gpu,index,uuid,name,pci.bus_id,memory.total,driver_version,pstate,clocks.gr,clocks.mem,power.limit":
            return {"available": True, "returncode": 0, "stdout": GPU, "stderr": ""}
        if key == "nvidia-smi":
            return {"available": True, "returncode": 0, "stdout": "GPU0 GPU1\n", "stderr": ""}
        if key == "nvcc":
            return {"available": True, "returncode": 0, "stdout": "Cuda compilation tools, release 12.4, V12.4.1", "stderr": ""}
        if key == "git" and "rev-parse" in argv:
            return {"available": True, "returncode": 0, "stdout": "a" * 40 + "\n", "stderr": ""}
        if key == "git" and "status" in argv:
            return {"available": True, "returncode": 0, "stdout": "", "stderr": ""}
        if key == "git" and "diff" in argv:
            return {"available": True, "returncode": 0, "stdout": "", "stderr": ""}
        return {"available": False, "returncode": None, "stdout": "", "stderr": "not installed"}

    def test_collects_gpu_identity_topology_and_host(self):
        data = collect_environment(self.root, self.probe, self.os_release)
        self.assertEqual(data["gpu"]["device_count"], 2)
        self.assertEqual(data["gpu"]["models"], ["NVIDIA RTX 3090"])
        self.assertEqual(data["gpu"]["devices"][0]["uuid"], "GPU-aaaa1111")
        self.assertIn("GPU0", data["gpu"]["topology_raw"])
        self.assertEqual(data["host"]["os"], "Ubuntu 22.04.5 LTS")

    def test_driver_mismatch_detected(self):
        manifest = build_manifest(self.manifest_spec, self.root)
        data = collect_environment(self.root, self.probe, self.os_release)
        data["gpu"]["driver_versions"] = ["570.00"]
        result = compare_declared(manifest, data)
        row = next(x for x in result["checks"] if x["path"] == "environment.software.driver")
        self.assertEqual(row["status"], "mismatch")
        self.assertEqual(result["status"], "mismatch_detected")

    def test_missing_gpu_is_unknown_not_zero(self):
        manifest = build_manifest(self.manifest_spec, self.root)
        def missing(argv, timeout=5):
            if argv[0] == "nvidia-smi":
                return {"available": False, "returncode": None, "stdout": "", "stderr": "missing"}
            return self.probe(argv, timeout)
        data = collect_environment(self.root, missing, self.os_release)
        result = compare_declared(manifest, data)
        row = next(x for x in result["checks"] if x["path"] == "environment.hardware.accelerator_count")
        self.assertEqual(row["status"], "unknown")
        self.assertNotEqual(row["observed"], 0)

    def test_mixed_gpu_models_are_not_falsely_matched(self):
        manifest = build_manifest(self.manifest_spec, self.root)
        data = collect_environment(self.root, self.probe, self.os_release)
        data["gpu"]["models"] = ["NVIDIA RTX 3090", "NVIDIA RTX 4090"]
        result = compare_declared(manifest, data)
        row = next(x for x in result["checks"] if x["path"] == "environment.hardware.accelerator_model")
        self.assertEqual(row["status"], "unknown")

    def test_topology_is_retained_but_not_semantically_compared(self):
        manifest = build_manifest(self.manifest_spec, self.root)
        data = collect_environment(self.root, self.probe, self.os_release)
        result = compare_declared(manifest, data)
        row = next(x for x in result["checks"] if x["path"] == "environment.hardware.topology")
        self.assertEqual(row["status"], "not_comparable")

    def test_dirty_tracked_worktree_is_detected(self):
        def dirty(argv, timeout=5):
            if argv[0] == "git" and "status" in argv:
                return {"available": True, "returncode": 0, "stdout": " M src/kernel.c\n", "stderr": ""}
            if argv[0] == "git" and "diff" in argv:
                return {"available": True, "returncode": 0, "stdout": "diff --git ...", "stderr": ""}
            return self.probe(argv, timeout)
        data = collect_environment(self.root, dirty, self.os_release)
        self.assertTrue(data["repository"]["dirty_tracked_worktree"])
        self.assertEqual(len(data["repository"]["tracked_diff_sha256"]), 64)
        self.assertFalse(data["repository"]["untracked_files_checked"])

    def test_report_is_read_only_and_manifest_bound(self):
        manifest = build_manifest(self.manifest_spec, self.root)
        report = inspect(manifest, self.root, self.probe, self.os_release)
        self.assertEqual(report["manifest_sha256"], manifest["manifest_sha256"])
        self.assertFalse(report["execution_authorized"])
        self.assertFalse(report["hardware_modified"])
        self.assertEqual(len(report["report_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
