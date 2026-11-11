import fs from "node:fs/promises";
import path from "node:path";
import { Presentation, PresentationFile } from "@oai/artifact-tool";
import { pathToFileURL } from "node:url";

const root = "/Users/prasadhemadri99/Desktop/upisheild";
const outputName = process.env.UPISHIELD_DECK_OUTPUT || "UPIShield_VTU_Presentation_live_demo_20261111.pptx";
const finalPath = path.join(root, "reports/final", outputName);
const staging = path.join(root, ".pptx-build");
const skillDir = "/Users/prasadhemadri99/.codex/plugins/cache/openai-primary-runtime/presentations/26.1105.12137/skills/presentations";
const python = "/Users/prasadhemadri99/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3";

function text(slide, value, left, top, width, height, size=24, color="slate-900", bold=false) {
  const shape = slide.shapes.add({
    geometry: "textbox",
    position: { left, top, width, height },
    fill: "none",
    line: { style: "solid", fill: "none", width: 0 },
  });
  shape.text = value;
  shape.text.style = { fontSize: size, color, bold, wrap: "square" };
  return shape;
}
function rect(slide, left, top, width, height, fill="white", line="slate-200") {
  return slide.shapes.add({
    geometry: "roundRect",
    position: { left, top, width, height },
    fill,
    line: { style: "solid", fill: line, width: 1 },
    borderRadius: "rounded-xl",
  });
}
function base(slide, title, kicker) {
  slide.background.fill = "slate-50";
  text(slide, kicker.toUpperCase(), 64, 34, 400, 24, 12, "slate-500", true);
  text(slide, title, 64, 68, 1120, 60, 34, "slate-950", true);
}
function footer(slide, n) {
  text(slide, "UPIShield · manual_review_only", 64, 682, 500, 18, 11, "slate-500");
  text(slide, String(n).padStart(2, "0"), 1170, 682, 50, 18, 11, "slate-500", true);
}
function card(slide, title, body, x, y, w, h, fill="white") {
  rect(slide, x, y, w, h, fill);
  text(slide, title, x+20, y+18, w-40, 30, 18, "blue-900", true);
  text(slide, body, x+20, y+56, w-40, h-70, 16, "slate-700");
}
async function image(slide, file, alt, position) {
  const bytes = await fs.readFile(file);
  slide.images.add({ blob: bytes, contentType: "image/png", alt, fit: "contain", position });
}

