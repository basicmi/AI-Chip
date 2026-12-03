#!/usr/bin/env python3
"""Build a reviewer-annotated cross-experiment performance evidence graph.

The graph records provenance and explicitly reviewed relationships. It does not
infer causal edges from co-occurrence, shared URLs, or hypothesis labels.
"""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit


ROLES = {"intervention", "measurement", "mediator", "outcome"}
DIRECTIONS = {"improved", "degraded", "no_change", "mixed", "unknown"}
RELATIONS = {"measured_association", "intervention_response", "temporal_order"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def slug(value, label):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/+-]{0,159}", value),
            "Invalid " + label)
    return value


def https_url(value):
    require(isinstance(value, str), "Source URL required")
    parsed = urlsplit(value)
    require(parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password,
            "Source URL must be HTTPS without credentials")
    return value


def build_graph(dataset):
    require(isinstance(dataset, dict) and dataset.get("schema_version") == "1.0",
            "Dataset schema_version 1.0 required")
    cases = dataset.get("cases")
    require(isinstance(cases, list) and cases, "At least one case required")

    nodes, edges, case_summaries = [], [], []
    seen_case_ids, seen_evidence_ids, seen_urls = set(), set(), set()
    experiment_groups = defaultdict(list)
    comparison_groups = defaultdict(list)

    for case in cases:
        require(isinstance(case, dict), "Case must be an object")
        case_id = slug(case.get("case_id"), "case_id")
        require(case_id not in seen_case_ids, "Duplicate case_id")
        seen_case_ids.add(case_id)

        comparison = case.get("comparison")
        plan = case.get("plan")
        interpretation = case.get("interpretation")
        annotations = case.get("annotations")
        require(isinstance(comparison, dict) and comparison.get("report_type") == "performance_hypothesis_comparison",
                "Invalid hypothesis comparison")
        require(comparison.get("overall_verdict") == "undetermined" and comparison.get("ranking") == "none",
                "Comparison must remain undetermined and unranked")
        require(isinstance(plan, dict) and plan.get("report_type") == "discriminating_experiment_plan",
                "Invalid discriminating plan")
        require(plan.get("comparison_sha256") == digest(comparison), "Plan/comparison digest mismatch")
        require(isinstance(interpretation, dict)
                and interpretation.get("report_type") == "performance_experiment_outcome_interpretation",
                "Invalid outcome interpretation")
        require(interpretation.get("comparison_sha256") == digest(comparison)
                and interpretation.get("plan_sha256") == digest(plan),
                "Interpretation provenance digest mismatch")
        require(interpretation.get("overall_verdict") == "undetermined",
                "Interpretation must remain undetermined")
        require(isinstance(annotations, dict) and annotations.get("schema_version") == "1.0"
                and isinstance(annotations.get("evidence"), dict),
                "Reviewer annotations schema_version 1.0 required")

        hypotheses = {h["hypothesis_id"]: h for h in comparison.get("hypotheses", [])}
        outcomes = interpretation.get("measurement_outcomes", [])
        planned = {m["measurement_id"]: m for m in plan.get("measurements", [])}
        require(isinstance(outcomes, list) and outcomes, "Interpretation has no measurement outcomes")
        case_node = "case:" + case_id
        nodes.append({"id": case_node, "type": "experiment_case", "case_id": case_id,
                      "comparison_sha256": digest(comparison), "plan_sha256": digest(plan),
                      "interpretation_sha256": digest(interpretation)})
        experiment_key = slug(annotations.get("experiment_key"), "experiment_key")
        context_key = slug(annotations.get("context_key"), "context_key")
        experiment_groups[experiment_key].append(case_id)

        case_evidence = []
        for outcome in outcomes:
            mid = outcome.get("measurement_id")
            require(mid in planned, "Outcome measurement is absent from plan")
            for url in outcome.get("source_urls", []):
                https_url(url)
                require(url not in seen_urls, "Source URL reused across evidence graph cases")
                seen_urls.add(url)
            evidence_id = slug(outcome.get("evidence_id"), "evidence_id")
            require(evidence_id not in seen_evidence_ids, "Duplicate evidence_id across cases")
            seen_evidence_ids.add(evidence_id)
            annotation = annotations["evidence"].get(evidence_id)
            require(isinstance(annotation, dict), "Every evidence item needs reviewer annotation")
            required = {"intervention_key", "mechanism_key", "metric_key", "evidence_origin_key",
                        "causal_role", "observed_direction", "relation_kind"}
            require(set(annotation) == required, "Evidence annotation fields are incomplete or unknown")
            intervention = slug(annotation["intervention_key"], "intervention_key")
            mechanism = slug(annotation["mechanism_key"], "mechanism_key")
            metric = slug(annotation["metric_key"], "metric_key")
            origin = slug(annotation["evidence_origin_key"], "evidence_origin_key")
            role = annotation["causal_role"]
            direction = annotation["observed_direction"]
            relation = annotation["relation_kind"]
            require(role in ROLES, "Invalid causal_role")
            require(direction in DIRECTIONS, "Invalid observed_direction")
            require(relation in RELATIONS, "Invalid relation_kind")
            require(outcome.get("status") != "not_collected" or direction == "unknown",
                    "Uncollected evidence direction must be unknown")
            require(outcome.get("status") != "not_collected" or role == "measurement",
                    "Uncollected evidence can only annotate a measurement role")
            node_id = "evidence:" + evidence_id
            nodes.append({"id": node_id, "type": "reviewed_experiment_evidence",
                          "case_id": case_id, "evidence_id": evidence_id,
                          "measurement_id": mid, "measurement": planned[mid].get("description"),
                          "status": outcome.get("status"), "observed_direction": direction,
                          "causal_role": role, "reviewer": interpretation.get("reviewer"),
                          "source_urls": outcome.get("source_urls", []),
                          "evidence_origin_key": origin,
                          "review_status": "reviewer_annotated_not_independently_verified"})
            edges.append({"from": case_node, "to": node_id, "relation": "contains_evidence"})
            for key, value, node_type, relation_name in [
                ("intervention", intervention, "intervention_reference", "reviewer_assigned_intervention"),
                ("mechanism", mechanism, "mechanism_reference", "reviewer_assigned_mechanism"),
                ("metric", metric, "metric_reference", "reviewer_assigned_metric"),
                ("context", context_key, "context_reference", "reviewer_assigned_context"),
                ("origin", origin, "evidence_origin_reference", "reviewer_assigned_evidence_origin")
            ]:
                ref_id = key + ":" + digest(value)[:20]
                if not any(n["id"] == ref_id for n in nodes):
                    nodes.append({"id": ref_id, "type": node_type, "key": value})
                edges.append({"from": node_id, "to": ref_id, "relation": relation_name})
            for hid, assessment in outcome.get("hypothesis_assessments", {}).items():
                require(hid in hypotheses, "Outcome refers to unknown hypothesis")
                require(assessment.get("status") in {"supports", "weakens", "inconclusive", "not_measured"},
                        "Invalid hypothesis assessment")
                edges.append({"from": node_id, "to": "hypothesis:" + hid,
                              "relation": "reviewer_assessed_" + assessment["status"]})
                if "hypothesis:" + hid not in {n["id"] for n in nodes}:
                    nodes.append({"id": "hypothesis:" + hid, "type": "competing_hypothesis",
                                  "hypothesis_id": hid, "title": hypotheses[hid].get("title")})
            group_key = (experiment_key, context_key, intervention, mechanism, metric, role)
            comparison_groups[group_key].append({
                "case_id": case_id, "evidence_id": evidence_id,
                "direction": direction, "origin": origin, "relation_kind": relation
            })
            case_evidence.append(evidence_id)

        case_summaries.append({"case_id": case_id, "experiment_key": experiment_key,
                               "context_key": context_key, "evidence_ids": case_evidence,
                               "reviewer": interpretation.get("reviewer")})

    cross_experiment = []
    for key, rows in sorted(comparison_groups.items()):
        case_ids = sorted({row["case_id"] for row in rows})
        if len(case_ids) < 2:
            continue
        directions = {row["direction"] for row in rows if row["direction"] != "unknown"}
        if not directions:
            status = "no_directional_comparison"
        elif len(directions) == 1:
            status = "directional_pattern_candidate"
        else:
            status = "divergent_direction_requires_context_review"
        experiment_key, context_key, intervention, mechanism, metric, role = key
        cross_experiment.append({
            "comparison_id": "cross-" + digest(list(key))[:20],
            "experiment_key": experiment_key, "context_key": context_key,
            "intervention_key": intervention, "mechanism_key": mechanism,
            "metric_key": metric, "causal_role": role,
            "case_ids": case_ids, "evidence_ids": sorted(row["evidence_id"] for row in rows),
            "directions": sorted(directions), "status": status,
            "review_status": "requires_human_review",
            "independent_replication_established": False,
            "warning": "Shared reviewer keys and directional consistency do not establish causal identification or independent replication."
        })

    return {
        "schema_version": "1.0", "report_type": "cross_experiment_performance_evidence_graph",
        "dataset_sha256": digest(dataset), "cases": case_summaries,
        "nodes": nodes, "edges": edges, "cross_experiment_comparisons": cross_experiment,
        "summary": {
            "case_count": len(case_summaries), "evidence_count": len(seen_evidence_ids),
            "cross_experiment_comparison_count": len(cross_experiment),
            "directional_pattern_candidates": sum(x["status"] == "directional_pattern_candidate" for x in cross_experiment),
            "divergent_direction_candidates": sum(x["status"] == "divergent_direction_requires_context_review" for x in cross_experiment),
            "causal_relationships_verified": 0, "independent_replications_verified": 0
        },
        "guardrails": [
            "All cross-case keys and causal roles are reviewer-assigned; no semantic inference is performed.",
            "Graph edges describe provenance or reviewer assertions, not discovered causal mechanisms.",
            "A directional pattern is a candidate for review, not a causal effect or replication claim.",
            "Divergent directions may reflect workload, software, topology, sampling or measurement differences.",
            "Evidence origins are reviewer labels and are not independently verified.",
            "No hypothesis verdict, benchmark registry, knowledge catalog or decision ledger is modified."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    require(parser.parse_args().output.resolve() != parser.parse_args().input.resolve(),
            "Output must not overwrite input")
    args = parser.parse_args()
    dataset = json.loads(args.input.read_text(encoding="utf-8"))
    graph = build_graph(dataset)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(graph, indent=2, ensure_ascii=False, allow_nan=False) + chr(10),
                           encoding="utf-8")


if __name__ == "__main__":
    main()
