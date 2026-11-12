(function () {
  "use strict";
  const maxVisible = 100;
  const list = document.getElementById("candidate-list");
  const empty = document.getElementById("empty-state");
  const sessionCount = document.getElementById("session-count");
  const queueCount = document.getElementById("queue-count");
  const queueNote = document.getElementById("queue-note");
  const statusText = document.getElementById("connection-status");
  const statusDot = document.getElementById("status-dot");
  const backendStatus = document.getElementById("backend-status");
  const candidates = [];
  let received = 0;
  let source;
  let cursor = "";
  let needsSnapshot = true;
  const seen = new Set();

  function setStatus(label, state) {
    statusText.textContent = label;
    statusDot.className = "status-dot " + state;
  }

  function text(value, fallback) {
    return value === undefined || value === null || value === "" ? (fallback || "—") : String(value);
  }

  function formatTime(epoch) {
    if (!epoch) return "—";
    return new Date(Number(epoch) * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "medium" });
  }

  function addMeta(parent, label, value) {
    const wrapper = document.createElement("div");
    const labelNode = document.createElement("span"); labelNode.className = "meta-label"; labelNode.textContent = label;
    const valueNode = document.createElement("strong"); valueNode.className = "meta-value"; valueNode.textContent = value;
    wrapper.append(labelNode, valueNode); parent.appendChild(wrapper);
  }

  function render(flag) {
    const card = document.createElement("article"); card.className = "candidate-card";
    const identity = document.createElement("div");
    addMeta(identity, "Account", text(flag.account_id));
    addMeta(identity, "Source row", text(flag.source_row_position, "Not supplied"));
    const amount = document.createElement("div");
    addMeta(amount, "Amount", Number(flag.amount || 0).toLocaleString([], { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
    addMeta(amount, "Model score", flag.model_score === undefined ? "Not supplied" : Number(flag.model_score).toFixed(4));
    const timing = document.createElement("div");
    addMeta(timing, "Detection time", formatTime(flag.detection_timestamp));
    addMeta(timing, "Release", "Manual review only");
    const reasons = document.createElement("div");
    const label = document.createElement("span"); label.className = "meta-label"; label.textContent = "Reason codes"; reasons.appendChild(label);
    const chips = document.createElement("div"); chips.className = "reason-list";
    (flag.reason_codes || []).forEach(function (reason) { const chip = document.createElement("span"); chip.className = "reason"; chip.textContent = reason; chips.appendChild(chip); });
    reasons.appendChild(chips);
    card.append(identity, amount, timing, reasons);
    list.prepend(card);
    while (list.children.length > maxVisible) list.removeChild(list.lastElementChild);
    empty.hidden = list.children.length > 0;
    queueCount.textContent = list.children.length;
    queueNote.textContent = list.children.length + " most recent candidate" + (list.children.length === 1 ? "" : "s");
  }

  function add(flag, live) {
    if (!flag || !flag.account_id || !flag.expires_at || Date.parse(flag.expires_at) <= Date.now()) return;
    const key = String(flag.id);
    if (seen.has(key)) return;
    seen.add(key); if (seen.size > 2000) seen.delete(seen.values().next().value);
    if (live) received += 1; sessionCount.textContent = received;
    candidates.unshift(flag); if (candidates.length > maxVisible) candidates.pop(); render(flag);
  }

  async function loadRecent() {
    const response = await fetch("/api/flags?limit=" + maxVisible, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("recent candidates unavailable");
    const payload = await response.json();
    candidates.length = 0; list.replaceChildren(); seen.clear();
    cursor = payload.cursor || ""; needsSnapshot = false;
    (payload.flags || []).slice().reverse().forEach(function(flag) { add(flag, false); });
    empty.hidden = list.children.length > 0;
    queueCount.textContent = list.children.length;
    queueNote.textContent = list.children.length + " active recent candidates";
  }

  async function loadBackendStatus() {
    try {
      const response = await fetch("/health", { headers: { Accept: "application/json" }, cache: "no-store" });
      if (!response.ok) throw new Error("backend health unavailable");
      const health = await response.json();
      const stores = { redis: "Redis-backed candidate store", memory: "In-memory fallback store" };
      const storeLabel = stores[health.store] || "Candidate store status unknown";
      const safetyLabel = health.automated_actions_allowed === false
        ? "automated actions disabled"
        : "safety status unavailable";
      backendStatus.textContent = storeLabel + " • " + safetyLabel;
    } catch (_) {
      backendStatus.textContent = "Candidate store status unavailable";
    }
  }

  function recoverSnapshot() {
    loadRecent().then(connect).catch(function () {
      setStatus("Reconnecting", "reconnecting");
      window.setTimeout(recoverSnapshot, 2000);
    });
  }

  function connect() {
    setStatus("Connecting", "connecting");
    source = new EventSource("/events" + (cursor ? "?after=" + encodeURIComponent(cursor) : ""));
    source.onopen = function () {
      if (needsSnapshot) { source.close(); recoverSnapshot(); return; }
      setStatus("Live", "live");
    };
    source.addEventListener("flag", function (event) {
      try { const payload = JSON.parse(event.data); cursor = event.lastEventId || cursor; add(payload.flag, true); } catch (_) { /* keep stream alive */ }
    });
    source.addEventListener("reset", function () {
      source.close(); setStatus("Recovery window expired — refreshing", "reconnecting");
      needsSnapshot = true; recoverSnapshot();
    });
    source.onerror = function () {
      setStatus("Reconnecting", "reconnecting");
      // Keep this EventSource: native retry preserves Last-Event-ID.
    };
  }

  window.setInterval(function () {
    const active = candidates.filter(function(flag) { return Date.parse(flag.expires_at) > Date.now(); });
    if (active.length === candidates.length) return;
    candidates.length = 0; list.replaceChildren();
    active.slice().reverse().forEach(function(flag) { candidates.unshift(flag); render(flag); });
    empty.hidden = candidates.length > 0; queueCount.textContent = candidates.length;
    queueNote.textContent = candidates.length + " active recent candidates";
  }, 1000);
  loadBackendStatus();
  loadRecent().catch(function () { queueNote.textContent = "Waiting for the API…"; }).finally(connect);
}());