async function main() {
  await fs.mkdir(staging, { recursive: true });
  await fs.mkdir(path.dirname(finalPath), { recursive: true });
  const finalM6 = JSON.parse(await fs.readFile(path.join(root, "event_time/m6_final_20261103/weekly_batch_metrics.json"), "utf8"));
  const mode = name => finalM6[name];
  const seconds = value => `${Math.round(value).toLocaleString("en-US")} s`;
  const billions = value => `${(value / 1e9).toFixed(1)}B`;
  const presentation = Presentation.create({ slideSize: { width: 1280, height: 720 } });

  {
    const s = presentation.slides.add();
    s.background.fill = "blue-950";
    text(s, "UPIShield", 72, 150, 900, 80, 54, "white", true);
    text(s, "Event-time manual review system", 76, 245, 800, 48, 30, "blue-100");
    text(s, "Verified synopsis evidence · 11 Nov 2026", 76, 330, 900, 36, 18, "blue-200");
    rect(s, 76, 460, 430, 86, "blue-900", "blue-700");
    text(s, "No automated blocking\nRelease status: manual_review_only", 100, 480, 380, 54, 18, "white", true);
    footer(s, 1);
  }
  {
    const s = presentation.slides.add(); base(s, "What is demonstrated", "01 · scope");
    card(s, "Causal replay", "Equal-timestamp rows derive from pre-group state, then the full group is applied.", 64, 170, 350, 150, "white");
    card(s, "Continuous graph", "The 24-hour rolling graph continues across daily and weekly boundaries.", 465, 170, 350, 150, "white");
    card(s, "Human review", "Rule candidates carry reason codes and remain manual_review_only.", 866, 170, 350, 150, "white");
    text(s, "5,078,345 ordered rows · 15,018 groups · 591,590 final-detector M6 candidates per mode", 92, 420, 1100, 40, 22, "blue-900", true);
    text(s, "The prior-detector 513,267-candidate M6 outputs remain preserved as historical baseline evidence.", 92, 480, 1030, 70, 20, "slate-700");
    footer(s, 2);
  }
  {
    const s = presentation.slides.add(); base(s, "Current architecture", "02 · system");
    const nodes = [
      ["Ordered CSV", 55, 190, 165, 74], ["Replayer", 255, 190, 160, 74],
      ["Detector", 450, 190, 165, 74], ["Candidate API", 650, 190, 180, 74],
      ["Redis / memory", 865, 190, 220, 74], ["SSE /events", 650, 385, 180, 74],
      ["Live dashboard", 865, 385, 220, 74], ["Human review", 865, 510, 220, 64],
    ];
    for (const [label,x,y,w,h] of nodes) {
      const highlight = label === "Redis / memory" || label === "Live dashboard";
      rect(s,x,y,w,h,highlight?"green-50":"white",highlight?"green-600":"blue-300");
      text(s,label,x+15,y+23,w-30,30,18,"blue-900",true);
    }
    text(s, "→", 225, 210, 28, 30, 28, "slate-500", true);
    text(s, "→", 420, 210, 28, 30, 28, "slate-500", true);
    text(s, "→", 625, 210, 28, 30, 28, "slate-500", true);
    text(s, "→", 840, 210, 28, 30, 28, "slate-500", true);
    text(s, "↓", 725, 290, 28, 42, 28, "slate-500", true);
    text(s, "→", 840, 405, 28, 30, 28, "slate-500", true);
    text(s, "↓", 960, 465, 28, 36, 26, "slate-500", true);
    text(s, "The server sets every decision to manual_review_candidate; no automated approval or rejection path exists.", 75, 610, 1120, 30, 16, "blue-900", true);
    footer(s, 3);
  }
  {
    const s = presentation.slides.add(); base(s, "M6: availability changes, detection stays causal", "03 · event-time");
    text(s, "Official final-detector M6 results; the prior-detector run remains a separate historical baseline.", 72, 145, 1100, 30, 20, "slate-700");
    card(s, "Streaming", `Available at detection\nTTF median ${seconds(mode("streaming").time_to_flag_median_seconds)}\nEscaped amount ${billions(mode("streaming").escaped_labeled_amount)}`, 72, 225, 330, 210, "blue-50");
    card(s, "Daily batch", `Next UTC day boundary\nTTF median ${seconds(mode("daily_batch").time_to_flag_median_seconds)}\nEscaped amount ${billions(mode("daily_batch").escaped_labeled_amount)}`, 475, 225, 330, 210, "sky-50");
    card(s, "Weekly batch", `Next Monday 00:00 UTC\nTTF median ${seconds(mode("weekly_batch").time_to_flag_median_seconds)}\nEscaped amount ${billions(mode("weekly_batch").escaped_labeled_amount)}`, 878, 225, 330, 210, "amber-50");
    text(s, "Weekly final partial week closes at the following Monday boundary; graph state is not reset.", 110, 510, 1060, 36, 18, "blue-900", true);
    footer(s, 4);
  }
  {
    const s = presentation.slides.add(); base(s, "M6 comparison", "04 · measured outcomes");
    await image(s, path.join(root, "reports/charts/m6_time_to_flag.png"), "M6 time to flag", { left: 70, top: 145, width: 570, height: 420 });
    await image(s, path.join(root, "reports/charts/m6_escaped_money.png"), "M6 escaped money", { left: 690, top: 145, width: 520, height: 420 });
    footer(s, 5);
  }
  {
    const s = presentation.slides.add(); base(s, "Full replay performance", "05 · core processor");
    const metrics = [
      ["Rows", "5,078,345"], ["Groups", "15,018"], ["Runtime", "78.153 s"], ["Throughput", "64,980/s"],
      ["Latency p50 / p95 / p99 (µs)", "2.3 / 4.8 / 6.4"], ["Peak Go heap", "748,278,848 B"],
      ["Peak Go Sys", "966,610,408 B"], ["Peak OS RSS", "975,699,968 B (<2 GB)"], ["Late / rejected", "0 / 0"],
    ];
    let y = 145;
    for (const [k,v] of metrics) { rect(s, 80, y, 520, 48, "white"); text(s, k, 98, y+13, 250, 24, 16, "slate-600"); text(s, v, 355, y+13, 220, 24, 16, "blue-900", true); y += 58; }
    card(s, "Search limits", "10,156,690 searches\n78,343,918 edges examined\n0 work-budget exhaustions\n2,231,564 branching-cap hits", 700, 180, 440, 240, "amber-50");
    text(s, "Go 1.27.3 · darwin · arm64 · rules policy · API delivery disabled", 700, 470, 450, 50, 16, "slate-700");
    footer(s, 6);
  }
  {
    const s = presentation.slides.add(); base(s, "Live API, SSE and dashboard verification", "06 · operations");
    card(s, "Live dashboard demo · 11 Nov", "Redis health: ok\nSample POST: HTTP 202, candidate id 2\nSSE: matching event: flag frame received once\nDashboard: 981234569002 · 151.25 source units\nReason: LIVE_SSE_VERIFY\nRelease: manual_review_only", 72, 145, 500, 312, "green-50");
    card(s, "Redis and lookup measurements", "Redis TTL refresh integration test (5 s): PASS\nDefault candidate TTL: 24 h; full 24 h wait not observed\nFresh lookup run: 10,000/10,000, 0 errors\np50 / p95 / p99: 0.075 / 0.111 / 0.183 ms\nEarlier user run: p99 0.117 ms (4 Nov)\nBoth runs were below the 10 ms target.", 650, 145, 520, 312, "amber-50");
    text(s, "Browser showed Live, 3 candidates and the Redis-backed store; automated actions were disabled. riskbench added a separate BENCHMARK_RULE event for the same account, with a unique ID.", 90, 500, 1090, 62, 17, "blue-900", true);
    text(s, "Single local darwin/arm64 measurements; lookup p99 varies by run. POST-to-SSE p99 remains the previously measured 0.864 ms and excludes browser rendering.", 90, 582, 1090, 42, 15, "slate-600");
    footer(s, 7);
  }
  {
    const s = presentation.slides.add(); base(s, "Checklist and handoff", "07 · conclusion");
    const rows = [
      ["Achieved", "Causal replay · synopsis worked example · final-detector M6 · live Redis/SSE/dashboard · private GitHub"],
      ["Partial", "Full 24-hour TTL expiry · Docker Compose exercise · cross-machine performance repeatability"],
      ["Measured", "Pattern recall: 454/3,209 listed transactions (14.15%); this is retrospective overlap"],
    ];
    let y = 165;
    for (const [status, body] of rows) { rect(s, 90, y, 180, 58, status==="Achieved"?"green-100":status==="Partial"?"amber-100":"slate-200", "slate-300"); text(s, status, 112, y+17, 140, 24, 18, "blue-900", true); rect(s, 290, y, 880, 58, "white"); text(s, body, 315, y+17, 830, 24, 17, "slate-700"); y += 78; }
    text(s, "Key conclusion: weekly availability lengthens time-to-flag. The measured evidence does not support a “within seconds” claim. ML remains manual-review-only.", 90, 450, 1060, 50, 20, "blue-900", true);
    text(s, "Sources: event_time/m6_final_20261103/weekly_batch_metrics.json · event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json", 90, 555, 1120, 30, 14, "slate-600");
    footer(s, 8);
  }

  for (const [i, slide] of presentation.slides.items.entries()) {
    const png = await presentation.export({ slide, format: "png", scale: 1 });
    await fs.writeFile(path.join(staging, `slide-${String(i+1).padStart(2,"0")}.png`), new Uint8Array(await png.arrayBuffer()));
  }
  const candidate = path.join(staging, "candidate.pptx");
  await (await PresentationFile.exportPptx(presentation)).save(candidate);
  const { finalizePresentation } = await import(pathToFileURL(path.join(skillDir, "container_tools/artifact_tool_utils.mjs")).href);
  await finalizePresentation({
    explicitTotalSlideCount: 8,
    requiredNativeTableOwnerSlides: [],
    requiredNativeChartOwnerSlides: [],
    workspaceDir: root,
    candidatePath: candidate,
    finalPath,
    pythonExecutable: python,
    integrityValidatorPath: path.join(skillDir, "container_tools/inspect_presentation_package_integrity.py"),
    layoutValidatorPath: path.join(skillDir, "container_tools/inspect_presentation_layout_geometry.py"),
    layoutArgs: ["--expected-slide-size-emu", "12192000,6858000", "--validate-bullet-geometry", "--validate-heading-fit"],
    fontPolicy: { basis: "design", families: ["Arial"] },
    verifyArtifactToolImport: true,
    receiptPath: path.join(staging, `${outputName}.validation.json`),
  });
  console.log(finalPath);
}
main().catch((error) => { console.error(error.stack || error); process.exitCode = 1; });
