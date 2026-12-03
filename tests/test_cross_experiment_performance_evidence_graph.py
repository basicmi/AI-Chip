import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_cross_experiment_performance_evidence_graph import build_graph, digest


def case(case_id, evidence_id, url, direction="improved", experiment_key="decode-tpot-study"):
    comparison = {
        "report_type": "performance_hypothesis_comparison",
        "overall_verdict": "undetermined", "ranking": "none",
        "record_id": case_id,
        "hypotheses": [{"hypothesis_id": "communication", "title": "Communication wait"}]
    }
    plan = {
        "report_type": "discriminating_experiment_plan",
        "comparison_sha256": digest(comparison),
        "measurements": [{"measurement_id": "DM-01", "description": "Collective wait duration"}]
    }
    interpretation = {
        "report_type": "performance_experiment_outcome_interpretation",
        "comparison_sha256": digest(comparison), "plan_sha256": digest(plan),
        "overall_verdict": "undetermined", "reviewer": "reviewer-a",
        "measurement_outcomes": [{
            "measurement_id": "DM-01", "status": "observed",
            "observation": "Collective wait duration changed.",
            "evidence_id": evidence_id, "source_urls": [url],
            "hypothesis_assessments": {
                "communication": {"status": "supports", "rationale": "Reviewer assessment."}
            }
        }]
    }
    annotation = {
        "intervention_key": "decode-tp-4-to-8",
        "mechanism_key": "collective-wait",
        "metric_key": "median-tpot",
        "evidence_origin_key": "trace-" + case_id,
        "causal_role": "mediator",
        "observed_direction": direction,
        "relation_kind": "intervention_response"
    }
    return {
        "case_id": case_id, "comparison": comparison, "plan": plan,
        "interpretation": interpretation,
        "annotations": {"schema_version": "1.0", "experiment_key": experiment_key,
                       "context_key": "model-x:decode:tp8:isl-1024:osl-512",
                       "evidence": {evidence_id: annotation}}
    }


class CrossExperimentEvidenceGraphTests(unittest.TestCase):
    def test_consistent_direction_is_only_a_candidate(self):
        graph = build_graph({"schema_version": "1.0", "cases": [
            case("run-a", "ev-a", "https://example.org/a"),
            case("run-b", "ev-b", "https://example.org/b")
        ]})
        self.assertEqual(graph["summary"]["case_count"], 2)
        self.assertEqual(graph["summary"]["cross_experiment_comparison_count"], 1)
        row = graph["cross_experiment_comparisons"][0]
        self.assertEqual(row["status"], "directional_pattern_candidate")
        self.assertFalse(row["independent_replication_established"])
        self.assertEqual(graph["summary"]["causal_relationships_verified"], 0)

    def test_divergent_direction_is_not_silently_averaged(self):
        graph = build_graph({"schema_version": "1.0", "cases": [
            case("run-a", "ev-a", "https://example.org/a", "improved"),
            case("run-b", "ev-b", "https://example.org/b", "degraded")
        ]})
        self.assertEqual(graph["cross_experiment_comparisons"][0]["status"],
                         "divergent_direction_requires_context_review")
        self.assertEqual(graph["cross_experiment_comparisons"][0]["directions"],
                         ["degraded", "improved"])

    def test_context_mismatch_prevents_cross_case_comparison(self):
        a, b = case("run-a", "ev-a", "https://example.org/a"), case("run-b", "ev-b", "https://example.org/b")
        b["annotations"]["context_key"] = "different-context"
        graph = build_graph({"schema_version": "1.0", "cases": [a, b]})
        self.assertEqual(graph["cross_experiment_comparisons"], [])

    def test_duplicate_source_and_evidence_are_rejected(self):
        a, b = case("run-a", "ev-a", "https://example.org/shared"), case("run-b", "ev-b", "https://example.org/shared")
        with self.assertRaisesRegex(ValueError, "Source URL reused"):
            build_graph({"schema_version": "1.0", "cases": [a, b]})
        a, b = case("run-a", "ev-shared", "https://example.org/a"), case("run-b", "ev-shared", "https://example.org/b")
        with self.assertRaisesRegex(ValueError, "Duplicate evidence_id"):
            build_graph({"schema_version": "1.0", "cases": [a, b]})

    def test_digest_mismatch_and_missing_annotation_rejected(self):
        a = case("run-a", "ev-a", "https://example.org/a")
        a["plan"]["comparison_sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "Plan/comparison digest"):
            build_graph({"schema_version": "1.0", "cases": [a]})
        a = case("run-a", "ev-a", "https://example.org/a")
        a["annotations"]["evidence"] = {}
        with self.assertRaisesRegex(ValueError, "needs reviewer annotation"):
            build_graph({"schema_version": "1.0", "cases": [a]})

    def test_unknown_annotation_fields_and_causal_roles_rejected(self):
        a = case("run-a", "ev-a", "https://example.org/a")
        a["annotations"]["evidence"]["ev-a"]["causal_role"] = "cause"
        with self.assertRaisesRegex(ValueError, "causal_role"):
            build_graph({"schema_version": "1.0", "cases": [a]})
        a = case("run-a", "ev-a", "https://example.org/a")
        a["annotations"]["evidence"]["ev-a"]["free_text_claim"] = "causes"
        with self.assertRaisesRegex(ValueError, "incomplete or unknown"):
            build_graph({"schema_version": "1.0", "cases": [a]})


if __name__ == "__main__":
    unittest.main()
