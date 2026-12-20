/* Reusable, escaped view components. All metrics come from typed candidate data or the research snapshot. */
(function (C) {
  "use strict";
  const h = C.escape,
    n = C.number,
    p = C.percent;
  const paths = {
    overview: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    live: "M2 12h4l3-8 6 16 3-8h4",
    explorer: "M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14m5 12 6 6",
    network:
      "M12 12 5 5m7 7 7-7m-7 7-7 7m7-7 7 7M3 3h4v4H3zM17 3h4v4h-4zM10 10h4v4h-4zM3 17h4v4H3zM17 17h4v4h-4z",
    alerts: "M12 3 2 21h20L12 3Zm0 6v5m0 3v1",
    account: "M20 21a8 8 0 0 0-16 0M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8",
    analytics: "M4 20V10m8 10V4m8 16v-7M2 21h20",
    research: "M9 3h6m-5 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8",
    health: "M3 4h18v6H3zM3 14h18v6H3zM7 7h.01M7 17h.01M17 7h.01M17 17h.01",
    methodology: "M12 8h.01M12 12v5M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20",
    shield: "M12 2 21 6v6c0 5-5 8-9 10-4-2-9-5-9-10V6Z",
    arrow: "M5 12h14m-5-5 5 5-5 5",
    close: "m6 6 12 12M6 18 18 6",
    moon: "M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10",
    sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
    download: "M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4",
    refresh: "M20 7v5h-5M4 17v-5h5M5 7a8 8 0 0 1 14-1m0 11A8 8 0 0 1 5 18",
    pause: "M8 4v16M16 4v16",
    plus: "M12 5v14M5 12h14",
    minus: "M5 12h14",
    fit: "M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5",
    search: "M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14m5 12 6 6",
  };
  function icon(name) {
    return (
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      (paths[name] || paths.overview)
        .split("___")
        .map((d) => '<path d="' + d + '"/>')
        .join("") +
      "</svg>"
    );
  }
  const badge = (text, tone = "") =>
    `<span class="badge ${tone}">${h(text)}</span>`;
  const source = (id, label = "Source & scope") =>
    `<button class="source-link" data-source="${h(id)}">${h(label)}</button>`;
  const panel = (title, sub, body, foot = "", extra = "", id = "") =>
    `<section${id ? ` id="${h(id)}" tabindex="-1"` : ""} class="panel ${extra}"><div class="panel-head"><div><h2>${h(title)}</h2><p>${h(sub)}</p></div></div><div class="panel-body">${body}</div>${foot ? `<div class="panel-foot">${foot}</div>` : ""}</section>`;
  function kpi(
    title,
    value,
    note,
    ico = "overview",
    src = "live",
    definition = "",
  ) {
    return `<article class="kpi"><div class="kpi-top"><span>${h(title)}</span><span class="kpi-icon">${icon(ico)}</span></div><div class="kpi-value">${h(value)}</div><div class="kpi-note">${h(note)}</div>${source(src, definition || "Definition & source")}</article>`;
  }
  const empty = (title, description, action = "") =>
    `<div class="empty-state"><div class="empty-symbol" aria-hidden="true">${icon("network")}</div><h3>${h(title)}</h3><p>${h(description)}</p>${action}</div>`;
  const unavailable = (title, description) =>
    `<div class="metric-unavailable">${icon("methodology")}<div><strong>${h(title)}</strong><p>${h(description)}</p></div></div>`;
  function chips(codes) {
    return `<div class="reason-chips">${codes
      .slice(0, 3)
      .map(
        (c) =>
          `<span class="reason ${C.family(c).toLowerCase()}" title="${h(C.reason(c).description)}">${h(c)}</span>`,
      )
      .join(
        "",
      )}${codes.length > 3 ? `<span class="chip">+${codes.length - 3}</span>` : ""}</div>`;
  }
  function table(rows, options = {}) {
    return UPIShieldComponents.candidateTable(
      rows,
      { icon, chips, empty },
      options,
    );
  }
  function filters(f = {}, prefix = "explorer") {
    return `<div class="filter-bar"><label class="field grow" for="${prefix}-query">Search retained evidence<input id="${prefix}-query" data-filter="query" data-context="${prefix}" value="${h(f.query || "")}" placeholder="Account, ID, source row or reason"></label><label class="field" for="${prefix}-family">Reason family<select id="${prefix}-family" data-filter="family" data-context="${prefix}"><option value="all">All reasons</option>${Object.entries(
      C.familyLabels,
    )
      .map(
        ([k, v]) =>
          `<option value="${k}" ${f.family === k ? "selected" : ""}>${h(v)}</option>`,
      )
      .join(
        "",
      )}</select></label><label class="field" for="${prefix}-score">Score availability<select id="${prefix}-score" data-filter="score" data-context="${prefix}"><option value="all">Any</option><option value="supplied" ${f.score === "supplied" ? "selected" : ""}>Supplied</option><option value="missing" ${f.score === "missing" ? "selected" : ""}>Not supplied</option></select></label><label class="field" for="${prefix}-sort">Sort<select id="${prefix}-sort" data-filter="sort" data-context="${prefix}">${[
      ["recent", "Latest received"],
      ["event", "Latest event"],
      ["amount", "Amount ↓ (units unknown)"],
      ["score", "Reported score ↓"],
    ]
      .map(
        ([v, l]) =>
          `<option value="${v}" ${f.sort === v ? "selected" : ""}>${h(l)}</option>`,
      )
      .join("")}</select></label></div>`;
  }
  function bars(
    entries,
    { unit = "candidates", color = "teal", height = 210 } = {},
  ) {
    if (!entries.length)
      return empty(
        "No observations yet",
        "This chart will populate from actual available records.",
      );
    const values = entries.map((x) => Number(x.value)),
      max = Math.max(...values, 1),
      w = 600,
      left = 45,
      bottom = height - 36,
      top = 24,
      step = (w - left - 15) / entries.length,
      bw = Math.min(step * 0.55, 52);
    return `<svg class="chart" viewBox="0 0 ${w} ${height}" role="img" aria-label="${h(entries.map((e) => e.label + ": " + e.value + " " + unit).join("; "))}">${[0, 0.5, 1].map((f) => `<line class="gridline" x1="${left}" x2="590" y1="${bottom - f * (bottom - top)}" y2="${bottom - f * (bottom - top)}"/><text x="${left - 9}" y="${bottom - f * (bottom - top) + 3}" text-anchor="end">${h(max >= 10000 ? new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(max * f) : n(max * f, max < 3 ? 1 : 0))}</text>`).join("")}${entries
      .map((e, i) => {
        const bh = (Number(e.value) / max) * (bottom - top),
          x = left + i * step + (step - bw) / 2;
        return `<rect class="bar ${color === "blue" ? "bar-secondary" : color === "amber" ? "bar-amber" : ""}" x="${x}" y="${bottom - bh}" width="${bw}" height="${Math.max(bh, 1)}" rx="2" tabindex="0" aria-label="${h(e.label + ": " + e.value + " " + unit)}"><title>${h(e.label + ": " + n(Number(e.value), Number(e.value) < 1 ? 4 : 1) + " " + unit)}</title></rect><text x="${x + bw / 2}" y="${bottom + 18}" text-anchor="middle">${h(e.short || e.label)}</text>`;
      })
      .join("")}</svg>`;
  }
  function barList(entries, unit = "candidates") {
    if (!entries.length)
      return empty(
        "No reason signals yet",
        "No reason frequency is inferred from an idle feed.",
      );
    const max = Math.max(...entries.map((e) => Number(e.value)), 1);
    return `<div class="bar-list">${entries.map((e) => `<div class="bar-list-row"><div><span>${h(e.label)}</span><strong class="mono">${h(n(Number(e.value)))}</strong></div><div class="bar-track" role="img" aria-label="${h(e.label + ": " + e.value + " " + unit)}"><div class="bar-fill" style="width:${(Number(e.value) / max) * 100}%"></div></div></div>`).join("")}</div>`;
  }
  function overview(S) {
    if (!S.snapshotLoaded)
      return `<div class="panel panel-body" aria-busy="true"><h2>${S.snapshotError ? "Candidate snapshot unavailable" : "Loading active candidate evidence"}</h2><p class="metric-definition">${S.snapshotError ? "The stream will retry. Refresh data to try again." : "Counts will appear after the first successful API response."}</p><div class="skeleton"></div></div>`;
    const rows = C.filter(S.rows, { window: S.window }),
      a = C.aggregate(rows),
      health = S.health;
    const arrivals = a.arrivals.map(([t, count]) => ({
      label: C.date(t),
      short: t.slice(11, 16),
      value: count,
    }));
    return `<div class="kpi-grid">${kpi("Retained candidates", n(rows.length), "Active records in this browser window", "alerts", "live", "Bounded active candidate snapshot")}${kpi("Candidate accounts", n(a.accounts), "Distinct account_id values in snapshot", "account", "live", "Accounts attached to candidates")}${kpi("Explicit money-flow edges", n(a.explicit), "Rows with both endpoints supplied", "network", "live", "Observed candidate links only")}${kpi("Candidate store", health ? (health.store === "redis" ? "Redis" : "Memory") : "Checking…", health ? "API reports " + health.recent_flags + " active records" : "Awaiting /health", "health", "health", "Latest live API health")}</div><div class="grid-two">${panel("Candidate arrivals", "Observed receipt-time buckets · retained snapshot only", bars(arrivals), "<span>Counts are not transaction throughput. Gaps may reflect bounded retention.</span>" + source("live"))}${panel(
      "Reported reason families",
      "Candidates can contain multiple families",
      barList(
        Object.entries(a.reasons)
          .map(([key, value]) => ({ label: C.familyLabels[key], value }))
          .sort((a, b) => b.value - a.value)
          .slice(0, 6),
      ),
      source("live", "Live candidate reason codes"),
    )}</div><div class="grid-two">${panel("Latest review candidates", "Most recent active records · manual review required", table(rows, { limit: 5, compact: true, paginate: false }), '<span>Currency and model identity are not included in this feed.</span><a href="#alerts">Open alert center →</a>')}${panel("Workspace pulse", "Current connection and evidence coverage", `<div class="mini-stat-list"><div class="mini-stat"><span>SSE connection</span><strong>${h(S.connection)}</strong></div><div class="mini-stat"><span>Endpoint coverage</span><strong>${n(a.explicit)} / ${n(rows.length)}</strong></div><div class="mini-stat"><span>Reported score supplied</span><strong>${n(a.scores)} / ${n(rows.length)}</strong></div><div class="mini-stat"><span>Release policy</span>${badge("Manual review", "manual")}</div><div class="mini-stat"><span>Last successful API check</span><strong>${S.healthAt ? h(new Date(S.healthAt).toISOString().slice(11, 19)) + " UTC" : "Pending"}</strong></div></div><div style="margin-top:20px">${unavailable("Processing telemetry unavailable", "The candidate API does not report total transactions, graph-engine state or live events/s.")}</div>`, source("health", "Source: /health"))}</div>${panel("Investigate the observed network", "Explore only explicit candidate relationships", `<div class="button-group"><a class="button secondary" href="#network">${icon("network")}Open network intelligence</a><a class="button ghost" href="#methodology">View data boundaries →</a></div><p class="metric-definition">The graph is built from retained candidates with sender and receiver IDs. A reported cycle reason does not guarantee that every supporting transfer is present. Observed counterparties are not classified as legitimate or guilty.</p>`)}`;
  }
  function explorer(S, context = "explorer") {
    const f = S.filters[context],
      rows = C.filter(S.rows, f),
      page = S.pages[context] || 1;
    const extra =
      context === "explorer"
        ? `<div class="date-filters"><label class="field" for="explorer-from">Event from (UTC)<input id="explorer-from" type="datetime-local" data-filter="from" data-context="explorer" value="${h(f.from || "")}"></label><label class="field" for="explorer-until">Event until (UTC)<input id="explorer-until" type="datetime-local" data-filter="until" data-context="explorer" value="${h(f.until || "")}"></label><label class="field" for="explorer-min">Amount minimum<input id="explorer-min" type="number" min="0" step=".01" data-filter="min" data-context="explorer" value="${h(f.min || "")}"></label><label class="field" for="explorer-max">Amount maximum<input id="explorer-max" type="number" min="0" step=".01" data-filter="max" data-context="explorer" value="${h(f.max || "")}"></label><label class="field">Payment format<select disabled title="Not included in candidate API"><option>Not supplied by API</option></select></label><label class="field">Currency<select disabled title="Not included in candidate API"><option>Not supplied by API</option></select></label></div>`
        : "";
    return `<div class="notice">${context === "alerts" ? "Every item is a review candidate. No analyst decision, account guilt or financial action is inferred." : "This explorer searches at most 1,000 active retained candidates. Full historical transaction search is unavailable."}</div><section class="panel"><div class="panel-head"><div><h2>${context === "alerts" ? "Candidate alert center" : "Retained transaction evidence"}</h2><p>${n(rows.length)} matching records from ${n(S.rows.length)} retrieved · ${context === "alerts" ? "Rule and ML reason codes are producer-supplied" : "Every displayed amount belongs to a retrieved candidate"}</p></div><button class="button secondary" data-export="${context}">${icon("download")}Export retrieved CSV</button></div>${filters(f, context)}${extra}<div class="filter-summary">Model scores, when supplied, are transaction-label scores with unknown model version. Currency amounts are not aggregated.</div>${table(rows, { page, limit: 25, context })}</section>`;
  }
  function researchReady(S) {
    if (S.research) return "";
    if (S.researchError)
      return `<div class="notice danger">Research snapshot unavailable: ${h(S.researchError)} <button class="button secondary" data-action="retry-research">Retry snapshot</button></div>`;
    return '<div class="panel panel-body" aria-busy="true" aria-label="Loading research snapshot"><div class="skeleton"></div><div class="skeleton large"></div><div class="skeleton"></div></div>';
  }
  function scatter(points) {
    if (!points.length)
      return empty("No measured operating points", "No curve is interpolated.");
    const w = 600,
      ht = 250,
      left = 48,
      top = 20,
      bottom = 215,
      colors = { frozen_Phase4: "var(--blue)" };
    return `<svg class="chart" viewBox="0 0 ${w} ${ht}" role="img" aria-label="Measured historical precision recall operating points">${[0, 25, 50, 75, 100].map((x) => `<line class="gridline" x1="48" x2="580" y1="${bottom - (x / 100) * (bottom - top)}" y2="${bottom - (x / 100) * (bottom - top)}"/><text x="40" y="${bottom - (x / 100) * (bottom - top) + 3}" text-anchor="end">${x}%</text><text x="${left + (x / 100) * 530}" y="233" text-anchor="middle">${x}%</text>`).join("")}${points
      .map((x) => {
        const xx = left + x.metrics.recall * 530,
          yy = bottom - x.metrics.precision * (bottom - top);
        return `<circle cx="${xx}" cy="${yy}" r="5" fill="${colors[x.method] || "var(--accent)"}" tabindex="0" role="img" aria-label="${h(x.method + " " + x.policy + ": precision " + p(x.metrics.precision) + ", recall " + p(x.metrics.recall))}"><title>${h(x.method + " / " + x.policy + " — P " + p(x.metrics.precision) + " / R " + p(x.metrics.recall))}</title></circle>`;
      })
      .join("")}</svg>`;
  }
  function latestML(d) {
    const r = d.latestResearch;
    if (!r) return "";
    return `<section class="panel latest-ml-panel research-anchor" id="research-latest" tabindex="-1"><div class="panel-head"><div><h2>Latest ML research · ${h(r.date)}</h2><p>${h(r.dataset)} · shared chronological comparison · at most ${n(r.daily_cap)} alerts per UTC day</p></div>${badge("NOT DEPLOYED", "amber")}</div><div class="latest-ml-cards">${r.models.map((m) => `<article class="latest-ml-card"><h3>${h(m.label)}</h3><div class="latest-ml-primary"><div><span>Precision</span><strong>${p(m.precision)}</strong></div><div><span>Recall</span><strong>${p(m.recall)}</strong></div></div><dl><div><dt>Alerts</dt><dd>${n(m.alerts)} · ${Number(m.alerts_per_day).toFixed(1)}/day</dd></div><div><dt>True / false alerts</dt><dd>${n(m.tp)} / ${n(m.fp)}</dd></div><div><dt>F1 / AP</dt><dd>${p(m.f1)} / ${Number(m.average_precision).toFixed(4)}</dd></div><div><dt>Credit-card recall</dt><dd>${p(m.card_recall)}</dd></div><div><dt>Cheque recall</dt><dd>${p(m.cheque_recall)}</dd></div></dl></article>`).join("")}</div><div class="latest-ml-note"><strong>How to read this.</strong> All results are retrospective development on previously examined synthetic data, not independent confirmation. The shared dataset has ${n(r.transactions)} transactions, ${n(r.positives)} positive labels across ${n(r.utc_days)} UTC dates. The daily cap is a maximum, and the queue did not fill it every day. The prespecified comparison was personal-history LightGBM against the matched graph-and-amount refit, with ${n(r.primary_comparison.tp_delta)} more true positives and ${n(Math.abs(r.primary_comparison.fp_delta))} fewer false alerts. XGBoost is an additional retrospective result without a prespecified promotion test. Synthetic shortcuts remain possible, independent validation is unavailable, and account-level early warning is unmeasured. The live application model and threshold are unchanged.</div><div class="panel-foot"><span>Experimental research summary. No scores or model weights are served by this page.</span>${source(r.source, "Summary source & scope")}</div></section>`;
  }
  function research(S) {
    const pending = researchReady(S);
    if (pending) return pending;
    const d = S.research,
      period = S.researchPeriod || "historical";
    const modelRows = d.ml.models
      .map((m) => {
        const x = m[period];
        return `<tr><td><strong>${h(m.label)}</strong><span class="secondary-line">Experimental · threshold ${h(m.threshold.toPrecision(7))}</span></td><td>${n(x.tp)} / ${n(x.fp)}</td><td>${p(x.precision)}</td><td>${p(x.recall)}</td><td>${p(x.f1)}</td><td>${Number(x.average_precision).toFixed(4)}</td><td>${n(x.alerts)}</td></tr>`;
      })
      .join("");
    const points = d.ml.operating.filter(
      (x) => x.split === period && x.metrics,
    );
    const nonRows = d.nonACH.comparison.filter(
      (r) =>
        r.split === period &&
        ["A_nonACH", "B_nonACH_weight3"].includes(r.method),
    );
    return `<div class="research-banner">OFFLINE RESEARCH · Previously examined data · Independent generalization unverified · No experimental model is deployed by this dashboard.</div><div class="kpi-grid">${kpi("Research transactions", n(d.dataset.rows), d.dataset.name, "explorer", d.dataset.source)}${kpi("Positive transaction labels", n(d.dataset.positive_labels), "Synthetic dataset labels", "research", d.dataset.source)}${kpi("Improvement gate", "Not met", "Validation AP gain " + number(d.ml.decision.delta_validation_AP), "analytics", d.ml.selection_source)}${kpi("Non-ACH recovery", d.nonACH.decision, "Two targeted fits · fixed review workload", "shield", d.nonACH.source)}</div><nav class="research-nav" aria-label="Research sections"><button type="button" data-jump-to="research-latest">Latest ML</button><button type="button" data-jump-to="research-models">Prior models</button><button type="button" data-jump-to="research-time">Time periods</button><button type="button" data-jump-to="research-pr">Precision / recall</button><button type="button" data-jump-to="research-nonach">Payment types</button><button type="button" data-jump-to="research-cutoffs">Cutoffs</button><button type="button" data-jump-to="research-capacity">Review capacity</button><button type="button" data-jump-to="research-limits">Limits</button></nav>${latestML(d)}<div class="panel research-anchor" id="research-models" tabindex="-1"><div class="panel-head"><div><h2>Frozen baseline & November 16 ensemble</h2><p>Comparable corrected causal features · AP is average precision</p></div><label class="compact-label" for="research-period">Evaluation period<select id="research-period"><option value="historical" ${period === "historical" ? "selected" : ""}>Known historical diagnostic</option><option value="validation" ${period === "validation" ? "selected" : ""}>Validation (selection data)</option></select></label></div><div class="table-scroll"><table class="research-table"><thead><tr><th>Experimental model</th><th>TP / FP</th><th>Precision</th><th>Recall</th><th>F1</th><th>AP</th><th>Candidates</th></tr></thead><tbody>${modelRows}</tbody></table></div><div class="panel-foot"><span>Selection required validation AP +0.02 and no F1 reduction. The stronger improvement gate failed.</span>${source(d.ml.selection_source)}</div></div>${panel(
      "Ordinary period vs sparse late cluster",
      "Known historical diagnostic · fixed model-specific max-F1 cutoffs",
      `<div class="table-scroll"><table><thead><tr><th>Model / segment</th><th>Rows / positives</th><th>Prevalence</th><th>TP / FP</th><th>Precision / recall</th><th>AP</th></tr></thead><tbody>${d.ml.models
        .map((m) =>
          ["ordinary", "late"]
            .map((segment) => {
              const x = m[segment];
              return `<tr><td>${m.name === "frozen_Phase4" ? "Frozen" : "Ensemble"} · ${segment === "late" ? "Late cluster" : "Ordinary period"}</td><td>${n(x.rows)} / ${n(x.positives)}</td><td>${p(x.prevalence)}</td><td>${n(x.tp)} / ${n(x.fp)}</td><td>${p(x.precision)} / ${p(x.recall)}</td><td>${Number(x.average_precision).toFixed(4)}</td></tr>`;
            })
            .join(""),
        )
        .join(
          "",
        )}</tbody></table></div><p class="metric-definition">The unusual late cluster has 655 positive labels among 1,108 rows. Its prevalence can strengthen aggregate results. All labels are retained; this is not a new independent holdout. Ordinary period precedes 11 September 2022 UTC.</p>`,
      source(d.ml.source), "", "research-time",
    )}<div class="grid-even research-anchor" id="research-pr" tabindex="-1">${panel("Measured precision–recall choices", "Discrete locked policies · no interpolated curve", scatter(points), `<div class="chart-legend"><span class="legend-key blue">Frozen Phase 4</span><span class="legend-key">November 16 ensemble</span></div>${source(d.ml.operating_source)}`)}${panel(
      "Cross-format coverage",
      "Locked max-F1 thresholds · historical diagnostic",
      `<div class="table-scroll"><table><thead><tr><th>Model / group</th><th>TP / positives</th><th>Recall</th></tr></thead><tbody>${d.ml.models
        .map((m) =>
          ["ACH", "nonACH"]
            .map((group) => {
              const x = m[group];
              return `<tr><td>${m.name === "frozen_Phase4" ? "Frozen" : "Ensemble"} · ${group === "ACH" ? "ACH" : "Non-ACH"}<span class="secondary-line">Historical diagnostic</span></td><td>${x.tp} / ${x.positives}</td><td>${p(x.recall)}</td></tr>`;
            })
            .join(""),
        )
        .join(
          "",
        )}</tbody></table></div><p class="metric-definition">At the historical locked cuts, both models missed all 144 non-ACH positives. This does not imply that every non-ACH transaction is suspicious.</p>`,
      source(d.ml.source), "", "research-formats",
    )}</div><section class="panel research-anchor" id="research-cutoffs" tabindex="-1"><div class="panel-head"><div><h2>Experimental cutoff trade-offs</h2><p>Cutoffs selected on validation only; none replace a live threshold</p></div></div><div class="table-scroll"><table><thead><tr><th>Model / policy</th><th>Cutoff</th><th>Precision</th><th>Recall</th><th>Alerts</th><th>Ordinary precision / recall</th></tr></thead><tbody>${points.map((x) => `<tr><td>${x.method === "frozen_Phase4" ? "Frozen" : "Ensemble"} · ${h(x.policy)}</td><td class="mono">${x.threshold.toPrecision(6)}</td><td>${p(x.metrics.precision)}</td><td>${p(x.metrics.recall)}</td><td>${x.metrics.alerts}</td><td>${x.ordinary ? p(x.ordinary.precision) + " / " + p(x.ordinary.recall) : "Unavailable"}</td></tr>`).join("")}</tbody></table></div><div class="panel-foot"><span>Higher precision comes with lower coverage. Ordinary period precedes 11 September 2022 UTC.</span>${source(d.ml.operating_source)}</div></section><section class="panel research-anchor" id="research-nonach" tabindex="-1"><div class="panel-head"><div><h2>Targeted non-ACH recovery</h2><p>Unconstrained eligibility counts below; review-capacity results follow</p></div>${badge("REJECT", "red")}</div><div class="table-scroll"><table><thead><tr><th>Model</th><th>Cheque TP / FP</th><th>Cheque precision</th><th>Credit Card TP / FP</th><th>Card precision</th></tr></thead><tbody>${nonRows.map((r) => `<tr><td>${h(r.method)}</td><td>${r.Cheque.tp} / ${n(r.Cheque.fp)}</td><td>${p(r.Cheque.precision)}</td><td>${r.CreditCard.tp} / ${n(r.CreditCard.fp)}</td><td>${p(r.CreditCard.precision)}</td></tr>`).join("")}</tbody></table></div><div class="panel-foot"><span>Zero admitted non-ACH TP at the tested 10/25-slot daily reservations.</span>${source(d.nonACH.source)}</div></section>${allocation(d, period)}${panel("Research boundaries", "These constraints remain part of the result", `<ul>${d.ml.limitations.map((x) => "<li>" + h(x) + "</li>").join("")}</ul><p class="metric-definition">Mapping correction: ${d.nonACH.provenance.ACH} supplied pattern rows are ACH and ${d.nonACH.provenance.Bitcoin} is Bitcoin; ${d.nonACH.provenance.nonACH_unassigned} non-ACH positives lack supplied pattern membership. No AI-review outcomes are training labels.</p>`, source(d.nonACH.provenance_source), "prose", "research-limits")}`;
  }
  function allocation(d, period = "historical") {
    const rows = d.nonACH.allocations.filter(
      (r) => r.split === period && r.method === "frozen_Phase4",
    );
    return `<section class="panel research-anchor" id="research-capacity" tabindex="-1"><div class="panel-head"><div><h2>Fixed review-capacity comparison</h2><p>100 individual alerts per UTC day · first eligible arrivals · no unused-slot transfer</p></div></div><div class="table-scroll"><table><thead><tr><th>ACH / non-ACH slots</th><th>ACH TP / FP</th><th>Non-ACH TP / FP</th><th>ACH TP lost</th><th>Total precision</th><th>Ordinary TP / FP</th></tr></thead><tbody>${rows.map((r) => `<tr><td>${r.ACH_budget} / ${r.nonACH_budget}</td><td>${r.ACH.tp} / ${r.ACH.fp}</td><td>${r.nonACH.tp} / ${r.nonACH.fp}</td><td>${r.ACH_TP_lost}</td><td>${p(r.overall.precision)}</td><td>${r.ordinary.tp} / ${r.ordinary.fp}</td></tr>`).join("")}</tbody></table></div><div class="panel-foot"><span>All four non-ACH scoring sources had these same aggregate admitted counts. Accounts/cases are different units.</span>${source(d.nonACH.source)}</div></section>`;
  }
  function analytics(S) {
    const pending = researchReady(S);
    if (pending) return pending;
    const d = S.research,
      m = d.rules.modes[0],
      modeLabels = {
        streaming: "Streaming",
        daily_batch: "Daily",
        weekly_batch: "Weekly",
      };
    const currency = S.exposureCurrency || "Rupee",
      ex = d.rules.exposure;
    return `<div class="research-banner">HISTORICAL EVALUATION · Corrected rule replay on ${n(d.dataset.rows)} synthetic transactions. These measurements are not current live telemetry.</div><div class="kpi-grid">${kpi("Rule precision", p(m.transaction_precision), "Transaction-level · " + n(m.flagged_transaction_count) + " flagged rows", "analytics", d.rules.source)}${kpi("Rule recall", p(m.transaction_recall), n(m.flagged_labeled_transaction_count) + " labeled transactions flagged", "analytics", d.rules.source)}${kpi("Candidate records", n(m.candidate_count), "Distinct from flagged transaction count", "alerts", d.rules.source)}${kpi("Eligible detected accounts", n(m.time_to_flag_count), "Time-to-flag excludes censored accounts", "account", d.rules.source)}</div><div class="grid-even">${panel(
      "Time until candidate availability",
      "Median and p90 shown separately · hours",
      bars(
        d.rules.modes.map((x) => ({
          label: modeLabels[x.mode] + " median",
          short: modeLabels[x.mode],
          value: x.time_to_flag_median_seconds / 3600,
        })),
        { unit: "hours" },
      ),
      "<span>Median from first labeled endpoint activity to eligible candidate availability.</span>" +
        source(d.rules.source),
    )}${panel(
      "Conditional detection tail",
      "p90 among eligible detected accounts · hours",
      bars(
        d.rules.modes.map((x) => ({
          label: modeLabels[x.mode] + " p90",
          short: modeLabels[x.mode],
          value: x.time_to_flag_p90_seconds / 3600,
        })),
        { unit: "hours", color: "amber" },
      ),
      "<span>Undetected accounts are censored. Processing latency is a different metric.</span>" +
        source(d.rules.source),
    )}</div><section class="panel"><div class="panel-head"><div><h2>Same detector, different availability schedules</h2><p>Identical causal information and detector rules; graph state carries across batch boundaries</p></div></div><div class="table-scroll"><table><thead><tr><th>Mode</th><th>Candidate records</th><th>Flagged transactions</th><th>Flagged accounts</th><th>TTF median / p90</th><th>Availability delay median</th></tr></thead><tbody>${d.rules.modes.map((x) => `<tr><td>${modeLabels[x.mode]}</td><td>${n(x.candidate_count)}</td><td>${n(x.flagged_transaction_count)}</td><td>${n(x.accounts_flagged)}</td><td>${C.duration(x.time_to_flag_median_seconds)} / ${C.duration(x.time_to_flag_p90_seconds)}</td><td>${C.duration(x.availability_delay_median_seconds)}</td></tr>`).join("")}</tbody></table></div><div class="panel-foot"><span>AUPRC is inapplicable to these unranked binary rule outputs.</span>${source(d.rules.source)}</div></section><section class="panel"><div class="panel-head"><div><h2>Simulated exposure by payment currency</h2><p>Labeled money moved before either endpoint had a strictly earlier flag</p></div><label class="compact-label" for="exposure-currency">Payment currency<select id="exposure-currency">${Object.keys(
      ex.streaming
        .labeled_money_moved_before_any_endpoint_flag_by_payment_currency,
    )
      .map(
        (c) => `<option ${c === currency ? "selected" : ""}>${h(c)}</option>`,
      )
      .join("")}</select></label></div><div class="panel-body">${bars(
      d.rules.modes.map((x) => ({
        label: modeLabels[x.mode] + " · " + currency,
        short: modeLabels[x.mode],
        value: Number(
          ex[x.mode]
            .labeled_money_moved_before_any_endpoint_flag_by_payment_currency[
            currency
          ],
        ),
      })),
      { unit: currency, color: "blue" },
    )}<p class="metric-definition">${h(currency)} shown independently. Observed-ledger simulated exposure is not proven financial loss or money prevented. Currencies are never summed or converted.</p></div><div class="panel-foot">${source(d.rules.source, "Currency-separated source and definitions")}</div></section>${allocation(d)}${panel(
      "Rule reason mentions",
      "Multiple codes can appear on one candidate",
      barList(
        Object.entries(d.rules.reason_mentions)
          .map(([key, value]) => ({ label: C.familyLabels[key] || key, value }))
          .sort((a, b) => b.value - a.value)
          .slice(0, 7),
        "reason-code mentions",
      ),
      "<span>Mentions can exceed candidate count; family sums can include paired explanatory codes.</span>" +
        source(d.rules.source),
    )}`;
  }
  function health(S) {
    const x = S.health,
      d = S.research;
    const live = `${S.healthError ? '<div class="notice danger">' + h(S.healthError) + " · Displaying the last successful health response where available.</div>" : ""}<div class="status-grid"><article class="status-item"><small>API response</small><strong>${x && !S.healthError ? '<span class="health-dot"></span>Reachable' : S.healthError ? '<span class="health-dot error"></span>Unavailable' : "Checking…"}</strong><small>GET /health · periodic live check</small></article><article class="status-item"><small>Candidate persistence</small><strong>${x ? h(x.store === "redis" ? "Redis" : "In-memory fallback") : "Unavailable"}</strong><small>${x?.store === "redis" ? "Redis connectivity reported by store" : "Memory mode is valid; Redis is optional"}</small></article><article class="status-item"><small>SSE stream</small><strong>${h(S.connection)}</strong><small>Reconnects observed this page: ${S.reconnects}</small></article></div><div class="mini-stat-list" style="margin-top:20px">${[
      ["Active records retained", x?.recent_flags],
      ["Slow subscriber disconnects", x?.dropped_events],
      ["Bounded history evictions", x?.history_evictions],
      ["Current SSE subscribers", x?.subscribers],
    ]
      .map(
        ([label, value]) =>
          `<div class="mini-stat"><span>${h(label)}</span><strong class="mono">${value == null ? "Unavailable" : n(value)}</strong></div>`,
      )
      .join(
        "",
      )}</div><p class="metric-definition">History evictions are bounded retention, not proof of lost accepted candidates. Slow-subscriber counters can indicate disconnect/recovery events. Last health check: ${S.healthAt ? h(C.date(new Date(S.healthAt).toISOString())) : "Pending"}.</p>`;
    return (
      panel(
        "Live service health",
        "Current API response and this browser session",
        live,
        source("health"),
      ) +
      (!d
        ? researchReady(S)
        : `${panel("Historical performance evidence", "Saved laptop measurements · not current telemetry", `<div class="kpi-grid">${kpi("Offline core throughput", n(Math.min(...d.benchmarks.core.map((r) => r.throughput_events_per_second))), "events/s · minimum of 3 full-data runs", "analytics", d.benchmarks.core_source)}${kpi("Offline core max RSS", n(Math.max(...d.benchmarks.core.map((r) => r.peak_rss_bytes)) / 1e9, 3) + " GB", "Compiled core process only", "health", d.benchmarks.core_source)}${kpi("Redis lookup p99", n(d.benchmarks.lookup.p99_ms, 3) + " ms", n(d.benchmarks.lookup.successful) + " successes · " + d.benchmarks.lookup.errors + " errors", "health", d.benchmarks.lookup_source)}${kpi("Input → SSE p99", n(d.benchmarks.fixture_p99_ms, 3) + " ms", "Worst of repaired default-queue fixtures", "live", d.benchmarks.reliability_source)}</div><p class="metric-definition">${h(d.benchmarks.fixture_scope)} Hardware: ${h(d.benchmarks.hardware.CPU)}, ${d.benchmarks.hardware.logical_CPUs} CPUs. These saved tests do not establish live throughput, browser-render latency or combined full-data memory.</p>`)}${panel("Verification boundaries", "Historical reliability evidence", `<div class="mini-stat-list"><div class="mini-stat"><span>Default 24h TTL refresh</span>${badge("Previously verified", "teal")}</div><div class="mini-stat"><span>Natural 24h expiration</span>${badge("Untested", "manual")}</div><div class="mini-stat"><span>Docker Compose</span>${badge("Untested", "manual")}</div><div class="mini-stat"><span>Bounded SSE replay</span>${badge("Previously verified", "teal")}</div><div class="mini-stat"><span>Full-data live browser p99</span>${badge("Unverified", "manual")}</div></div><p class="metric-definition">Current live queue depth, process uptime, graph-engine nodes/edges and transaction processing rate are not published by the existing API.</p>`, source(d.benchmarks.ttl_source))}`)
    );
  }
  function methodology(S) {
    return `<div class="notice amber">UPIShield is a manual-review academic prototype. A candidate is an observed signal requiring human investigation, not a verdict.</div>${panel(
      "How evidence reaches this workspace",
      "Actual retained-candidate architecture",
      `<div class="method-flow">${[
        [
          "01",
          "Transaction replay",
          "Ordered transfers and graph detection run in the producer.",
        ],
        [
          "02",
          "Candidate API",
          "Producer submits an observed candidate; server assigns manual-review status.",
        ],
        [
          "03",
          "Redis / memory",
          "Bounded retention and absolute candidate expiry.",
        ],
        [
          "04",
          "SSE delivery",
          "Stable process-epoch event IDs and bounded reconnect replay.",
        ],
        [
          "05",
          "Human investigation",
          "This read-only workspace displays available evidence.",
        ],
      ]
        .map(
          ([n, t, b]) =>
            `<div class="flow-step"><small>${n}</small><strong>${t}</strong><p>${b}</p></div>`,
        )
        .join("")}</div>`,
    )}${panel("Read the signals correctly", "Definitions and data boundaries", `<h3>Live means candidate intake</h3><p>The feed contains producer-submitted candidates, not a complete transaction stream. Receipt time can be current while the ledger event timestamp is historical. The API does not identify a running producer or deployed model version.</p><h3>Graph context is partial</h3><p>Only explicit sender/receiver pairs in active retained candidates become graph edges. Missing endpoints are counted. Counterparties without a candidate are labeled observed, never legitimate. A cycle/chain reason is not enough to reconstruct its supporting path.</p><h3>Scores and currencies</h3><p>A supplied score refers to a transaction label. It is not an adjudicated account probability. Missing model scores stay “Not supplied.” The legacy risk endpoint can return a numeric zero placeholder; this workspace uses score availability from actual candidate records. Currency and payment format are absent from the live contract, so amounts remain source units and are never aggregated as INR.</p><h3>Temporal and evaluation scope</h3><p>The documented engine uses a 24-hour graph and pre-group state for equal timestamps. Processing latency measures computation/transport. Time-to-flag starts at first labeled activity and can be hours or days; medians over detected accounts exclude censored accounts. Offline research comparisons use already-examined synthetic data and do not establish independent generalization.</p><h3>Safety and release</h3><p>All financial approval, rejection, freezing and blocking actions are absent. Experimental models and cutoffs remain offline research. AI-review outputs are never training labels. This interface adds no analyst decisions or adjudicated outcomes.</p>`, source("live", "Live API contract"), "prose")}${panel("Source manifest", "Research cards are generated from retained local evidence", S.research ? `<div class="table-scroll"><table><thead><tr><th>Evidence</th><th>Scope</th><th>Provenance</th></tr></thead><tbody>${S.research.sources.map((s) => `<tr><td><span class="mono">${h(s.id)}</span></td><td style="white-space:normal">${h(s.scope)}</td><td>${source(s.id, "View path & SHA-256")}</td></tr>`).join("")}</tbody></table></div><p class="metric-definition">Snapshot built ${h(C.date(S.research.built_at))}. Build time is not a new measurement date.</p>` : researchReady(S))}`;
  }
  // Separate helper avoids shadowing the number formatter in prose-heavy views.
  const number = (v) => C.number(v, 6);
  window.UPIShieldViews = {
    icon,
    badge,
    source,
    panel,
    kpi,
    empty,
    unavailable,
    chips,
    table,
    filters,
    bars,
    barList,
    overview,
    explorer,
    research,
    analytics,
    health,
    methodology,
  };
})(UPIShieldCore);
