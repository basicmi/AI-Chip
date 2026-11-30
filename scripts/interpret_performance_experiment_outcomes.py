#!/usr/bin/env python3
"""Interpret externally supplied discriminating-measurement outcomes."""
import argparse
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

from review_performance_experiment_evidence import require, digest, nonempty, source_ref


STATUSES = {"supports", "weakens", "inconclusive", "not_measured"}


def bayesian_update(hypothesis_ids, model, observations):
    if model is None:
        return None
    require(isinstance(model, dict), "Bayesian model must be an object")
    prior = model.get("prior_weights")
    require(isinstance(prior, dict) and set(prior) == set(hypothesis_ids),
            "Prior weights must cover every hypothesis exactly")
    require(source_ref(model.get("prior_source_url")), "Prior source URL required")
    require(nonempty(model.get("prior_rationale")), "Prior rationale required")
    weights = {}
    for hid, value in prior.items():
        require(type(value) in (int, float) and math.isfinite(value) and value > 0,
                "Prior weights must be finite and positive")
        weights[hid] = float(value)
    total = sum(weights.values())
    log_weights = {hid: math.log(value / total) for hid, value in weights.items()}
    seen_groups = set()
    seen_evidence = set()
    calibration_refs = []
    for item in observations:
        evidence_id = item.get("evidence_id")
        group = item.get("independence_group")
        likelihoods = item.get("likelihood_by_hypothesis")
        require(nonempty(evidence_id) and evidence_id not in seen_evidence,
                "Bayesian evidence IDs must be unique")
        require(nonempty(group) and group not in seen_groups,
                "Bayesian independence_group values must be unique; correlated evidence cannot be multiplied")
        require(isinstance(likelihoods, dict) and set(likelihoods) == set(hypothesis_ids),
                "Likelihoods must cover every hypothesis exactly")
        require(source_ref(item.get("calibration_source_url")),
                "Likelihood calibration source URL required")
        require(nonempty(item.get("calibration_method")),
                "Likelihood calibration method required")
        for hid, value in likelihoods.items():
            require(type(value) in (int, float) and math.isfinite(value) and 0 < value <= 1,
                    "Likelihoods must be finite and in (0, 1]")
            log_weights[hid] += math.log(float(value))
        seen_groups.add(group)
        seen_evidence.add(evidence_id)
        calibration_refs.append({"evidence_id": evidence_id,
                                 "calibration_source_url": item["calibration_source_url"],
                                 "calibration_method": item["calibration_method"]})
    maximum = max(log_weights.values())
    scaled = {hid: math.exp(value - maximum) for hid, value in log_weights.items()}
    denominator = sum(scaled.values())
    posterior = {hid: scaled[hid] / denominator for hid in hypothesis_ids}
    return {
        "method": "explicit likelihood model; normalized in log space",
        "prior_weights_normalized": {hid: weights[hid] / total for hid in hypothesis_ids},
        "posterior_weights": posterior,
        "calibration_references": calibration_refs,
        "assumptions": [
            "Prior weights and likelihoods are supplied by the analyst, not learned or calibrated by this tool.",
            "Each evidence item is treated as conditionally independent; unique independence_group is a user assertion, not verified.",
            "Likelihoods must be calibrated for the exact measurement, workload and context.",
            "Posterior values are conditional on the supplied model and are not causal proof or an automatic decision."
        ]
    }


