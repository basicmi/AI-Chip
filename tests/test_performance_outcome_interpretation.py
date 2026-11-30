import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from interpret_performance_experiment_outcomes import interpret
from review_performance_experiment_evidence import digest


def fixtures():
    comparison = {
        "report_type": "performance_hypothesis_comparison",
        "record_id": "record-1", "overall_verdict": "undetermined", "ranking": "none",
        "hypotheses": [
            {"hypothesis_id": "compute", "title": "Compute", "evidence_state": "no_direct_diagnostic_evidence"},
            {"hypothesis_id": "comm", "title": "Communication", "evidence_state": "no_direct_diagnostic_evidence"}
        ]
    }
    plan = {
        "report_type": "discriminating_experiment_plan",
        "comparison_sha256": digest(comparison),
        "execution": {"performed": False},
        "measurements": [
            {"measurement_id": "DM-01", "description": "Kernel and collective intervals"}
        ]
    }
    plan_id = "plan-" + digest(plan)[:16]
    submission = {
        "schema_version": "1.0", "plan_sha256": digest(plan),
        "comparison_sha256": digest(comparison), "plan_id": plan_id,
        "reviewer": "reviewer-a", "review_source_url": "https://example.org/review",
        "measurement_outcomes": [{
            "measurement_id": "DM-01", "status": "observed",
            "observation": "Collective wait overlapped request critical path.",
            "evidence_id": "ev-1", "source_urls": ["https://example.org/trace/1"],
            "hypothesis_assessments": {
                "compute": {"status": "weakens", "rationale": "Kernel execution was not on the observed wait interval."},
                "comm": {"status": "supports", "rationale": "Collective wait overlapped the request critical path."}
            }
        }]
    }
    return comparison, plan, submission


class PerformanceOutcomeInterpretationTests(unittest.TestCase):
    def test_explicit_outcomes_are_summarized_without_verdict(self):
        result = interpret(*fixtures())
        self.assertEqual(result["hypothesis_evidence_summary"]["comm"]["state"], "supporting_evidence_recorded")
        self.assertEqual(result["hypothesis_evidence_summary"]["compute"]["state"], "weakening_evidence_recorded")
        self.assertEqual(result["overall_verdict"], "undetermined")
        self.assertFalse(result["causal_attribution"])

    def test_optional_bayesian_update_requires_calibrated_inputs(self):
        c, p, s = fixtures()
        s["bayesian_model"] = {
            "prior_weights": {"compute": 1, "comm": 1},
            "prior_source_url": "https://example.org/priors",
            "prior_rationale": "Illustrative neutral starting weights"
        }
        s["bayesian_evidence"] = [{
            "evidence_id": "bayes-1", "independence_group": "capture-1",
            "likelihood_by_hypothesis": {"compute": 0.2, "comm": 0.8},
            "calibration_source_url": "https://example.org/calibration",
            "calibration_method": "Illustrative validated likelihood table"
        }]
        result = interpret(c, p, s)
        posterior = result["bayesian_update"]["posterior_weights"]
        self.assertAlmostEqual(posterior["compute"], 0.2)
        self.assertAlmostEqual(posterior["comm"], 0.8)

    def test_correlated_bayesian_evidence_group_is_rejected(self):
        c, p, s = fixtures()
        s["bayesian_model"] = {
            "prior_weights": {"compute": 1, "comm": 1},
            "prior_source_url": "https://example.org/priors",
            "prior_rationale": "Fixture"
        }
        base = {"independence_group": "same-capture",
                "likelihood_by_hypothesis": {"compute": 0.5, "comm": 0.5},
                "calibration_source_url": "https://example.org/calibration",
                "calibration_method": "Fixture"}
        s["bayesian_evidence"] = [{**base, "evidence_id": "b1"},
                                  {**base, "evidence_id": "b2"}]
        with self.assertRaisesRegex(ValueError, "independence_group"):
            interpret(c, p, s)

    def test_duplicate_measurement_and_duplicate_source_rejected(self):
        c, p, s = fixtures()
        s["measurement_outcomes"].append(dict(s["measurement_outcomes"][0]))
        with self.assertRaises(ValueError):
            interpret(c, p, s)
        c, p, s = fixtures()
        s["measurement_outcomes"][0]["source_urls"] = ["https://example.org/review"]
        with self.assertRaisesRegex(ValueError, "Duplicate source"):
            interpret(c, p, s)

    def test_missing_assessment_and_hash_mismatch_rejected(self):
        c, p, s = fixtures()
        del s["measurement_outcomes"][0]["hypothesis_assessments"]["compute"]
        with self.assertRaisesRegex(ValueError, "Every hypothesis"):
            interpret(c, p, s)
        c, p, s = fixtures()
        s["plan_sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "Plan digest"):
            interpret(c, p, s)

    def test_uncollected_measurement_must_be_not_measured(self):
        c, p, s = fixtures()
        s["measurement_outcomes"][0]["status"] = "not_collected"
        with self.assertRaises(ValueError):
            interpret(c, p, s)


if __name__ == "__main__":
    unittest.main()
