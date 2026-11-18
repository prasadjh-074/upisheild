(function () {
  "use strict";
  const enhanced = window.UPIShield;
  const maxVisible = enhanced ? 1000 : 100;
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
  let stopped = false;
  let recoveryVersion = 0;
  let retryTimer;
  let snapshotController;
  const seen = new Set();

  function setStatus(label, state) {
    statusText.textContent = label;
    statusDot.className = "status-dot " + state;
    if (enhanced) enhanced.onConnection(label, state);
  }

  function text(value, fallback) {
    return value === undefined || value === null || value === ""
      ? fallback || "—"
      : String(value);
  }

  function formatTime(epoch) {
    if (!epoch) return "—";
    return new Date(Number(epoch) * 1000).toLocaleString([], {
      dateStyle: "medium",
      timeStyle: "medium",
    });
  }

  function addMeta(parent, label, value) {
    const wrapper = document.createElement("div");
    const labelNode = document.createElement("span");
    labelNode.className = "meta-label";
    labelNode.textContent = label;
    const valueNode = document.createElement("strong");
    valueNode.className = "meta-value";
    valueNode.textContent = value;
    wrapper.append(labelNode, valueNode);
    parent.appendChild(wrapper);
  }

  function render(flag) {
    if (enhanced) {
      enhanced.onData(candidates, { flag: flag, received: received });
      return;
    }
    const card = document.createElement("article");
    card.className = "candidate-card";
    const identity = document.createElement("div");
    addMeta(identity, "Account", text(flag.account_id));
    addMeta(
      identity,
      "Source row",
      text(flag.source_row_position, "Not supplied"),
    );
    const amount = document.createElement("div");
    addMeta(
      amount,
      "Amount",
      Number(flag.amount || 0).toLocaleString([], {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }),
    );
    addMeta(
      amount,
      "Model score",
      flag.model_score === undefined
        ? "Not supplied"
        : Number(flag.model_score).toFixed(4),
    );
    const timing = document.createElement("div");
    addMeta(timing, "Detection time", formatTime(flag.detection_timestamp));
    addMeta(timing, "Release", "Manual review only");
    const reasons = document.createElement("div");
    const label = document.createElement("span");
    label.className = "meta-label";
    label.textContent = "Reason codes";
    reasons.appendChild(label);
    const chips = document.createElement("div");
    chips.className = "reason-list";
    (flag.reason_codes || []).forEach(function (reason) {
      const chip = document.createElement("span");
      chip.className = "reason";
      chip.textContent = reason;
      chips.appendChild(chip);
    });
    reasons.appendChild(chips);
    card.append(identity, amount, timing, reasons);
    list.prepend(card);
    while (list.children.length > maxVisible)
      list.removeChild(list.lastElementChild);
    empty.hidden = list.children.length > 0;
    queueCount.textContent = list.children.length;
    queueNote.textContent =
      list.children.length +
      " most recent candidate" +
      (list.children.length === 1 ? "" : "s");
  }

  function add(flag, live) {
    if (
      !flag ||
      !flag.account_id ||
      !flag.expires_at ||
      Date.parse(flag.expires_at) <= Date.now()
    )
      return;
    const key = String(flag.id);
    if (seen.has(key)) return;
    seen.add(key);
    if (seen.size > 2000) seen.delete(seen.values().next().value);
    if (live) received += 1;
    sessionCount.textContent = received;
    if (enhanced && live) enhanced.onArrival(flag);
    candidates.unshift(flag);
    if (candidates.length > maxVisible) candidates.pop();
    render(flag);
  }

  async function loadRecent(version = recoveryVersion) {
    let timeout;
    snapshotController =
      typeof AbortController !== "undefined" ? new AbortController() : null;
    if (snapshotController) {
      const controller = snapshotController;
      timeout = window.setTimeout(function () {
        controller.abort();
      }, 6000);
    }
    let payload;
    try {
      const response = await fetch("/api/flags?limit=" + maxVisible, {
        headers: { Accept: "application/json" },
        ...(snapshotController ? { signal: snapshotController.signal } : {}),
      });
      if (!response.ok) throw new Error("recent candidates unavailable");
      payload = await response.json();
    } finally {
      if (timeout !== undefined && window.clearTimeout)
        window.clearTimeout(timeout);
    }
    if (stopped || version !== recoveryVersion) return false;
    candidates.length = 0;
    list.replaceChildren();
    seen.clear();
    cursor = payload.cursor || "";
    needsSnapshot = false;
    (payload.flags || [])
      .slice()
      .reverse()
      .forEach(function (flag) {
        add(flag, false);
      });
    empty.hidden = list.children.length > 0;
    queueCount.textContent = list.children.length;
    queueNote.textContent = list.children.length + " active recent candidates";
    if (enhanced) enhanced.onSnapshot(candidates, cursor);
    return true;
  }

  async function loadBackendStatus() {
    try {
      const response = await fetch("/health", {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!response.ok) throw new Error("backend health unavailable");
      const health = await response.json();
      const stores = {
        redis: "Redis-backed candidate store",
        memory: "In-memory fallback store",
      };
      const storeLabel =
        stores[health.store] || "Candidate store status unknown";
      const safetyLabel =
        health.automated_actions_allowed === false
          ? "automated actions disabled"
          : "safety status unavailable";
      backendStatus.textContent = storeLabel + " • " + safetyLabel;
      if (enhanced) enhanced.onBackend(health);
    } catch (_) {
      backendStatus.textContent = "Candidate store status unavailable";
    }
  }

  function recoverSnapshot() {
    if (stopped) return;
    if (retryTimer !== undefined && window.clearTimeout)
      window.clearTimeout(retryTimer);
    if (snapshotController) snapshotController.abort();
    const version = ++recoveryVersion;
    loadRecent(version)
      .then(function (loaded) {
        if (loaded && !stopped) connect();
      })
      .catch(function () {
        if (stopped || version !== recoveryVersion) return;
        setStatus("Reconnecting", "reconnecting");
        if (enhanced && enhanced.onSnapshotError) enhanced.onSnapshotError();
        retryTimer = window.setTimeout(recoverSnapshot, 2000);
      });
  }

  function connect() {
    if (stopped) return;
    if (source) source.close();
    setStatus("Connecting", "connecting");
    source = new EventSource(
      "/events" + (cursor ? "?after=" + encodeURIComponent(cursor) : ""),
    );
    source.onopen = function () {
      if (needsSnapshot) {
        source.close();
        recoverSnapshot();
        return;
      }
      setStatus("Live", "live");
    };
    source.addEventListener("flag", function (event) {
      try {
        const payload = JSON.parse(event.data);
        cursor = event.lastEventId || cursor;
        add(payload.flag, true);
      } catch (_) {
        /* keep stream alive */
      }
    });
    source.addEventListener("reset", function (event) {
      if (enhanced) enhanced.onGap(event && event.data);
      source.close();
      setStatus("Recovery window expired — refreshing", "reconnecting");
      needsSnapshot = true;
      recoverSnapshot();
    });
    source.onerror = function () {
      setStatus("Reconnecting", "reconnecting");
      // Keep this EventSource: native retry preserves Last-Event-ID.
    };
  }

  const pruneTimer = window.setInterval(function () {
    if (stopped) return;
    const active = candidates.filter(function (flag) {
      return Date.parse(flag.expires_at) > Date.now();
    });
    if (active.length === candidates.length) return;
    candidates.length = 0;
    list.replaceChildren();
    active
      .slice()
      .reverse()
      .forEach(function (flag) {
        candidates.unshift(flag);
        render(flag);
      });
    empty.hidden = candidates.length > 0;
    queueCount.textContent = candidates.length;
    queueNote.textContent = candidates.length + " active recent candidates";
    if (enhanced) enhanced.onSnapshot(candidates, cursor);
  }, 1000);
  window.UPIShieldTransport = {
    refresh: function () {
      if (source) source.close();
      needsSnapshot = true;
      recoverSnapshot();
    },
  };
  if (window.addEventListener)
    window.addEventListener("pagehide", function () {
      stopped = true;
      if (source) source.close();
      if (snapshotController) snapshotController.abort();
      if (window.clearInterval) window.clearInterval(pruneTimer);
      if (window.clearTimeout) window.clearTimeout(retryTimer);
    });
  loadBackendStatus();
  loadRecent(0)
    .catch(function () {
      queueNote.textContent = "Waiting for the API…";
      if (enhanced && enhanced.onSnapshotError) enhanced.onSnapshotError();
    })
    .finally(function () {
      if (!stopped && recoveryVersion === 0) connect();
    });
})();