def interpret(comparison, plan, submission):
    require(isinstance(comparison, dict) and comparison.get("report_type") == "performance_hypothesis_comparison",
            "Invalid hypothesis comparison")
    require(comparison.get("overall_verdict") == "undetermined" and comparison.get("ranking") == "none",
            "Comparison must remain unranked and undetermined")
    require(isinstance(plan, dict) and plan.get("report_type") == "discriminating_experiment_plan",
            "Invalid discriminating plan")
    require(plan.get("comparison_sha256") == digest(comparison), "Comparison digest mismatch")
    require(plan.get("execution", {}).get("performed") is False, "Expected proposal-only plan")
    require(isinstance(submission, dict) and submission.get("schema_version") == "1.0",
            "Invalid outcome submission version")
    require(submission.get("plan_sha256") == digest(plan), "Plan digest mismatch")
    require(submission.get("comparison_sha256") == digest(comparison), "Submission comparison digest mismatch")
    plan_id = plan.get("plan_id") or ("plan-" + digest(plan)[:16])
    require(submission.get("plan_id") == plan_id, "Plan ID mismatch")
    require(submission.get("reviewer") and nonempty(submission.get("reviewer")),
            "Reviewer identity required")
    require(source_ref(submission.get("review_source_url")), "Review source URL required")
    hypotheses = comparison.get("hypotheses", [])
    ids = [h.get("hypothesis_id") for h in hypotheses]
    require(len(ids) >= 2 and all(nonempty(x) for x in ids) and len(set(ids)) == len(ids),
            "Unique competing hypothesis IDs required")
    expected_measurements = {m.get("measurement_id"): m for m in plan.get("measurements", [])}
    require(expected_measurements and all(nonempty(x) for x in expected_measurements),
            "Plan measurement IDs required")
    outcomes = submission.get("measurement_outcomes")
    require(isinstance(outcomes, list) and outcomes, "Measurement outcomes required")
    seen_measurements, seen_evidence, seen_sources = set(), set(), {submission["review_source_url"]}
    support = {hid: 0 for hid in ids}
    weaken = {hid: 0 for hid in ids}
    unresolved = {hid: 0 for hid in ids}
    normalized = []
    for outcome in outcomes:
        require(isinstance(outcome, dict), "Outcome must be an object")
        mid = outcome.get("measurement_id")
        require(mid in expected_measurements and mid not in seen_measurements,
                "Unknown or duplicate measurement outcome")
        seen_measurements.add(mid)
        status = outcome.get("status")
        require(status in {"observed", "not_observed", "inconclusive", "not_collected"},
                "Unknown measurement status")
        require(nonempty(outcome.get("observation")), "Observation description required")
        evidence_id = outcome.get("evidence_id")
        require(nonempty(evidence_id) and evidence_id not in seen_evidence,
                "Unique evidence ID required")
        seen_evidence.add(evidence_id)
        refs = outcome.get("source_urls")
        require(isinstance(refs, list) and refs and all(source_ref(x) for x in refs),
                "Evidence source URLs required")
        require(not (set(refs) & seen_sources), "Duplicate source URL would double-count evidence")
        seen_sources.update(refs)
        assessments = outcome.get("hypothesis_assessments")
        require(isinstance(assessments, dict) and set(assessments) == set(ids),
                "Every hypothesis requires an explicit assessment")
        cleaned = {}
        for hid, assessment in assessments.items():
            require(isinstance(assessment, dict) and assessment.get("status") in STATUSES,
                    "Invalid hypothesis assessment")
            verdict = assessment["status"]
            require(nonempty(assessment.get("rationale")), "Assessment rationale required")
            require(verdict != "not_measured" or status == "not_collected",
                    "not_measured is only valid when measurement was not collected")
            require(verdict == "not_measured" or status not in {"not_collected"},
                    "Uncollected measurement cannot be assessed as observed evidence")
            if verdict == "supports":
                support[hid] += 1
            elif verdict == "weakens":
                weaken[hid] += 1
            else:
                unresolved[hid] += 1
            cleaned[hid] = {"status": verdict, "rationale": assessment["rationale"]}
        normalized.append({
            "measurement_id": mid, "description": expected_measurements[mid]["description"],
            "status": status, "observation": outcome["observation"],
            "evidence_id": evidence_id, "source_urls": refs,
            "hypothesis_assessments": cleaned
        })
    summary = {}
    for hid in ids:
        if support[hid] and weaken[hid]:
            state = "mixed_evidence"
        elif support[hid]:
            state = "supporting_evidence_recorded"
        elif weaken[hid]:
            state = "weakening_evidence_recorded"
        else:
            state = "no_directional_evidence"
        summary[hid] = {"state": state, "supporting_assessments": support[hid],
                        "weakening_assessments": weaken[hid], "unresolved_assessments": unresolved[hid]}
    bayesian_evidence = submission.get("bayesian_evidence", [])
    require(isinstance(bayesian_evidence, list), "Bayesian evidence must be a list")
    descriptive_sources = seen_sources
    bayesian_sources = [url for item in bayesian_evidence if isinstance(item, dict)
                         for url in (item.get("source_urls", []) + ([item.get("calibration_source_url")] if item.get("calibration_source_url") else []))]
    require(not (set(bayesian_sources) & descriptive_sources),
            "Bayesian evidence cannot reuse sources already counted in descriptive outcomes")
    bayes = bayesian_update(ids, submission.get("bayesian_model"), bayesian_evidence)
    return {
        "schema_version": "1.0", "report_type": "performance_experiment_outcome_interpretation",
        "record_id": comparison.get("record_id"), "plan_id": plan_id,
        "comparison_sha256": digest(comparison), "plan_sha256": digest(plan),
        "submission_sha256": digest(submission), "reviewer": submission["reviewer"],
        "measurement_outcomes": normalized, "hypothesis_evidence_summary": summary,
        "bayesian_update": bayes,
        "overall_verdict": "undetermined", "automatic_hypothesis_selection": False,
        "causal_attribution": False, "knowledge_promotion": False,
        "limitations": [
            "Hypothesis-level supports/weakens assessments are explicit reviewer judgments, not inferred from free-text observations.",
            "Repeated sources and duplicate measurement outcomes are rejected; distinct source URLs do not prove independent experiments.",
            "No statistical significance, uncertainty interval or causal effect is estimated.",
            "Bayesian updating is optional and only runs with explicit positive priors, per-hypothesis likelihoods and calibration references.",
            "Conditional independence between Bayesian evidence groups is asserted by the submitter and not validated.",
            "A posterior is conditional on the supplied prior and likelihood model; it is not an objective confidence score.",
            "The result is a review packet; human approval and append-only ledger persistence remain separate steps."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("comparison", "plan", "submission", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    require(args.output.resolve() not in {args.comparison.resolve(), args.plan.resolve(), args.submission.resolve()},
            "Output must not overwrite inputs")
    result = interpret(*[json.loads(p.read_text(encoding="utf-8"))
                         for p in (args.comparison, args.plan, args.submission)])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + chr(10),
                           encoding="utf-8")


if __name__ == "__main__":
    main()
