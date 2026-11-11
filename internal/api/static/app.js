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

  function add(flag) {
    if (!flag || !flag.account_id) return;
    received += 1; sessionCount.textContent = received;
    candidates.unshift(flag); if (candidates.length > maxVisible) candidates.pop(); render(flag);
  }

  async function loadRecent() {
    const response = await fetch("/api/flags?limit=" + maxVisible, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("recent candidates unavailable");
    const payload = await response.json();
    (payload.flags || []).slice().reverse().forEach(add);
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

  function connect() {
    setStatus("Connecting", "connecting");
    source = new EventSource("/events");
    source.onopen = function () { setStatus("Live", "live"); };
    source.addEventListener("flag", function (event) {
      try { const payload = JSON.parse(event.data); add(payload.flag); } catch (_) { /* keep stream alive */ }
    });
    source.onerror = function () {
      setStatus("Reconnecting", "reconnecting");
      if (source) source.close();
      window.setTimeout(connect, 2000);
    };
  }

  loadBackendStatus();
  loadRecent().catch(function () { queueNote.textContent = "Waiting for the API…"; }).finally(connect);
}());
