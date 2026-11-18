import vm from "node:vm";
import fs from "node:fs";
import assert from "node:assert/strict";
import { test } from "node:test";
const code = fs.readFileSync(
  new URL("../../internal/api/static/app.js", import.meta.url),
  "utf8",
);
const tick = () => new Promise((r) => setImmediate(r));
function harness() {
  const nodes = new Map(),
    callbacks = [],
    sources = [],
    timers = new Map(),
    intervals = new Map(),
    listeners = {};
  let seq = 0;
  const make = () => ({
    textContent: "",
    className: "",
    hidden: false,
    children: [],
    append(...a) {
      this.children.push(...a);
    },
    appendChild(a) {
      this.children.push(a);
    },
    prepend(a) {
      this.children.unshift(a);
    },
    replaceChildren() {
      this.children = [];
    },
    removeChild(a) {
      this.children.splice(this.children.indexOf(a), 1);
    },
    get lastElementChild() {
      return this.children.at(-1);
    },
  });
  const get = (id) => {
    if (!nodes.has(id)) nodes.set(id, make());
    return nodes.get(id);
  };
  const snapshot = {
    flags: [
      {
        id: 1,
        account_id: "42",
        expires_at: new Date(Date.now() + 3600000).toISOString(),
        amount: 1,
        reason_codes: ["RULE"],
      },
    ],
    cursor: "epoch:1",
  };
  const enhanced = {
    onData(rows) {
      callbacks.push({ type: "data", ids: rows.map((x) => x.id) });
    },
    onSnapshot(rows) {
      callbacks.push({ type: "snapshot", ids: rows.map((x) => x.id) });
    },
    onArrival(flag) {
      callbacks.push({ type: "arrival", id: flag.id });
    },
    onBackend() {},
    onConnection() {},
    onGap(data) {
      callbacks.push({ type: "gap", data });
    },
    onSnapshotError() {},
  };
  class Source {
    constructor(url) {
      this.url = url;
      this.handlers = {};
      this.closed = false;
      sources.push(this);
    }
    addEventListener(n, fn) {
      this.handlers[n] = fn;
    }
    close() {
      this.closed = true;
    }
  }
  const window = {
    UPIShield: enhanced,
    setTimeout(fn, delay) {
      const id = ++seq;
      timers.set(id, { fn, delay });
      return id;
    },
    clearTimeout(id) {
      timers.delete(id);
    },
    setInterval(fn) {
      const id = ++seq;
      intervals.set(id, fn);
      return id;
    },
    clearInterval(id) {
      intervals.delete(id);
    },
    addEventListener(name, fn) {
      listeners[name] = fn;
    },
  };
  const ctx = {
    document: { getElementById: get, createElement: make },
    window,
    AbortController,
    EventSource: Source,
    fetch: async (url) =>
      url === "/health"
        ? {
            ok: true,
            json: async () => ({
              store: "redis",
              automated_actions_allowed: false,
            }),
          }
        : { ok: true, json: async () => snapshot },
  };
  vm.runInNewContext(code, ctx);
  return {
    get,
    window,
    callbacks,
    sources,
    timers,
    intervals,
    listeners,
    snapshot,
  };
}
test("enhanced SSE transport starts from snapshot cursor and deduplicates live events", async () => {
  const h = harness();
  await tick();
  assert.equal(h.sources[0].url, "/events?after=epoch%3A1");
  assert.equal(h.callbacks.filter((x) => x.type === "arrival").length, 0);
  const source = h.sources[0],
    event = {
      data: JSON.stringify({ flag: { ...h.snapshot.flags[0], id: 2 } }),
      lastEventId: "epoch:2",
    };
  source.handlers.flag(event);
  source.handlers.flag(event);
  assert.equal(h.callbacks.filter((x) => x.type === "arrival").length, 1);
  assert.deepEqual(
    Array.from(h.callbacks.filter((x) => x.type === "data").at(-1).ids),
    [2, 1],
  );
  source.onerror();
  assert.equal(source.closed, false);
  assert.equal(h.sources.length, 1, "native reconnect retains Last-Event-ID");
});
test("reset exposes a gap and refreshes snapshot without inventing session arrivals", async () => {
  const h = harness();
  await tick();
  h.sources[0].handlers.reset({ data: '{"reason":"cursor_expired"}' });
  await tick();
  assert.equal(h.sources.length, 2);
  assert.equal(h.sources[0].closed, true);
  assert.equal(
    h.callbacks.filter((x) => x.type === "gap")[0].data,
    '{"reason":"cursor_expired"}',
  );
  assert.equal(h.callbacks.filter((x) => x.type === "arrival").length, 0);
});
test("malformed and expired events do not create candidate rows", async () => {
  const h = harness();
  await tick();
  const s = h.sources[0];
  s.handlers.flag({ data: "not json" });
  s.handlers.flag({
    data: JSON.stringify({
      flag: {
        ...h.snapshot.flags[0],
        id: 3,
        expires_at: new Date(0).toISOString(),
      },
    }),
  });
  assert.equal(h.callbacks.filter((x) => x.type === "arrival").length, 0);
});
test("browser candidate buffer stays bounded at 1000 and pagehide cleans up delivery/timers", async () => {
  const h = harness();
  await tick();
  const s = h.sources[0];
  for (let id = 2; id <= 1300; id++)
    s.handlers.flag({
      data: JSON.stringify({ flag: { ...h.snapshot.flags[0], id } }),
      lastEventId: "epoch:" + id,
    });
  assert.equal(
    h.callbacks.filter((x) => x.type === "data").at(-1).ids.length,
    1000,
  );
  assert.equal(h.get("session-count").textContent, 1299);
  h.listeners.pagehide();
  assert.equal(s.closed, true);
  assert.equal(h.intervals.size, 0);
  assert.equal(h.timers.size, 0);
});
