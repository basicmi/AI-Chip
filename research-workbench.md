---
layout: default
title: Performance Research Workbench
permalink: /research-workbench/
description: Coordinate performance diagnosis, experiments, outcome reviews and cross-experiment evidence locally.
---
<link rel="stylesheet" href="{{ '/assets/css/performance-research-workbench.css' | relative_url }}">

<section class="page-heading">
  <p class="eyebrow">PERFORMANCE INTELLIGENCE · RESEARCH OPERATIONS</p>
  <h1>Performance Research Workbench</h1>
  <p>One workspace for moving from an observed hardware or serving symptom to reviewed experiments and cross-experiment evidence. It coordinates existing tools; it does not execute experiments, approve conclusions or upload local files.</p>
  <div class="page-meta">
    <a href="{{ '/diagnosis/' | relative_url }}">Diagnosis ↗</a>
    <a href="{{ '/performance-evidence/' | relative_url }}">Single-experiment evidence review ↗</a>
    <a href="https://github.com/basicmi/AI-Chip/blob/master/docs/cross-experiment-performance-evidence-graph.md" target="_blank" rel="noopener noreferrer">Evidence graph contract ↗</a>
  </div>
</section>

<section class="prw" data-prw>
  <section class="prw-panel">
    <div class="prw-heading"><div><p class="eyebrow">01 / RESEARCH WORKFLOW</p><h2>Track the investigation</h2></div><button type="button" class="prw-secondary" data-prw-reset>Reset local checklist</button></div>
    <p class="prw-note">Checklist state is saved only in this browser. It is a personal progress aid, not a verified project status or shared ledger.</p>
    <div class="prw-stages" data-prw-stages>
      <article class="prw-stage"><span class="prw-step">01</span><div><h3>Observe & diagnose</h3><p>Choose a benchmark record, inspect serving metrics and profiler coverage, then record candidate mechanisms.</p><a href="{{ '/diagnosis/' | relative_url }}">Open Diagnosis Workbench ↗</a></div><label><input type="checkbox" data-prw-check="diagnosis"> Reviewed</label></article>
      <article class="prw-stage"><span class="prw-step">02</span><div><h3>Compare hypotheses</h3><p>Keep competing explanations explicit. Distinguish direct signals from missing or unattributed evidence.</p><a href="https://github.com/basicmi/AI-Chip/blob/master/scripts/compare_performance_hypotheses.py" target="_blank" rel="noopener noreferrer">Hypothesis comparison engine ↗</a></div><label><input type="checkbox" data-prw-check="hypotheses"> Reviewed</label></article>
      <article class="prw-stage"><span class="prw-step">03</span><div><h3>Plan discriminating measurements</h3><p>Select a compact set of measurements that separates hypothesis pairs; preserve uncovered pairs.</p><a href="https://github.com/basicmi/AI-Chip/blob/master/scripts/build_discriminating_experiment_plan.py" target="_blank" rel="noopener noreferrer">Experiment planner ↗</a></div><label><input type="checkbox" data-prw-check="planning"> Reviewed</label></article>
      <article class="prw-stage"><span class="prw-step">04</span><div><h3>Review experiment outcomes</h3><p>Bind observations to the exact plan, retain failed or inconclusive runs and record reviewer assessments.</p><a href="{{ '/performance-evidence/' | relative_url }}">Open Evidence Workbench ↗</a></div><label><input type="checkbox" data-prw-check="outcomes"> Reviewed</label></article>
      <article class="prw-stage"><span class="prw-step">05</span><div><h3>Connect evidence across experiments</h3><p>Inspect reviewer-annotated links, directional patterns and divergent outcomes without asserting causality.</p><a href="https://github.com/basicmi/AI-Chip/blob/master/scripts/build_cross_experiment_performance_evidence_graph.py" target="_blank" rel="noopener noreferrer">Cross-experiment graph builder ↗</a></div><label><input type="checkbox" data-prw-check="graph"> Reviewed</label></article>
      <article class="prw-stage"><span class="prw-step">06</span><div><h3>Human decision & knowledge review</h3><p>Review original evidence, applicability and limitations before appending a version-bound decision.</p><a href="https://github.com/basicmi/AI-Chip/blob/master/scripts/append_performance_review_decision.py" target="_blank" rel="noopener noreferrer">Decision ledger validator ↗</a></div><label><input type="checkbox" data-prw-check="decision"> Reviewed</label></article>
    </div>
    <div class="prw-progress"><div><span>Local checklist progress</span><strong data-prw-progress-label>0 / 6</strong></div><div class="prw-track"><span data-prw-progress-bar></span></div></div>
  </section>

  <section class="prw-panel">
    <p class="eyebrow">02 / CROSS-EXPERIMENT EVIDENCE</p><h2>Explore a reviewed evidence graph</h2>
    <p>Load the JSON output of <code>build_cross_experiment_performance_evidence_graph.py</code>. The graph is inspected locally; no source file is uploaded or changed.</p>
    <label class="prw-upload">Cross-experiment graph JSON<input type="file" accept=".json,application/json" data-prw-graph></label>
    <p class="prw-status" data-prw-status role="status" aria-live="polite">No graph loaded.</p>
    <div data-prw-graph-content hidden>
      <div class="prw-stats">
        <div><span>Experiment cases</span><strong data-prw-stat="cases">—</strong></div>
        <div><span>Evidence items</span><strong data-prw-stat="evidence">—</strong></div>
        <div><span>Cross-experiment comparisons</span><strong data-prw-stat="comparisons">—</strong></div>
        <div><span>Verified causal links</span><strong data-prw-stat="causal">0</strong></div>
      </div>
      <div class="prw-filters">
        <label>Search mechanism, metric or case<input type="search" data-prw-search placeholder="e.g. collective-wait, TPOT"></label>
        <label>Comparison status<select data-prw-filter><option value="">All statuses</option><option value="directional_pattern_candidate">Directional pattern candidate</option><option value="divergent_direction_requires_context_review">Divergent direction</option><option value="no_directional_comparison">No directional comparison</option></select></label>
      </div>
      <p class="prw-count" data-prw-count>0 comparisons</p>
      <div class="prw-comparisons" data-prw-comparisons></div>
      <details class="prw-details"><summary>Graph structure and provenance</summary><div data-prw-structure></div></details>
      <button type="button" data-prw-export>Export research summary (.md)</button>
    </div>
  </section>

  <section class="prw-panel">
    <p class="eyebrow">03 / RESEARCH NOTES</p><h2>Investigation context</h2>
    <p>Optional local notes for the current browser session. They are included in the Markdown export and are not sent to GitHub.</p>
    <label>Research question<textarea data-prw-question rows="2" placeholder="What performance behavior are we trying to explain?"></textarea></label>
    <label>Context and unresolved limitations<textarea data-prw-notes rows="4" placeholder="Model, hardware, software stack, workload, capture window, known confounders…"></textarea></label>
    <p class="prw-note">Notes are held in page memory only and are not persisted after the page is closed.</p>
  </section>

  <section class="prw-boundaries">
    <h2>Interpretation boundaries</h2>
    <ul>
      <li>Checklist completion is self-reported and does not certify that an experiment ran or passed.</li>
      <li>Graph groupings depend on reviewer-assigned keys; matching labels do not establish equivalent physical conditions.</li>
      <li>Directional consistency is not causal identification or independent replication.</li>
      <li>All file parsing and report generation occur in the browser. No telemetry is collected and no experiment is executed.</li>
    </ul>
  </section>
</section>
<script src="{{ '/assets/js/performance-research-workbench.js' | relative_url }}" defer></script>
