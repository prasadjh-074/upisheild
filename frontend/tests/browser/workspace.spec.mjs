import { test, expect } from "@playwright/test";
import fs from "node:fs/promises";
const screenshotDir = "reports/frontend_redesign_20261117/screenshots";
const payload = (account, extra = {}) => ({
  account_id: String(account),
  from_id: String(account),
  to_id: "4200",
  amount: 1250.5,
  event_timestamp: 1700000000,
  detection_timestamp: 1700000000,
  reason_codes: ["FANIN_3", "PASSTHRU_96"],
  ...extra,
});
let fixtureIDs = [];
async function post(request, account, extra = {}) {
  const r = await request.post("/api/flags", { data: payload(account, extra) });
  expect(r.status()).toBe(202);
  return (await r.json()).flag;
}
async function capture(page, name) {
  await page.evaluate(() => {
    document.activeElement?.blur();
    window.scrollTo({ top: 0, behavior: "instant" });
  });
  await page.screenshot({ path: screenshotDir + "/" + name, fullPage: true });
}
async function ready(page, route = "overview") {
  await page.goto("/?demo=1#" + route);
  await expect(page.locator("#connection-status")).toHaveText("Live");
  await expect(page.locator("#page-error")).toBeHidden();
}
test.beforeAll(async ({ request }) => {
  await fs.mkdir(screenshotDir, { recursive: true });
  const existing = await (await request.get("/api/flags?limit=1000")).json();
  if (existing.flags.some((r) => r.account_id === "4999")) return;
  for (let i = 0; i < 12; i++) {
    const flag = await post(request, 4100 + i, {
      source_row_position: i,
      model_score: i % 3 === 0 ? 0.82 : undefined,
      reason_codes:
        i % 3 === 0
          ? ["FANIN_3", "HOLD_45M"]
          : i % 3 === 1
            ? ["CHAIN_4"]
            : ["FANOUT_3", "PASSTHRU_96"],
    });
    fixtureIDs.push(flag.id);
  }
  await post(request, 4200, {
    to_id: "4300",
    amount: 1200,
    reason_codes: ["CYCLE_3"],
  });
  await post(request, 4300, {
    to_id: "4100",
    amount: 1190,
    reason_codes: ["CYCLE_3"],
  });
  await post(request, 4999, {
    from_id: undefined,
    to_id: undefined,
    amount: 0,
    model_score: 0,
    reason_codes: ["ML_RULE_HIT"],
  });
});
test("ten routes render without console errors; research is distinct from live data", async ({
  page,
}) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  await ready(page);
  await expect(page.locator("#demo-banner")).toBeVisible();
  await expect(page.locator(".kpi").first()).toContainText("15");
  await capture(page, "01-overview-desktop.png");
  for (const route of [
    "live",
    "explorer",
    "network",
    "alerts",
    "account",
    "analytics",
    "research",
    "health",
    "methodology",
  ]) {
    await page.locator('.nav-link[data-route="' + route + '"]').click();
    await expect(page.locator("#page-error")).toBeHidden();
    await expect(page.locator("h1")).not.toHaveText("");
    if (route === "network")
      await expect(page.locator("#graph-status")).not.toContainText("Loading");
    if (["analytics", "research", "health"].includes(route))
      await expect(
        page.locator('[aria-label="Loading research snapshot"]'),
      ).toHaveCount(0);
  }
  await expect(page.locator(".method-flow")).toBeVisible();
  expect(errors).toEqual([]);
});
test("live SSE delivery is deduplicated, pause freezes rows and resume exposes new arrival", async ({
  page,
  request,
}) => {
  await ready(page, "live");
  await expect(page.locator("#candidate-list tbody tr").first()).toBeVisible();
  const count = await page.locator("#candidate-list tbody tr").count();
  await page.locator("#pause-feed").click();
  const flag = await post(request, 88881, {
    to_id: "88882",
    reason_codes: ["CHAIN_3"],
    model_score: 0.71,
  });
  await expect(page.locator("#session-count")).toHaveText("1");
  await expect(page.locator("#pause-note")).toContainText("1 new arrivals");
  await expect(page.locator("#candidate-list tbody tr")).toHaveCount(count);
  await page.locator("#pause-feed").click();
  await expect(
    page.locator('#candidate-list [data-candidate-row="' + flag.id + '"]'),
  ).toHaveCount(1);
  await expect(page.locator("#candidate-list")).toContainText("0.7100");
  await page
    .locator('#candidate-list [data-detail="' + flag.id + '"]')
    .first()
    .click();
  await expect(page.locator("#detail-dialog")).toBeVisible();
  await expect(page.locator("#detail-content")).toContainText(
    "Manual review only",
  );
  await expect(page.locator("#detail-content")).toContainText("Model identity");
  await page.locator("#detail-content [data-close-dialog]").click();
  await capture(page, "02-live-candidate-feed.png");
});
test("explorer filters, zero score availability, details, CSV and account navigation work", async ({
  page,
}) => {
  await ready(page, "explorer");
  await page.locator("#explorer-query").fill("4999");
  await expect(page.locator("#view tbody tr")).toHaveCount(1);
  await expect(page.locator("#view tbody")).toContainText("0.0000");
  await expect(page.locator("#view tbody")).toContainText(
    "Currency not supplied",
  );
  const downloaded = page.waitForEvent("download");
  await page.locator('[data-export="explorer"]').click();
  const file = await downloaded;
  const bytes = await fs.readFile(await file.path(), "utf8");
  expect(bytes).toContain("4999");
  expect(bytes).toContain("manual_review_only");
  await page.locator('#view [data-account="4999"]').click();
  await expect(page.locator("h1")).toHaveText("Account investigation");
  await expect(page.locator("#view")).toContainText("Active candidate");
  await expect(page.locator("#view")).toContainText("zero placeholder");
});
test("real bounded graph renders, node controls and motif filtering preserve evidence", async ({
  page,
  request,
}) => {
  await ready(page, "network");
  const original = await (await request.get("/api/network")).json();
  await expect(page.locator("#graph-status")).toContainText(
    original.edges.length + " explicit edges",
  );
  await expect(page.locator("#graph-canvas canvas").first()).toBeVisible();
  await page.locator("#graph-node").selectOption("4200");
  await expect(page.locator("#node-detail")).toContainText("4200");
  await page.locator("#graph-family").selectOption("CYCLE");
  await expect(page.locator("#graph-edges tbody tr")).toHaveCount(2);
  await page.locator('[data-graph="in"]').click();
  await page.locator('[data-graph="fit"]').click();
  await capture(page, "03-network-intelligence.png");
  await page.locator("#graph-account").fill("999999999");
  await page.locator("#network-form button[type=submit]").click();
  await expect(page.locator("#graph-empty")).toContainText(
    "No explicit candidate links",
  );
  // Deliberately dense fixtures are posted only into this isolated in-memory server.
  for (let i = 0; i < 100; i++)
    await post(request, 60000 + i, {
      to_id: String(70000 + i),
      reason_codes: ["FANOUT_3"],
    });
  await page.locator("#graph-account").fill("");
  await page.locator("#graph-limit").selectOption("200");
  await page.locator("#network-form button[type=submit]").click();
  await expect(page.locator("#graph-status")).toContainText("80 accounts");
  await page.locator("#graph-family").selectOption("all");
  const g = await (await request.get("/api/network?limit=200")).json();
  expect(g.nodes.length).toBe(80);
  expect(g.truncated).toBe(true);
  expect(g.omitted_edges).toBeGreaterThan(0);
  await expect(page.locator("#graph-edges tbody tr")).toHaveCount(
    g.edges.length,
  );
  for (let i = 0; i < 210; i++)
    await post(request, 60000 + (i % 20), {
      to_id: String(70000 + ((i + 1) % 20)),
      reason_codes: ["FANOUT_3"],
    });
  await page.locator("#network-form button[type=submit]").click();
  await expect(page.locator("#graph-status")).toContainText(
    "200 explicit edges",
  );
  await expect(page.locator("#graph-edges tbody tr")).toHaveCount(200);
});
test("research provenance and known non-ACH failure remain explicit", async ({
  page,
}) => {
  await ready(page, "research");
  await expect(page.locator("#view")).toContainText("66.89%");
  await expect(page.locator("#view")).toContainText(
    "missed all 144 non-ACH positives",
  );
  await expect(page.locator("#view")).toContainText("REJECT");
  await page.locator("#research-period").selectOption("validation");
  await expect(page.locator("#view")).toContainText("64.54%");
  await page.locator("#research-period").selectOption("historical");
  await capture(page, "04-ml-research.png");
  await page.locator("[data-source]").first().click();
  await expect(page.locator("#detail-dialog")).toContainText("SHA-256");
  await expect(page.locator("#detail-dialog")).toContainText("repository");
});
test("mobile navigation, light theme, keyboard access and page overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await ready(page);
  await page.locator("#menu-toggle").click();
  await expect(page.locator("#sidebar")).toBeInViewport();
  await expect(page.locator(".app-shell")).toHaveJSProperty("inert", true);
  await page.keyboard.press("Escape");
  await expect(page.locator("#menu-toggle")).toBeFocused();
  await page.locator("#menu-toggle").click();
  await page.locator('.nav-link[data-route="network"]').click();
  await expect(page.locator("#menu-toggle")).toHaveAttribute(
    "aria-expanded",
    "false",
  );
  await expect(page.locator("#graph-status")).not.toContainText("Loading");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await capture(page, "05-network-mobile.png");
  await page.locator("#theme-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.locator("#menu-toggle").click();
  await page.locator('.nav-link[data-route="overview"]').click();
  await capture(page, "06-overview-mobile-light.png");
  await page.keyboard.press("/");
  await expect(page.locator("#global-query")).toBeFocused();
  await page.locator("#global-query").fill("FANIN");
  await page.keyboard.press("Enter");
  await expect(page.locator("#explorer-query")).toHaveValue("FANIN");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});
