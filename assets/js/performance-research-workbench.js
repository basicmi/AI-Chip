(() => {
  "use strict";
  const root = document.querySelector("[data-prw]");
  if (!root) return;
  const $ = selector => root.querySelector(selector);
  const ui = {
    file: $("[data-prw-graph]"), status: $("[data-prw-status]"),
    content: $("[data-prw-graph-content]"), search: $("[data-prw-search]"),
    filter: $("[data-prw-filter]"), list: $("[data-prw-comparisons]"),
    count: $("[data-prw-count]"), structure: $("[data-prw-structure]"),
    question: $("[data-prw-question]"), notes: $("[data-prw-notes]")
  };
  const STORAGE_KEY = "ai-chip-performance-research-workbench-v1";
  const MAX_BYTES = 12 * 1024 * 1024;
  let graph = null;
  let comparisons = [];
  const node = (tag, cls, value) => {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (value !== undefined) item.textContent = String(value);
    return item;
  };
  const status = (message, error = false) => {
    ui.status.textContent = message;
    ui.status.classList.toggle("is-error", error);
  };
  const readChecklist = () => {
    try {
      const data = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
      return data && typeof data === "object" ? data : {};
    } catch (_) { return {}; }
  };
  const saveChecklist = () => {
    const data = {};
    root.querySelectorAll("[data-prw-check]").forEach(input => { data[input.dataset.prwCheck] = input.checked; });
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(data)); } catch (_) {
      status("Checklist is active for this page but browser storage is unavailable.");
    }
    renderProgress();
  };
  const renderProgress = () => {
    const boxes = [...root.querySelectorAll("[data-prw-check]")];
    const done = boxes.filter(box => box.checked).length;
    $("[data-prw-progress-label]").textContent = done + " / " + boxes.length;
    $("[data-prw-progress-bar]").style.width = (boxes.length ? done / boxes.length * 100 : 0) + "%";
  };
  const restoreChecklist = () => {
    const saved = readChecklist();
    root.querySelectorAll("[data-prw-check]").forEach(input => {
      input.checked = saved[input.dataset.prwCheck] === true;
      input.addEventListener("change", saveChecklist);
    });
    renderProgress();
  };
  const validateGraph = data => {
    if (!data || data.schema_version !== "1.0" ||
        data.report_type !== "cross_experiment_performance_evidence_graph" ||
        !Array.isArray(data.cases) || !Array.isArray(data.nodes) ||
        !Array.isArray(data.edges) || !Array.isArray(data.cross_experiment_comparisons) ||
        !data.summary || typeof data.summary !== "object") {
      throw new Error("Unsupported graph format. Expected cross-experiment performance evidence graph v1.0.");
    }
    if (data.cases.length !== data.summary.case_count ||
        data.cross_experiment_comparisons.length !== data.summary.cross_experiment_comparison_count ||
        data.summary.causal_relationships_verified !== 0 ||
        data.summary.independent_replications_verified !== 0) {
      throw new Error("Graph summary counts or verification guardrails are inconsistent.");
    }
    const caseIds = new Set();
    const evidenceIds = new Set();
    const nodeIds = new Set();
    for (const item of data.cases) {
      if (!item || typeof item.case_id !== "string" || !item.case_id || caseIds.has(item.case_id) ||
          !Array.isArray(item.evidence_ids)) throw new Error("Graph contains an invalid or duplicate case.");
      caseIds.add(item.case_id);
      item.evidence_ids.forEach(id => {
        if (typeof id !== "string" || !id || evidenceIds.has(id)) throw new Error("Graph contains duplicate or invalid evidence IDs.");
        evidenceIds.add(id);
      });
    }
    for (const item of data.nodes) {
      if (!item || typeof item.id !== "string" || !item.id || nodeIds.has(item.id)) {
        throw new Error("Graph contains an invalid or duplicate node ID.");
      }
      nodeIds.add(item.id);
    }
    for (const edge of data.edges) {
      if (!edge || !nodeIds.has(edge.from) || !nodeIds.has(edge.to) || typeof edge.relation !== "string") {
        throw new Error("Graph contains an edge pointing to a missing node.");
      }
    }
    const allowed = new Set([
      "directional_pattern_candidate",
      "divergent_direction_requires_context_review",
      "no_directional_comparison"
    ]);
    for (const item of data.cross_experiment_comparisons) {
      if (!item || typeof item.comparison_id !== "string" || !allowed.has(item.status) ||
          !Array.isArray(item.case_ids) || item.case_ids.length < 2 ||
          item.case_ids.some(id => !caseIds.has(id)) ||
          !Array.isArray(item.evidence_ids) || item.evidence_ids.some(id => !evidenceIds.has(id)) ||
          item.independent_replication_established !== false ||
          item.review_status !== "requires_human_review") {
        throw new Error("Graph contains an invalid comparison or unsupported verification claim.");
      }
    }
    return data;
  };
  const statusLabel = value => ({
    directional_pattern_candidate: "Directional pattern candidate",
    divergent_direction_requires_context_review: "Divergent direction · review context",
    no_directional_comparison: "No directional comparison"
  }[value] || value);
  const renderComparisons = () => {
    const query = ui.search.value.trim().toLowerCase();
    const selected = ui.filter.value;
    const rows = comparisons.filter(item => {
      const haystack = [item.comparison_id, item.experiment_key, item.context_key,
        item.intervention_key, item.mechanism_key, item.metric_key, item.causal_role,
        ...(item.case_ids || []), ...(item.evidence_ids || []), ...(item.directions || [])]
        .join(" ").toLowerCase();
      return (!query || haystack.includes(query)) && (!selected || item.status === selected);
    });
    ui.list.replaceChildren();
    ui.count.textContent = rows.length + " / " + comparisons.length + " comparisons";
    if (!rows.length) {
      ui.list.append(node("p", "prw-empty", "No comparisons match the current filters."));
      return;
    }
    rows.forEach(item => {
      const card = node("article", "prw-comparison");
      const header = node("header");
      header.append(node("h3", "", item.mechanism_key + " → " + item.metric_key));
      header.append(node("span", "prw-tag", statusLabel(item.status)));
      card.append(header);
      const meta = node("div", "prw-meta");
      [
        "Experiment: " + item.experiment_key,
        "Context: " + item.context_key,
        "Intervention: " + item.intervention_key,
        "Role: " + item.causal_role,
        "Direction: " + ((item.directions || []).join(", ") || "unknown"),
        "Cases: " + item.case_ids.join(", "),
        "Evidence: " + item.evidence_ids.join(", ")
      ].forEach(value => meta.append(node("span", "", value)));
      card.append(meta);
      card.append(node("p", "prw-warning", item.warning || "Reviewer-assigned comparison; human review required."));
      ui.list.append(card);
    });
  };
  const renderGraph = data => {
    graph = validateGraph(data);
    comparisons = graph.cross_experiment_comparisons;
    ["cases", "evidence", "comparisons"].forEach((key, index) => {
      $("[data-prw-stat='" + key + "']").textContent = [
        graph.summary.case_count, graph.summary.evidence_count,
        graph.summary.cross_experiment_comparison_count
      ][index];
    });
    $("[data-prw-stat='causal']").textContent = graph.summary.causal_relationships_verified;
    ui.structure.replaceChildren();
    const summary = node("pre", "", JSON.stringify({
      dataset_sha256: graph.dataset_sha256,
      node_count: graph.nodes.length,
      edge_count: graph.edges.length,
      summary: graph.summary,
      guardrails: graph.guardrails
    }, null, 2));
    ui.structure.append(summary);
    ui.content.hidden = false;
    renderComparisons();
    status("Graph loaded and structurally checked. Source truth, digests and causal claims are not independently verified.");
  };
  const escapeCell = value => String(value ?? "").replace(/\|/g, "\\|").replace(/\r?\n/g, " ");
  const exportMarkdown = () => {
    if (!graph) return;
    const done = [...root.querySelectorAll("[data-prw-check]")].filter(x => x.checked).length;
    const question = ui.question.value.trim() || "Not supplied";
    const notes = ui.notes.value.trim() || "Not supplied";
    const lines = [
      "# Performance Research Summary", "",
      "- Generated locally: " + new Date().toISOString(),
      "- Workflow checklist: " + done + " / 6 marked reviewed",
      "- Graph cases: " + graph.summary.case_count,
      "- Evidence items: " + graph.summary.evidence_count,
      "- Cross-experiment comparisons: " + graph.summary.cross_experiment_comparison_count,
      "- Verified causal links: " + graph.summary.causal_relationships_verified,
      "", "## Research question", "", question, "",
      "## Context and limitations", "", notes, "",
      "## Cross-experiment comparisons", "",
      "| Mechanism | Metric | Context | Direction | Status | Cases |",
      "|---|---|---|---|---|---|"
    ];
    comparisons.forEach(item => lines.push("| " + [
      item.mechanism_key, item.metric_key, item.context_key,
      (item.directions || []).join(", ") || "unknown",
      statusLabel(item.status), (item.case_ids || []).join(", ")
    ].map(escapeCell).join(" | ") + " |"));
    lines.push("", "## Interpretation boundaries", "",
      "- Comparisons are based on reviewer-assigned grouping keys.",
      "- Directional consistency is not causal identification or independent replication.",
      "- Divergent results require review of workload, software, topology, sampling and measurement boundaries.",
      "- This summary does not independently verify source documents or cryptographic digests.",
      "- No experiment was executed and no hypothesis was automatically selected.", "",
      "## Provenance", "",
      "- Dataset SHA-256 (as reported by graph): " + (graph.dataset_sha256 || "not supplied"),
      "- Node count: " + graph.nodes.length,
      "- Edge count: " + graph.edges.length,
      "");
    const blob = new Blob([lines.join("\n")], {type:"text/markdown;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const anchor = node("a");
    anchor.href = url;
    anchor.download = "performance-research-summary.md";
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  };
  ui.file.addEventListener("change", async () => {
    const file = ui.file.files?.[0];
    if (!file) return;
    if (file.size > MAX_BYTES) {
      graph = null; comparisons = []; ui.content.hidden = true;
      status("Graph file exceeds the 12 MB limit.", true); ui.file.value = ""; return;
    }
    try {
      const parsed = JSON.parse(await file.text());
      renderGraph(parsed);
    } catch (error) {
      graph = null; comparisons = []; ui.content.hidden = true;
      status("Cannot load graph: " + error.message, true);
    }
  });
  ui.search.addEventListener("input", renderComparisons);
  ui.filter.addEventListener("change", renderComparisons);
  $("[data-prw-export]").addEventListener("click", exportMarkdown);
  $("[data-prw-reset]").addEventListener("click", () => {
    try { localStorage.removeItem(STORAGE_KEY); } catch (_) {}
    root.querySelectorAll("[data-prw-check]").forEach(input => { input.checked = false; });
    renderProgress();
  });
  restoreChecklist();
})();
