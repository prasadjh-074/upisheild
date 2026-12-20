/* Application controller. Candidate retention and financial policy remain on the existing API. */
(function (C, V) {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const h = C.escape;
  const routes = {
    overview: [
      "Overview",
      "Monitoring overview",
      "A bounded view of observed candidate evidence and system connectivity.",
    ],
    live: [
      "Live Monitor",
      "Live Candidate Feed",
      "Follow incoming review candidates. This is not the complete transaction ledger.",
    ],
    explorer: [
      "Transaction Explorer",
      "Explore retained evidence",
      "Search actual retrieved candidates, with explicit limits on historical coverage.",
    ],
    network: [
      "Network Intelligence",
      "Follow the observed connections",
      "Directed candidate links. Explore relationships without inferring missing transfers.",
    ],
    alerts: [
      "Risk & Alerts",
      "Review candidate center",
      "Investigate reported signals. A candidate is a prompt for human review, not a verdict.",
    ],
    account: [
      "Account Investigation",
      "Account investigation",
      "Inspect available candidate context and the existing account lookup response.",
    ],
    analytics: [
      "Detection Analytics",
      "Detection in perspective",
      "Historical rule coverage, review burden and streaming-versus-batch availability.",
    ],
    research: [
      "ML Research",
      "Research, with its limits",
      "Read-only experiments, locked operating points and cross-format limitations.",
    ],
    health: [
      "System Health",
      "Connection & system evidence",
      "Current connectivity alongside clearly separated, saved performance measurements.",
    ],
    methodology: [
      "About / Methodology",
      "Understand the evidence",
      "How UPIShield works, what this workspace can show, and where its evidence stops.",
    ],
  };
  const S = {
    rows: [],
    health: null,
    healthError: "",
    healthAt: 0,
    research: null,
    researchError: "",
    connection: "Connecting",
    reconnects: 0,
    route: "",
    filters: { live: {}, explorer: {}, alerts: {} },
    pages: { explorer: 1, alerts: 1 },
    window: 0,
    paused: false,
    pausedRows: [],
    pending: 0,
    liveLimit: 50,
    researchPeriod: "historical",
    exposureCurrency: "Rupee",
    accountID: "",
    risk: null,
    riskError: "",
    riskLoading: false,
    graph: null,
    graphError: "",
    graphLoading: false,
    graphDirty: 0,
    selectedNode: "",
    graphQuery: {
      account: "",
      hops: "1",
      limit: "120",
      window_seconds: "86400",
      basis: "received",
      until: "",
    },
    graphFamily: "all",
    graphLayout: "circle",
    snapshotLoaded: false,
    snapshotError: false,
  };
  let renderTimer,
    inputTimer,
    healthTimer,
    toastTimer,
    graphTicket = 0,
    accountTicket = 0;
  let cy,
    libraryPromise,
    disposed = false,
    rendering = false,
    returnFocus;
  const positions = new Map();
  const newIDs = new Map();
  const liveSources = {
    live: {
      path: "GET /api/flags?limit=1000 + /events",
      scope:
        "Active, bounded candidate records only. Counts are not all transactions or lifetime totals. No currency, payment format, calibrated severity or deployed model identity is published.",
    },
    health: {
      path: "GET /health",
      scope:
        "Latest observed API health. Slow-subscriber disconnections and bounded history evictions are distinct from lost accepted candidates. No live graph-engine state, processing throughput or uptime is supplied.",
    },
    network: {
      path: "GET /api/network",
      scope:
        "Read-only projection of explicit endpoints in at most 1,000 active retained candidates. Maximum 80 nodes, 200 edges and two neighborhood hops. No inferred paths or graph-engine state.",
    },
  };

  function focusKey(el) {
    if (!el) return null;
    if (el.id)
      return { id: el.id, start: el.selectionStart, end: el.selectionEnd };
    for (const name of [
      "data-detail",
      "data-account",
      "data-source",
      "data-page",
      "data-export",
    ]) {
      if (!el.hasAttribute?.(name)) continue;
      let selector =
        "button[" + name + '="' + CSS.escape(el.getAttribute(name)) + '"]';
      if (el.classList.contains("row-action")) selector += ".row-action";
      if (el.hasAttribute("data-context"))
        selector += '[data-context="' + CSS.escape(el.dataset.context) + '"]';
      const matches = [...document.querySelectorAll(selector)].filter(
        (node) => node.getClientRects().length,
      );
      return { selector, index: matches.indexOf(el) };
    }
    return null;
  }
  function resolveFocus(key) {
    if (!key) return null;
    if (key.id) return $(key.id);
    return [...document.querySelectorAll(key.selector)].filter(
      (node) => node.getClientRects().length,
    )[Math.max(0, key.index)];
  }
  function preserveFocus(action) {
    const saved = focusKey(document.activeElement);
    action();
    const next = resolveFocus(saved);
    if (next && next !== document.activeElement) {
      next.focus({ preventScroll: true });
      if (typeof next.setSelectionRange === "function" && saved.start != null) {
        try {
          next.setSelectionRange(saved.start, saved.end);
        } catch (_) {
          /* non-text input */
        }
      }
    }
  }
  function scheduleRender() {
    if (disposed || renderTimer) return;
    renderTimer = window.setTimeout(() => {
      renderTimer = null;
      render();
    }, 90);
  }
  function toast(text) {
    $("toast").textContent = text;
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      $("toast").hidden = true;
    }, 3500);
  }
  function footer() {
    $("queue-count").textContent = C.number(
      S.rows.filter((r) => C.active(r)).length,
    );
    if (S.healthAt)
      $("last-update").textContent =
        "API checked " +
        new Date(S.healthAt).toISOString().slice(11, 19) +
        " UTC";
  }
  function render() {
    if (disposed || rendering) return;
    rendering = true;
    try {
      footer();
      if (S.route === "live") {
        preserveFocus(renderLive);
        return;
      }
      if (S.route === "network") {
        renderGraphStatus();
        return;
      }
      if (["explorer", "alerts"].includes(S.route))
        S.pages[S.route] = Math.max(
          1,
          Math.min(
            S.pages[S.route],
            Math.ceil(C.filter(S.rows, S.filters[S.route]).length / 25) || 1,
          ),
        );
      const view =
        S.route === "account"
          ? accountView()
          : ["explorer", "alerts"].includes(S.route)
            ? V.explorer(S, S.route)
            : V[S.route](S);
      preserveFocus(() => {
        $("view").innerHTML = view;
      });
      $("page-error").hidden = true;
    } catch (error) {
      $("page-error").textContent =
        "This view could not be displayed. " +
        error.message +
        ". Refresh data to retry.";
      $("page-error").hidden = false;
      console.error("Workspace view failed", error);
    } finally {
      rendering = false;
    }
  }
  function renderLive() {
    const rows = C.filter(S.paused ? S.pausedRows : S.rows, S.filters.live);
    $("live-filter-host").innerHTML = V.filters(S.filters.live, "live");
    $("pause-feed").disabled = !S.snapshotLoaded;
    $("pause-feed").textContent = S.paused ? "Resume display" : "Pause display";
    $("pause-feed").setAttribute("aria-pressed", String(S.paused));
    $("pause-note").textContent = S.paused
      ? "Display paused. " +
        S.pending +
        " new arrivals while paused; live retention remains bounded to 1,000."
      : "";
    $("queue-note").textContent = S.snapshotLoaded
      ? C.number(rows.length) +
        " matching active candidates · showing up to " +
        S.liveLimit +
        " · receipt order"
      : S.snapshotError
        ? "Candidate snapshot unavailable. Reconnecting automatically; refresh data to retry."
        : "Loading the active candidate snapshot…";
    $("empty-state").hidden = rows.length > 0 || !S.snapshotLoaded;
    $("candidate-list").innerHTML = rows.length
      ? V.table(rows, { limit: S.liveLimit, paginate: false, context: "live" })
      : "";
    $("candidate-list")
      .querySelectorAll("[data-candidate-row]")
      .forEach((row) => {
        if ((newIDs.get(Number(row.dataset.candidateRow)) || 0) > Date.now())
          row.classList.add("new-arrival");
      });
  }
  function navigate() {
    const [raw, search = ""] = location.hash.slice(1).split("?");
    const route = routes[raw] ? raw : "overview";
    const previous = S.route;
    if (previous === "network" && route !== "network") destroyGraph();
    S.route = route;
    const params = new URLSearchParams(search);
    if (route === "explorer" && params.has("q")) {
      S.filters.explorer.query = params.get("q");
      S.pages.explorer = 1;
    }
    $("view").hidden = route === "live";
    $("live-panel").hidden = route !== "live";
    $("page-title").textContent = routes[route][1];
    $("page-description").textContent = routes[route][2];
    $("page-eyebrow").textContent = ["research", "analytics"].includes(route)
      ? "OFFLINE EVIDENCE / READ-ONLY"
      : "INTELLIGENCE WORKSPACE";
    $("breadcrumb-current").textContent = routes[route][0];
    document.title = "UPIShield · " + routes[route][0];
    document.querySelectorAll(".nav-link").forEach((a) => {
      const current = a.dataset.route === route;
      a.classList.toggle("active", current);
      if (current) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    closeNav();
    $("page-error").hidden = true;
    if (raw && !routes[raw]) toast("Unknown view. Showing overview.");
    if (route === "network") {
      const id = params.get("id");
      if (id && /^\d+$/.test(id)) S.graphQuery.account = id;
      $("view").innerHTML = networkView();
      loadGraph();
    } else if (route === "account") {
      const id = params.get("id") || "";
      if (id !== S.accountID) {
        S.accountID = id;
        S.risk = null;
        S.riskError = "";
      }
      render();
      if (id) lookupAccount(id);
    } else render();
    if (previous && previous !== route)
      $("main").focus({ preventScroll: true });
  }
  function setTheme(theme) {
    document.documentElement.dataset.theme = theme;
    $("theme-toggle").innerHTML = V.icon(theme === "dark" ? "sun" : "moon");
    $("theme-toggle").setAttribute(
      "aria-label",
      "Switch to " + (theme === "dark" ? "light" : "dark") + " theme",
    );
    try {
      localStorage.setItem("upishield-theme", theme);
    } catch (_) {
      /* private browsing */
    }
    if (cy) styleGraph();
  }
  function closeNav() {
    document.querySelector(".app-shell").inert = false;
    document.body.classList.remove("nav-open");
    $("menu-toggle").setAttribute("aria-expanded", "false");
    $("nav-scrim").hidden = true;
    $("sidebar").inert = matchMedia("(max-width:1024px)").matches;
  }
  function openNav() {
    document.querySelector(".app-shell").inert = true;
    document.body.classList.add("nav-open");
    $("menu-toggle").setAttribute("aria-expanded", "true");
    $("nav-scrim").hidden = false;
    $("sidebar").inert = false;
    $("navigation").querySelector("[aria-current=page]")?.focus();
  }
  function openDialog(title, content) {
    returnFocus = focusKey(document.activeElement);
    $("detail-content").innerHTML =
      '<div class="drawer-head"><div><div class="eyebrow">EVIDENCE DETAILS</div><h2 id="drawer-title">' +
      h(title) +
      '</h2></div><button class="icon-button" data-close-dialog aria-label="Close details">' +
      V.icon("close") +
      '</button></div><div class="drawer-body">' +
      content +
      "</div>";
    if (!$("detail-dialog").open) $("detail-dialog").showModal();
  }
  function definitionList(entries) {
    return (
      '<dl class="definition-list">' +
      entries
        .map(
          ([k, v]) => "<div><dt>" + h(k) + "</dt><dd>" + h(v) + "</dd></div>",
        )
        .join("") +
      "</dl>"
    );
  }
  function inspectCandidate(id) {
    const r = S.rows.find((x) => String(x.id) === String(id));
    if (!r || !C.active(r)) {
      toast(
        "That candidate is no longer in the active snapshot. Refresh to check retention.",
      );
      return;
    }
    openDialog(
      "Candidate #" + r.id,
      V.badge("Manual review only", "manual") +
        '<p class="metric-definition">Producer-submitted evidence. No account verdict or financial action is implied.</p>' +
        definitionList([
          ["Candidate account", r.account_id],
          ["Source row (zero based)", r.source_row_position ?? "Not supplied"],
          ["Sender", r.from_id || "Not supplied"],
          ["Receiver", r.to_id || "Not supplied"],
          ["Amount", C.money(r.amount)],
          ["Currency / format", "Not supplied by candidate API"],
          ["Reported model score", C.score(r.model_score)],
          ["Model identity", "Not reported"],
          ["Ledger event time", C.date(r.event_timestamp)],
          ["Detection event time", C.date(r.detection_timestamp)],
          [
            "Flag availability event time",
            C.date(r.flag_availability_timestamp),
          ],
          ["API received at", C.date(r.detection_time)],
          ["Absolute expiry", C.date(r.expires_at)],
          ["Decision", r.decision],
          ["Release", r.release_status],
        ]) +
        '<h3>Why the producer flagged it</h3><div class="reason-explanations">' +
        r.reason_codes
          .map(
            (code) =>
              '<article><strong class="mono">' +
              h(code) +
              "</strong><p>" +
              h(C.reason(code).description) +
              "</p></article>",
          )
          .join("") +
        '</div><div class="button-group"><button class="button secondary" data-account="' +
        h(r.account_id) +
        '">Account workspace</button><button class="button secondary" data-network="' +
        h(r.account_id) +
        '">Observed network</button></div><p class="metric-definition">Supporting motif paths, feature attribution and calibrated account-risk probabilities are not present in this payload.</p>',
    );
  }
  function showSource(id) {
    const source =
      liveSources[id] || S.research?.sources.find((x) => x.id === id);
    if (!source) {
      toast("Source manifest is still loading.");
      return;
    }
    openDialog(
      "Source & scope",
      definitionList([
        ["Source", source.path],
        ["Scope", source.scope],
        [
          "SHA-256",
          source.sha256 || "Live API response; not a frozen research artifact",
        ],
      ]) +
        '<p class="metric-definition">Research source paths refer to this repository. The dashboard does not expose arbitrary local files or model weights.</p>',
    );
  }
  function exportRows(context) {
    const rows = C.filter(S.rows, S.filters[context]);
    if (!rows.length) {
      toast("No retrieved records match these filters.");
      return;
    }
    const url = URL.createObjectURL(
      new Blob([C.csv(rows)], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download =
      "upishield-retained-candidates-" +
      new Date().toISOString().slice(0, 10) +
      ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(rows.length + " retrieved records exported.");
  }

  function accountView() {
    const id = S.accountID;
    const form =
      '<form id="account-form" class="account-form"><label class="field grow" for="account-query">Account identifier<input id="account-query" inputmode="numeric" pattern="[0-9]+" required placeholder="Enter a numeric account ID" value="' +
      h(id) +
      '"></label><button class="button" type="submit">Investigate account</button></form>';
    if (!id)
      return V.panel(
        "Start an account investigation",
        "Numeric identifiers from the current candidate feed",
        form +
          V.empty(
            "Which account would you like to inspect?",
            "Look up available active risk flags and retained candidate relationships. No complete account ledger is exposed.",
          ),
      );
    if (!/^\d+$/.test(id))
      return V.panel(
        "Account lookup",
        "Numeric identifiers only",
        form +
          '<p class="notice danger">Enter a valid numeric account identifier.</p>',
      );
    const a = C.account(C.filter(S.rows, {}), id);
    const riskState = S.riskLoading
      ? "Checking…"
      : S.riskError
        ? "Unavailable"
        : S.risk?.flagged
          ? "Active candidate"
          : S.risk
            ? "No active flag"
            : "Not checked";
    return (
      V.panel(
        "Investigating account " + id,
        "Only active retained candidate context is available",
        form,
      ) +
      (S.riskError
        ? '<div class="notice danger">Account lookup failed: ' +
          h(S.riskError) +
          ' <button class="button secondary" data-action="retry-account">Retry</button></div>'
        : "") +
      '<div class="kpi-grid">' +
      V.kpi(
        "Related candidates",
        C.number(a.related.length),
        "Includes either endpoint or candidate account",
        "alerts",
      ) +
      V.kpi(
        "Explicit incoming / outgoing",
        a.incoming.length + " / " + a.outgoing.length,
        "Retained candidate links only",
        "network",
      ) +
      V.kpi(
        "Observed counterparties",
        C.number(a.peers.length),
        "Distinct endpoints in retained evidence",
        "account",
      ) +
      V.kpi(
        "Risk lookup state",
        riskState,
        "Absence of a flag does not establish legitimacy",
        "shield",
        "live",
      ) +
      "</div>" +
      '<div class="grid-even">' +
      V.panel(
        "Available account signals",
        "Candidate evidence, not an adjudicated account probability",
        '<div class="mini-stat-list"><div class="mini-stat"><span>Release policy</span>' +
          V.badge("Manual review only", "manual") +
          '</div><div class="mini-stat"><span>Active candidate-account records</span><strong>' +
          a.flagged.length +
          '</strong></div><div class="mini-stat"><span>Lookup reasons</span><strong>' +
          (S.risk
            ? h((S.risk.reasons || []).join(", ") || "No active reasons")
            : "Awaiting response") +
          '</strong></div></div><p class="metric-definition">The lookup endpoint’s numeric risk_score can be a legacy zero placeholder. Inspect transaction records for actual supplied scores. Amount totals, currency breakdown, all account transactions and verified holding-time estimates are unavailable.</p><button class="button secondary" data-network="' +
          id +
          '">View observed neighborhood</button>',
      ) +
      V.panel(
        "Retained counterparties",
        "Counts are candidate links, not complete transfer frequency",
        V.barList(
          a.peers.slice(0, 8).map(([label, value]) => ({ label, value })),
          "candidate links",
        ),
        V.source("live"),
      ) +
      "</div>" +
      V.panel(
        "Activity timeline",
        "Ledger event time with API receipt time shown separately",
        a.related.length
          ? '<ol class="timeline">' +
              a.related
                .slice()
                .sort(
                  (x, y) =>
                    y.event_timestamp - x.event_timestamp || y.id - x.id,
                )
                .slice(0, 30)
                .map(
                  (r) =>
                    '<li><div class="timeline-dot"></div><div><button class="table-link mono" data-detail="' +
                    r.id +
                    '">Candidate #' +
                    r.id +
                    "</button><strong>" +
                    h(C.date(r.event_timestamp)) +
                    "</strong><p>" +
                    (r.from_id && r.to_id
                      ? h(r.from_id + " → " + r.to_id)
                      : "Endpoints not supplied") +
                    " · " +
                    h(C.money(r.amount)) +
                    "</p>" +
                    V.chips(r.reason_codes) +
                    '<small class="muted">API received ' +
                    h(C.date(r.detection_time)) +
                    "</small></div></li>",
                )
                .join("") +
              "</ol>"
          : V.empty(
              "No related retained evidence",
              "The API may have expired or evicted prior records. An empty view is not proof of legitimate activity.",
            ),
        V.source("live"),
      )
    );
  }
  async function lookupAccount(id) {
    const ticket = ++accountTicket;
    if (!/^\d+$/.test(id)) return;
    S.riskLoading = true;
    S.riskError = "";
    scheduleRender();
    try {
      const response = await C.request("/risk/" + encodeURIComponent(id));
      if (ticket === accountTicket) S.risk = response;
    } catch (error) {
      if (ticket === accountTicket) S.riskError = error.message;
    } finally {
      if (ticket === accountTicket) {
        S.riskLoading = false;
        if (S.route === "account") scheduleRender();
      }
    }
  }

  function networkView() {
    const q = S.graphQuery;
    return (
      '<div class="notice">A partial evidence graph from active retained candidates, not the complete transaction network. Only explicit sender/receiver links are drawn. Motif reason codes do not supply missing path edges.</div>' +
      '<section class="panel"><div class="panel-head"><div><h2>Observed money-flow network</h2><p>Maximum 80 nodes / 200 directed candidate edges · stable layout</p></div>' +
      V.source("network") +
      "</div>" +
      '<form id="network-form" class="filter-bar"><label class="field grow" for="graph-account">Seed account (optional)<input id="graph-account" inputmode="numeric" pattern="[0-9]*" value="' +
      h(q.account) +
      '" placeholder="All retained candidate endpoints"></label>' +
      '<label class="field" for="graph-basis">Time basis<select id="graph-basis"><option value="received" ' +
      (q.basis === "received" ? "selected" : "") +
      '>API receipt time</option><option value="event" ' +
      (q.basis === "event" ? "selected" : "") +
      ">Ledger event time</option></select></label>" +
      '<label class="field" for="graph-window">Window<select id="graph-window">' +
      [
        ["3600", "1 hour"],
        ["21600", "6 hours"],
        ["86400", "24 hours"],
      ]
        .map(
          ([v, l]) =>
            '<option value="' +
            v +
            '" ' +
            (q.window_seconds === v ? "selected" : "") +
            ">" +
            l +
            "</option>",
        )
        .join("") +
      "</select></label>" +
      '<label class="field" for="graph-hops">Neighborhood<select id="graph-hops"><option value="1" ' +
      (q.hops === "1" ? "selected" : "") +
      '>1 hop</option><option value="2" ' +
      (q.hops === "2" ? "selected" : "") +
      ">2 hops</option></select></label>" +
      '<label class="field" for="graph-limit">Edge limit<select id="graph-limit"><option value="60" ' +
      (q.limit === "60" ? "selected" : "") +
      '>60</option><option value="120" ' +
      (q.limit === "120" ? "selected" : "") +
      '>120</option><option value="200" ' +
      (q.limit === "200" ? "selected" : "") +
      '>200</option></select></label><button class="button" type="submit">Load network</button></form>' +
      '<div id="graph-status" class="inline-note" role="status">Loading observed edges…</div><div class="network-workspace"><div class="graph-area"><div class="graph-tools"><button class="icon-button" data-graph="in" aria-label="Zoom in">' +
      V.icon("plus") +
      '</button><button class="icon-button" data-graph="out" aria-label="Zoom out">' +
      V.icon("minus") +
      '</button><button class="icon-button" data-graph="fit" aria-label="Fit graph">' +
      V.icon("fit") +
      '</button><button class="icon-button" data-graph="left" aria-label="Pan graph left">←</button><button class="icon-button" data-graph="right" aria-label="Pan graph right">→</button><label class="compact-label" for="graph-layout">Layout<select id="graph-layout"><option value="circle">Stable circle</option><option value="breadthfirst">Neighborhood</option></select></label></div><div id="graph-canvas" class="graph-canvas" role="img" aria-label="Directed candidate network. Accessible node selector and edge table follow."></div><div id="graph-empty" class="graph-empty" hidden></div><div class="graph-legend"><span class="legend-key amber">Candidate account</span><span class="legend-key blue">Observed counterparty</span><span>Arrow: reported money-flow direction</span></div></div><aside class="node-panel" aria-label="Selected node"><label class="field" for="graph-node">Select an account (keyboard alternative)<select id="graph-node"><option value="">Choose a node</option></select></label><div id="node-detail"></div></aside></div><div class="panel-foot"><span>Counterparties are observed, not classified as legitimate. Currency is not supplied; amounts remain source units.</span>' +
      V.badge("Manual review only", "manual") +
      "</div></section>" +
      '<section class="panel"><div class="panel-head"><div><h2>Accessible observed-edge table</h2><p>These exact transfers support the drawn links; other motif path evidence may be unavailable.</p></div><label class="compact-label" for="graph-family">Highlight reported reason<select id="graph-family"><option value="all">All reasons</option>' +
      Object.entries(C.familyLabels)
        .map(([k, v]) => '<option value="' + k + '">' + h(v) + "</option>")
        .join("") +
      '</select></label></div><div id="graph-edges"></div></section>'
    );
  }
  async function loadGraph() {
    const ticket = ++graphTicket;
    S.graphLoading = true;
    S.graphError = "";
    renderGraphStatus();
    const query = new URLSearchParams(
      Object.entries(S.graphQuery).filter(([, v]) => v !== ""),
    );
    try {
      const data = await C.request("/api/network?" + query);
      if (ticket !== graphTicket || S.route !== "network" || disposed) return;
      S.graph = data;
      S.graphDirty = 0;
      renderEdges();
      await ensureGraphLibrary();
      if (ticket !== graphTicket || S.route !== "network" || disposed) return;
      drawGraph();
    } catch (error) {
      if (ticket === graphTicket) S.graphError = error.message;
    } finally {
      if (ticket === graphTicket && S.route === "network") {
        S.graphLoading = false;
        renderGraphStatus();
      }
    }
  }
  function ensureGraphLibrary() {
    if (window.cytoscape) return Promise.resolve();
    if (libraryPromise) return libraryPromise;
    libraryPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/static/vendor/cytoscape.min.js";
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => {
        libraryPromise = null;
        script.remove();
        reject(
          new Error(
            "Network renderer unavailable. The edge table remains usable.",
          ),
        );
      };
      document.head.appendChild(script);
    });
    return libraryPromise;
  }
  function renderGraphStatus() {
    if (S.route !== "network" || !$("graph-status")) return;
    const g = S.graph;
    $("graph-status").textContent = S.graphLoading
      ? "Loading a bounded network snapshot…"
      : S.graphError
        ? "Network request failed: " + S.graphError
        : !g
          ? "No snapshot loaded."
          : g.nodes.length +
            " accounts · " +
            g.edges.length +
            " explicit edges · " +
            g.missing_endpoint_candidates +
            " candidates without complete endpoints · " +
            g.omitted_edges +
            " edges omitted by limits. " +
            (g.time_basis === "event"
              ? "Ledger event window ends "
              : "API receipt window ends ") +
            C.date(g.until) +
            (S.graphDirty
              ? " · New arrivals available; load network to refresh."
              : "");
    $("graph-status").classList.toggle("text-danger", Boolean(S.graphError));
    if (S.graphError) {
      $("graph-empty").hidden = false;
      $("graph-empty").innerHTML = V.empty(
        "Network unavailable",
        S.graphError,
        '<button class="button secondary" data-action="retry-graph">Retry network</button>',
      );
    }
  }
  function styleGraph() {
    if (!cy) return;
    const style = getComputedStyle(document.documentElement),
      color = (key) => style.getPropertyValue(key).trim();
    cy.style([
      {
        selector: "node",
        style: {
          width: 33,
          height: 33,
          label: "data(label)",
          "font-size": 11,
          color: color("--text"),
          "text-valign": "bottom",
          "text-margin-y": 9,
          "text-background-color": color("--panel"),
          "text-background-opacity": 0.85,
          "text-background-padding": 3,
          "background-color": color("--panel-alt"),
          "border-width": 2,
          "border-color": color("--blue"),
        },
      },
      {
        selector: "node.candidate",
        style: {
          "border-color": color("--amber"),
          "background-color": color("--amber-bg"),
        },
      },
      {
        selector: "edge",
        style: {
          width: 1.5,
          "curve-style": "bezier",
          "target-arrow-shape": "triangle",
          "arrow-scale": 0.8,
          "line-color": color("--line-strong"),
          "target-arrow-color": color("--line-strong"),
          opacity: 0.8,
        },
      },
      {
        selector: "node:selected",
        style: { "border-color": color("--accent"), "border-width": 4 },
      },
      { selector: ".dimmed", style: { opacity: 0.14 } },
      {
        selector: "edge.highlight",
        style: {
          "line-color": color("--accent"),
          "target-arrow-color": color("--accent"),
          width: 3,
          opacity: 1,
        },
      },
    ]);
  }
  function destroyGraph(invalidate = true) {
    if (invalidate) ++graphTicket;
    if (cy) {
      cy.nodes().forEach((node) => positions.set(node.id(), node.position()));
      cy.destroy();
      cy = null;
    }
    // Positions must remain bounded even after many different neighborhoods.
    if (positions.size > 1000) positions.clear();
  }
  function drawGraph() {
    const g = S.graph;
    if (!g || !$("graph-canvas")) return;
    destroyGraph(false);
    $("graph-empty").hidden = g.edges.length > 0;
    if (!g.edges.length)
      $("graph-empty").innerHTML = V.empty(
        "No explicit candidate links",
        "Try a different seed or time basis. Candidates without sender/receiver IDs cannot become graph edges.",
      );
    $("graph-node").innerHTML =
      '<option value="">Choose a node</option>' +
      g.nodes
        .map(
          (node) =>
            '<option value="' +
            h(node.id) +
            '">' +
            h(node.id) +
            (node.has_candidate
              ? " · candidate account"
              : " · observed counterparty") +
            "</option>",
        )
        .join("");
    renderEdges();
    if (!g.nodes.length) {
      $("node-detail").innerHTML =
        '<p class="metric-definition">No nodes in this bounded snapshot.</p>';
      return;
    }
    const elements = C.graphElements(g);
    let allSaved = true;
    for (const element of elements)
      if (element.data.source === undefined) {
        const pos = positions.get(element.data.id);
        if (pos) element.position = pos;
        else allSaved = false;
      }
    cy = window.cytoscape({
      container: $("graph-canvas"),
      elements,
      layout: {
        name: allSaved ? "preset" : S.graphLayout,
        animate: false,
        padding: 50,
        directed: true,
        circle: true,
        spacingFactor: 1.2,
      },
      minZoom: 0.15,
      maxZoom: 3,
      wheelSensitivity: 0.2,
      motionBlur: false,
      hideEdgesOnViewport: g.edges.length > 120,
    });
    styleGraph();
    cy.on("tap", "node", (event) => selectNode(event.target.id()));
    cy.on("tap", "edge", (event) =>
      inspectCandidate(event.target.data("candidateID")),
    );
    cy.on("mouseover", "edge", (event) => {
      const edge = g.edges.find((x) => x.id === event.target.id());
      if (edge)
        $("graph-canvas").title =
          edge.source +
          " → " +
          edge.target +
          " · " +
          C.money(edge.amount) +
          " · " +
          C.date(edge.event_timestamp) +
          " · " +
          edge.reason_codes.join(", ");
    });
    cy.on("mouseout", "edge", () => {
      $("graph-canvas").title = "";
    });
    selectNode(
      g.nodes.some((n) => n.id === S.selectedNode)
        ? S.selectedNode
        : g.nodes[0].id,
    );
    highlightGraph();
  }
  function renderEdges() {
    const g = S.graph;
    if (!g || !$("graph-edges")) return;
    const edges = g.edges.filter(
      (e) =>
        S.graphFamily === "all" ||
        e.reason_codes.some((code) => C.family(code) === S.graphFamily),
    );
    $("graph-edges").innerHTML = edges.length
      ? '<div class="table-scroll" tabindex="0" role="region" aria-label="Observed candidate edges, scroll for all records"><table><thead><tr><th>Candidate</th><th>Sender → receiver</th><th>Amount</th><th>Ledger event (UTC)</th><th>Reported reasons</th></tr></thead><tbody>' +
        edges
          .map(
            (e) =>
              '<tr><td><button class="table-link" data-detail="' +
              e.candidate_id +
              '">#' +
              e.candidate_id +
              '</button></td><td class="mono">' +
              h(e.source) +
              " → " +
              h(e.target) +
              '</td><td class="mono">' +
              h(C.money(e.amount)) +
              "</td><td>" +
              h(C.date(e.event_timestamp)) +
              "</td><td>" +
              V.chips(e.reason_codes) +
              "</td></tr>",
          )
          .join("") +
        "</tbody></table></div>"
      : V.empty(
          "No matching explicit edges",
          "A motif reason may have been reported without its full supporting path in this candidate snapshot.",
        );
  }
  function selectNode(id) {
    S.selectedNode = id;
    const g = S.graph,
      node = g?.nodes.find((x) => x.id === id);
    if (!node || !$("node-detail")) return;
    const incoming = g.edges.filter((e) => e.target === id),
      outgoing = g.edges.filter((e) => e.source === id);
    $("graph-node").value = id;
    if (cy) {
      cy.nodes().unselect();
      cy.getElementById(id).select();
    }
    $("node-detail").innerHTML =
      '<div class="node-identity"><div class="eyebrow">SELECTED ACCOUNT</div><h3 class="mono">' +
      h(id) +
      "</h3>" +
      V.badge(
        node.has_candidate ? "Candidate account" : "Observed counterparty",
        node.has_candidate ? "manual" : "blue",
      ) +
      "</div>" +
      definitionList([
        ["Incoming candidate links", incoming.length],
        ["Outgoing candidate links", outgoing.length],
        ["Currency / account verdict", "Not available"],
      ]) +
      '<div class="button-group"><button class="button secondary" data-account="' +
      h(id) +
      '">Investigate account</button><button class="button secondary" data-expand-node="' +
      h(id) +
      '">Expand to 2 hops</button></div><p class="metric-definition">Only this bounded snapshot is counted. A node without a candidate is not classified as safe. Edge amounts use unknown source units and are not summed.</p>';
  }
  function highlightGraph() {
    if (!cy) return;
    cy.elements().removeClass("dimmed highlight");
    if (S.graphFamily === "all") return;
    cy.edges().forEach((edge) => {
      if (edge.data("reasons").some((code) => C.family(code) === S.graphFamily))
        edge.addClass("highlight");
      else edge.addClass("dimmed");
    });
  }
  function graphControl(action) {
    if (!cy) return;
    if (action === "fit") cy.fit(undefined, 50);
    if (action === "in" || action === "out")
      cy.zoom({
        level: cy.zoom() * (action === "in" ? 1.25 : 0.8),
        renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
      });
    if (action === "left" || action === "right")
      cy.panBy({ x: action === "left" ? -70 : 70, y: 0 });
  }

  async function loadResearch() {
    S.researchError = "";
    scheduleRender();
    try {
      S.research = await C.request("/static/research.json");
    } catch (error) {
      S.researchError = error.message;
    }
    scheduleRender();
  }
  function acceptHealth(health) {
    S.health = health;
    S.healthError = "";
    S.healthAt = Date.now();
    $("safety-banner").hidden = health.automated_actions_allowed === false;
    $("safety-banner").textContent =
      "Safety state is not confirmed. Financial actions remain absent from this interface. Verify the server configuration.";
    const store =
      health.store === "redis"
        ? "Redis-backed candidate store"
        : health.store === "memory"
          ? "In-memory fallback store"
          : "Unknown candidate store";
    $("backend-status").textContent =
      store +
      " · " +
      (health.automated_actions_allowed === false
        ? "automated actions disabled"
        : "safety status unavailable");
    scheduleRender();
  }
  async function checkHealth() {
    try {
      acceptHealth(await C.request("/health"));
    } catch (error) {
      S.healthError = error.message;
      $("backend-status").textContent = "Candidate store status unavailable";
      scheduleRender();
    }
  }
  function refresh() {
    window.UPIShieldTransport?.refresh();
    checkHealth();
    if (S.route === "network") loadGraph();
    if (S.route === "account" && S.accountID) lookupAccount(S.accountID);
    if (S.researchError) loadResearch();
    toast("Refreshing available data.");
  }
  window.UPIShield = {
    onData(rows) {
      S.rows = rows.slice(0, C.MAX_RETAINED);
      scheduleRender();
    },
    onArrival(flag) {
      newIDs.set(flag.id, Date.now() + 6000);
      if (newIDs.size > 1000) newIDs.delete(newIDs.keys().next().value);
      if (S.paused) S.pending++;
      if (S.graph) S.graphDirty++;
    },
    onSnapshot(rows) {
      S.rows = rows.slice(0, C.MAX_RETAINED);
      S.snapshotLoaded = true;
      S.snapshotError = false;
      scheduleRender();
    },
    onSnapshotError() {
      S.snapshotError = true;
      scheduleRender();
    },
    onConnection(label, state) {
      if (state === "reconnecting" && S.connection !== label) S.reconnects++;
      S.connection = label;
      scheduleRender();
    },
    onBackend: acceptHealth,
    onGap(raw) {
      let reason = "Replay retention boundary or server restart";
      try {
        reason = JSON.parse(raw).reason || reason;
      } catch (_) {
        /* no private server errors */
      }
      $("gap-banner").textContent =
        "Stream recovery gap: " +
        reason +
        ". The current retained snapshot will reload. Events outside the supported replay window may be unavailable.";
      $("gap-banner").hidden = false;
    },
  };

  document.addEventListener("click", (event) => {
    const button = event.target.closest("button,[data-source]");
    if (!button) return;
    if (button.dataset.jumpTo) {
      const target = document.getElementById(button.dataset.jumpTo);
      if (target) {
        target.scrollIntoView({
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "instant"
            : "smooth",
          block: "start",
        });
        target.focus({ preventScroll: true });
      }
      return;
    }
    if (button.matches("[data-close-dialog]")) {
      $("detail-dialog").close();
      return;
    }
    if (button.dataset.detail) {
      inspectCandidate(button.dataset.detail);
      return;
    }
    if (button.dataset.source) {
      showSource(button.dataset.source);
      return;
    }
    if (button.dataset.account || button.dataset.network) {
      if ($("detail-dialog").open) $("detail-dialog").close();
      location.hash =
        (button.dataset.account ? "account?id=" : "network?id=") +
        encodeURIComponent(button.dataset.account || button.dataset.network);
      return;
    }
    if (button.dataset.export) {
      exportRows(button.dataset.export);
      return;
    }
    if (button.dataset.page) {
      const context = button.dataset.context;
      S.pages[context] = Math.max(
        1,
        S.pages[context] + Number(button.dataset.page),
      );
      render();
      return;
    }
    if (button.dataset.graph) {
      graphControl(button.dataset.graph);
      return;
    }
    if (button.dataset.expandNode) {
      S.graphQuery.account = button.dataset.expandNode;
      S.graphQuery.hops = "2";
      $("graph-account").value = S.graphQuery.account;
      $("graph-hops").value = "2";
      loadGraph();
      return;
    }
    const actions = {
      "retry-research": loadResearch,
      "retry-graph": loadGraph,
      "retry-account": () => lookupAccount(S.accountID),
    };
    if (actions[button.dataset.action]) actions[button.dataset.action]();
  });
  document.addEventListener("input", (event) => {
    const input = event.target;
    if (!input.dataset.filter || input.tagName === "SELECT") return;
    const context = input.dataset.context;
    S.filters[context][input.dataset.filter] = input.value;
    S.pages[context] = 1;
    clearTimeout(inputTimer);
    inputTimer = setTimeout(render, 180);
  });
  document.addEventListener("change", (event) => {
    const el = event.target;
    if (el.dataset.filter) {
      S.filters[el.dataset.context][el.dataset.filter] = el.value;
      S.pages[el.dataset.context] = 1;
      render();
    }
    if (el.id === "live-limit") {
      S.liveLimit = Number(el.value);
      render();
    }
    if (el.id === "research-period") {
      S.researchPeriod = el.value;
      render();
    }
    if (el.id === "exposure-currency") {
      S.exposureCurrency = el.value;
      render();
    }
    if (el.id === "graph-node") selectNode(el.value);
    if (el.id === "graph-family") {
      S.graphFamily = el.value;
      renderEdges();
      highlightGraph();
    }
    if (el.id === "graph-layout" && cy) {
      S.graphLayout = el.value;
      cy.layout({
        name: el.value,
        animate: false,
        padding: 50,
        directed: true,
        circle: true,
      }).run();
    }
  });
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (form.id === "global-search") {
      event.preventDefault();
      location.hash =
        "explorer?q=" + encodeURIComponent($("global-query").value);
    }
    if (form.id === "account-form") {
      event.preventDefault();
      const id = $("account-query").value.trim();
      if (/^\d+$/.test(id)) {
        if (id === S.accountID) lookupAccount(id);
        else location.hash = "account?id=" + encodeURIComponent(id);
      }
    }
    if (form.id === "network-form") {
      event.preventDefault();
      S.graphQuery = {
        ...S.graphQuery,
        account: $("graph-account").value.trim(),
        basis: $("graph-basis").value,
        hops: $("graph-hops").value,
        window_seconds: $("graph-window").value,
        limit: $("graph-limit").value,
      };
      loadGraph();
    }
  });
  $("pause-feed").addEventListener("click", () => {
    S.paused = !S.paused;
    S.pausedRows = S.paused ? S.rows.slice() : [];
    S.pending = 0;
    render();
  });
  $("refresh-workspace").addEventListener("click", refresh);
  $("theme-toggle").addEventListener("click", () =>
    setTheme(
      document.documentElement.dataset.theme === "dark" ? "light" : "dark",
    ),
  );
  $("menu-toggle").addEventListener("click", () =>
    document.body.classList.contains("nav-open") ? closeNav() : openNav(),
  );
  $("nav-scrim").addEventListener("click", closeNav);
  $("collapse-nav").addEventListener("click", () => {
    const compact = document.body.classList.toggle("compact");
    $("collapse-nav").setAttribute("aria-expanded", String(!compact));
    $("collapse-nav").textContent = compact
      ? "Expand navigation"
      : "Collapse navigation";
    $("collapse-nav").setAttribute(
      "aria-label",
      compact ? "Expand sidebar" : "Collapse sidebar",
    );
  });
  $("detail-dialog").addEventListener("close", () => {
    resolveFocus(returnFocus)?.focus({ preventScroll: true });
  });
  $("detail-dialog").addEventListener("click", (event) => {
    if (event.target === $("detail-dialog")) $("detail-dialog").close();
  });
  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Escape" &&
      document.body.classList.contains("nav-open")
    ) {
      closeNav();
      $("menu-toggle").focus({ preventScroll: true });
    }
    if (event.key === "Tab" && document.body.classList.contains("nav-open")) {
      const focusable = [...$("sidebar").querySelectorAll("a,button")].filter(
        (el) => el.getClientRects().length,
      );
      const first = focusable[0],
        last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    if (
      event.key === "/" &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(
        document.activeElement.tagName,
      ) &&
      !$("detail-dialog").open
    ) {
      event.preventDefault();
      $("global-query").focus();
    }
  });
  document.querySelector(".skip-link").addEventListener("click", (event) => {
    event.preventDefault();
    $("main").focus({ preventScroll: true });
    $("main").scrollIntoView({ block: "start", behavior: "instant" });
  });
  window.addEventListener("hashchange", navigate);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) location.reload();
  });
  matchMedia("(max-width:1024px)").addEventListener("change", closeNav);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !disposed) checkHealth();
  });
  window.addEventListener("pagehide", () => {
    disposed = true;
    clearTimeout(renderTimer);
    clearTimeout(inputTimer);
    clearTimeout(toastTimer);
    clearInterval(healthTimer);
    destroyGraph();
    ++accountTicket;
  });
  $("navigation").innerHTML = Object.entries(routes)
    .map(
      ([route, info], i) =>
        '<a class="nav-link' +
        (i === 6 ? " nav-group-gap" : "") +
        '" href="#' +
        route +
        '" data-route="' +
        route +
        '" title="' +
        info[0] +
        '">' +
        V.icon(route) +
        "<span>" +
        info[0] +
        "</span></a>",
    )
    .join("");
  $("search-icon").innerHTML = V.icon("search");
  $("menu-toggle").innerHTML =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16"/></svg>';
  $("empty-state").querySelector(".empty-symbol").innerHTML = V.icon("network");
  $("demo-banner").hidden =
    new URLSearchParams(location.search).get("demo") !== "1";
  let theme = "dark";
  try {
    theme =
      localStorage.getItem("upishield-theme") === "light" ? "light" : "dark";
  } catch (_) {
    /* no storage */
  }
  setTheme(theme);
  closeNav();
  navigate();
  loadResearch();
  healthTimer = setInterval(() => {
    if (!document.hidden && !disposed) checkHealth();
  }, 15000);
})(UPIShieldCore, UPIShieldViews);
