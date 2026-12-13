import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import fs from "node:fs";
import crypto from "node:crypto";
const root = new URL("../../", import.meta.url);
const code = fs.readFileSync(
  new URL("internal/api/static/core.js", root),
  "utf8",
);
function core(fetch = globalThis.fetch) {
  const ctx = {
    Intl,
    Date,
    fetch,
    AbortController,
    DOMException,
    setTimeout,
    clearTimeout,
  };
  vm.runInNewContext(code, ctx);
  return ctx.UPIShieldCore;
}
const C = core(),
  now = Date.now();
const row = (id, extra = {}) => ({
  id,
  account_id: String(id),
  from_id: "1",
  to_id: "2",
  amount: 10,
  event_timestamp: 1700000000,
  detection_timestamp: 1700000000,
  flag_availability_timestamp: 1700000000,
  detection_time: new Date(now - 60000).toISOString(),
  expires_at: new Date(now + 3600000).toISOString(),
  reason_codes: ["FANIN_3"],
  decision: "manual_review_candidate",
  release_status: "manual_review_only",
  ...extra,
});
test("missing scores, zero scores and source row zero remain distinct", () => {
  assert.equal(C.score(undefined), "Not supplied");
  assert.equal(C.score(null), "Not supplied");
  assert.equal(C.score(0), "0.0000");
  assert.match(
    C.csv([row(1, { source_row_position: 0, model_score: 0 })]),
    /"0","0","FANIN_3"/,
  );
});
test("time-window, expiry, reason, account and amount filters are causal to supplied times", () => {
  const data = [
    row(1),
    row(2, { amount: 50, reason_codes: ["CHAIN_4"], model_score: 0.8 }),
    row(3, { expires_at: new Date(now - 1).toISOString() }),
  ];
  assert.deepEqual(
    Array.from(C.filter(data, { family: "CHAIN" }), (r) => r.id),
    [2],
  );
  assert.equal(C.filter(data, { score: "missing" }).length, 1);
  assert.equal(C.filter(data, { min: "20", max: "55" }).length, 1);
  assert.equal(C.filter(data, { window: 30 }, now).length, 0);
  assert.equal(C.filter(data, { query: "1" }).length, 2);
  assert.equal(C.filter(data, { from: "2024-01-01T00:00" }, now).length, 0);
  assert.equal(data[0].id, 1, "filter must not mutate input order");
});
test("account summaries never infer missing endpoints or sum unknown currencies", () => {
  const result = C.account(
    [row(1), row(2, { from_id: undefined, to_id: undefined })],
    "1",
  );
  assert.equal(result.related.length, 1);
  assert.equal(result.outgoing.length, 1);
  assert.equal(result.peers[0][0], "2");
  assert.equal(result.amount, undefined);
});
test("CSV escapes spreadsheet formulas and HTML output is escaped", () => {
  assert.equal(
    C.escape('<img src=x onerror="x">'),
    "&lt;img src=x onerror=&quot;x&quot;&gt;",
  );
  const csv = C.csv([row(1, { reason_codes: ['=HYPERLINK("x")'] })]);
  assert.match(csv, /'=HYPERLINK/);
  assert.match(csv, /Currency/);
  assert.match(csv, /Not supplied/);
});
test("graph contains only provided nodes and links, including empty input", () => {
  assert.equal(C.graphElements({ nodes: [], edges: [] }).length, 0);
  const elements = C.graphElements({
    nodes: [
      { id: "1", has_candidate: true },
      { id: "2", has_candidate: false },
    ],
    edges: [
      {
        id: "x",
        candidate_id: 1,
        source: "1",
        target: "2",
        amount: 1,
        reason_codes: ["CYCLE_3"],
      },
    ],
  });
  assert.equal(elements.length, 3);
  assert.equal(elements[1].classes, "observed");
  assert.equal(elements[2].data.target, "2");
  assert.equal(
    elements.filter((e) => e.data.source).length,
    1,
    "cycle reason must not invent a cycle",
  );
});
test("API helper handles successful, HTTP failure, invalid JSON and timeout responses", async () => {
  assert.deepEqual(
    await core(async () => ({
      ok: true,
      json: async () => ({ ok: 1 }),
    })).request("/x"),
    { ok: 1 },
  );
  await assert.rejects(
    core(async () => ({ ok: false, status: 503 })).request("/x"),
    /503/,
  );
  await assert.rejects(
    core(async () => ({
      ok: true,
      json: async () => {
        throw Error("bad JSON");
      },
    })).request("/x"),
    /bad JSON/,
  );
  const slow = core(
    (url, { signal }) =>
      new Promise((resolve, reject) =>
        signal.addEventListener("abort", () =>
          reject(new DOMException("Aborted", "AbortError")),
        ),
      ),
  );
  await assert.rejects(slow.request("/slow", 5), /timed out/);
});
test("research snapshot source hashes and populations match the original retained evidence", async (t) => {
  const d = JSON.parse(
    fs.readFileSync(new URL("internal/api/static/research.json", root)),
  );
  assert.equal(d.kind, "offline_research_snapshot");
  assert.equal(d.dataset.rows, 5078345);
  const privateEvidence = "reports/final_completion/phase1/run1/currency_metrics.json";
  for (const source of d.sources) {
    await t.test(source.path, (sourceTest) => {
      let bytes;
      try {
        bytes = fs.readFileSync(new URL(source.path, root));
      } catch (error) {
        if (source.path !== privateEvidence || error.code !== "ENOENT") throw error;
        sourceTest.skip("Private experiment evidence is absent from this checkout");
        return;
      }
      assert.equal(
        crypto.createHash("sha256").update(bytes).digest("hex"),
        source.sha256,
        source.path,
      );
    });
  }
  const baseline = d.ml.models.find((m) => m.name === "frozen_Phase4");
  assert.equal(baseline.historical.tp, 907);
  assert.equal(baseline.nonACH.fn, 144);
  assert.equal(d.nonACH.decision, "REJECT");
  assert.equal(d.ml.decision.development_gain_gate, false);
  assert.equal(d.benchmarks.natural_24h_expiry_tested, false);
  assert.equal(d.benchmarks.docker_compose_tested, false);
});
test("all reusable view renderers consume real snapshot data without exceptions or fake controls", () => {
  const ctx = { UPIShieldCore: C, window: {} };
  vm.runInNewContext(
    fs.readFileSync(new URL("internal/api/static/components.js", root), "utf8"),
    ctx,
  );
  vm.runInNewContext(
    fs.readFileSync(new URL("internal/api/static/views.js", root), "utf8"),
    ctx,
  );
  const V = ctx.window.UPIShieldViews,
    research = JSON.parse(
      fs.readFileSync(new URL("internal/api/static/research.json", root)),
    );
  const S = {
    rows: [row(1)],
    filters: { explorer: {}, alerts: {} },
    pages: {},
    research,
    health: { store: "memory", recent_flags: 1 },
    connection: "Live",
    reconnects: 0,
  };
  for (const name of [
    "overview",
    "explorer",
    "research",
    "analytics",
    "health",
    "methodology",
  ]) {
    const html = V[name](S);
    assert.ok(html.length > 100, name);
    assert.doesNotMatch(html, /\bNaN\b|\bundefined\b/, name);
    assert.doesNotMatch(
      html,
      />Block account<|>Approve payment<|>Freeze account</,
    );
  }
});

test("unknown currency units preserve small monetary amounts instead of rounding to zero", () => {
  assert.equal(C.amount(0.00000001), "0.00000001");
  assert.match(C.money(1e-12), /1\.0000e-12 units/);
  assert.equal(C.amount(0), "0.00");
});