test("empty and failed API states are explicit and recoverable", async ({
  page,
}) => {
  await page.route("**/api/flags?limit=1000", (route) =>
    route.fulfill({ json: { flags: [], cursor: "", dropped_events: 0 } }),
  );
  await page.route("**/health", (route) =>
    route.fulfill({ status: 503, body: "unavailable" }),
  );
  await page.route("**/static/research.json", (route) =>
    route.fulfill({ status: 503, body: "unavailable" }),
  );
  await ready(page, "live");
  await expect(page.locator("#empty-state")).toBeVisible();
  await page.locator('.nav-link[data-route="health"]').click();
  await page.locator("#refresh-workspace").click();
  await expect(page.locator("#view")).toContainText("Request failed (503)");
  await page.locator('.nav-link[data-route="research"]').click();
  await expect(page.locator("#view")).toContainText(
    "Research snapshot unavailable",
  );
  await page.unroute("**/static/research.json");
  await page.locator('[data-action="retry-research"]').click();
  await expect(page.locator("#view")).toContainText("Frozen baseline");
});

test("loading, explicit replay-gap notice and desktop collapse remain accessible", async ({
  page,
}) => {
  await page.route("**/static/research.json", async (route) => {
    await new Promise((r) => setTimeout(r, 400));
    await route.continue();
  });
  await page.goto("/?demo=1#research");
  await expect(
    page.locator('[aria-label="Loading research snapshot"]'),
  ).toBeVisible();
  await expect(page.locator("#view")).toContainText("Frozen baseline");
  await page.locator("#collapse-nav").click();
  await expect(page.locator("body")).toHaveClass(/compact/);
  await page.getByRole("button", { name: "Expand sidebar" }).click();
  await expect(page.locator("body")).not.toHaveClass(/compact/);
  await page.evaluate(() =>
    window.UPIShield.onGap('{"reason":"cursor_expired"}'),
  );
  await expect(page.locator("#gap-banner")).toContainText("cursor_expired");
  await expect(page.locator("#gap-banner")).toContainText(
    "outside the supported replay window",
  );
  // Actual cursor replay/reset behavior is separately exercised over HTTP by Go tests and by both JS transport harnesses.
});

test("keyboard focus survives new arrivals and skip navigation preserves the current route", async ({
  page,
  request,
}) => {
  await ready(page, "alerts");
  await expect(page.locator("#view tbody tr").first()).toBeVisible();
  const first = page.locator("#view .row-action").first();
  const id = await first.getAttribute("data-detail");
  await first.focus();
  const initial = await page.locator("#queue-count").textContent();
  await post(request, 991001, { to_id: "991002" });
  await expect(page.locator("#queue-count")).not.toHaveText(initial);
  await expect(
    page.locator('#view .row-action[data-detail="' + id + '"]').first(),
  ).toBeFocused();
  await page.locator('#view .row-action[data-detail="' + id + '"]').click();
  await expect(page.locator("#detail-dialog")).toBeVisible();
  await post(request, 991003, { to_id: "991004" });
  await expect(page.locator("#session-count")).toHaveText("2");
  await page.keyboard.press("Escape");
  await expect(page.locator("#detail-dialog")).not.toBeVisible();
  await expect(
    page.locator('#view .row-action[data-detail="' + id + '"]').first(),
  ).toBeFocused();
  await page.locator(".skip-link").focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#alerts$/);
  await expect(page.locator("#main")).toBeFocused();
});
