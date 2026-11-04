"""Build the UPIShield VTU-style report from verified workspace artifacts."""
from pathlib import Path
import json
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).parents[2]
OUT = Path(__file__).parent / "UPIShield_VTU_Final_Report.docx"
CHARTS = ROOT / "reports/charts"
FINAL_M6 = ROOT / "event_time/m6_final_20261103/weekly_batch_metrics.json"
HISTORICAL_M6 = ROOT / "event_time/m6/weekly_batch_metrics.json"

with FINAL_M6.open() as handle:
    final_m6 = json.load(handle)
with HISTORICAL_M6.open() as handle:
    historical_m6 = json.load(handle)

m6_modes = ["streaming", "daily_batch", "weekly_batch"]

def m6_text(mode, key, decimals=0):
    value = final_m6[mode][key]
    if value is None:
        return "N/A"
    if decimals == 0:
        return f"{int(value):,}"
    return f"{value:,.{decimals}f}"

def shade(cell, fill):
    props = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    props.append(shd)

def cell_text(cell, text, bold=False, color=None):
    cell.text = ""
    run = cell.paragraphs[0].add_run(str(text))
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

def table(doc, headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = "Table Grid"
    for i, h in enumerate(headers):
        cell_text(t.rows[0].cells[i], h, True, (255, 255, 255))
        shade(t.rows[0].cells[i], "1F4E79")
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            cell_text(cells[i], value)
            if len(t.rows) % 2 == 0:
                shade(cells[i], "F3F6FA")
    for row in t.rows:
        tr_pr = row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
    doc.add_paragraph()

def heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.space_before = Pt(8)

def bullet(doc, text):
    doc.add_paragraph(text, style="List Bullet")

def figure(doc, path, caption, width=6.2):
    if path.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(path), width=Inches(width))
        c = doc.add_paragraph(caption)
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.runs[0].italic = True

doc = Document()
sec = doc.sections[0]
sec.top_margin = Inches(0.7)
sec.bottom_margin = Inches(0.7)
sec.left_margin = Inches(0.8)
sec.right_margin = Inches(0.8)
doc.styles["Normal"].font.name = "Arial"
doc.styles["Normal"].font.size = Pt(10)
doc.styles["Heading 1"].font.color.rgb = RGBColor(31, 78, 121)
doc.styles["Heading 2"].font.color.rgb = RGBColor(54, 104, 168)

footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
footer.add_run("UPIShield | Page ")
field = OxmlElement("w:fldSimple")
field.set(qn("w:instr"), "PAGE")
footer.runs[0]._r.addnext(field)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("UPIShield\n")
r.bold = True
r.font.size = Pt(30)
r.font.color.rgb = RGBColor(31, 78, 121)
r = p.add_run("Event-Time Manual Review System")
r.font.size = Pt(18)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.add_run("VTU-format engineering project report\n").bold = True
p.add_run("Verified implementation and performance evidence\n\n")
p.add_run("Institute: Dr. Ambedkar Institute of Technology\n")
p.add_run("School / programme: School of Computer Science and Engineering, Information Science & Engineering Programme\n")
p.add_run("Course: ISM606\n")
p.add_run("Team: Prasad Jagadish Hemadri (1DA24IS074), Rida Fatima (1DA24IS083), Shibi Skandhan (1DA24IS089)\n")
p.add_run("Guide: Dr. Girija S, Assistant Professor, ISE Programme, Dr.AIT, Bengaluru - 56\n")
p.add_run("Academic year: 2025-26\n")
p.add_run("Report date: 04 November 2026")
doc.add_page_break()

heading(doc, "Abstract")
doc.add_paragraph("UPIShield is a deterministic event-time graph-risk pipeline for manual review of suspicious payment activity. This report documents the verified current project state: causal timestamp-group processing, a continuous rolling graph, streaming/daily/weekly M6 availability policies, a Redis-backed review API with an in-memory fallback, and full-dataset processing evidence. No model was retrained and no threshold or feature was tuned. The implementation does not authorize automated blocking.")
doc.add_paragraph("The full ordered dataset contains 5,078,345 rows and 15,018 timestamp groups. The final no-pacing core replay processed the dataset in 78.152845541 seconds at 64,979.66 rows/s, with processing-latency p50 0.002292 ms, p95 0.004542 ms, and p99 0.006250 ms. A separate 10,000-request Redis-backed lookup run from regular macOS Terminal completed with 0 errors and p50/p95/p99 of 0.078/0.093/0.117 ms. This local result meets the 10 ms lookup target for that run; it is not an end-to-end replay latency measurement. A later 10,000-request lookup run measured p50/p95/p99 0.136/0.170/0.275 ms. The live candidate POST-to-SSE path measured 1,000 deliveries at p50/p95/p99 0.356/0.530/0.864 ms with zero errors. It excludes detector processing and browser rendering. A user-run regular macOS Terminal replay measured maximum RSS 975,699,968 bytes (about 930 MiB) and peak memory footprint 947,422,504 bytes with `/usr/bin/time -l`; this was below 2 GB for that run. The managed-shell sampling attempt had been blocked, and the result is a single-machine measurement.")

heading(doc, "Project information and scope")
doc.add_paragraph("The UPIShield synopsis supplied for this project was used as the source of truth for this report's scope, worked example, and targets. The report uses the institute, course, team, and guide details exactly as printed in that synopsis and uses a standard engineering-project structure because no department report template was supplied.")
table(doc, ["Scope item", "Verified status"], [
    ("Models / thresholds / features", "Preserved; no retraining or tuning performed"),
    ("Release status", "manual_review_only"),
    ("M6 outputs", "Final-detector official run in event_time/m6_final_20261103; prior baseline preserved"),
    ("Pattern-level transaction recall", "Measured for the 3,209 transactions listed in HI-Small_Patterns.txt"),
    ("GitHub delivery", "Private repository published at prasadjh-074/upisheild; verified project history on main"),
])

heading(doc, "1. Introduction")
doc.add_paragraph("Digital payment laundering can appear as connected fan-in, fan-out, pass-through, chain, or cyclic activity. UPIShield represents transfers as a time-bounded graph and emits explainable rule candidates for human review. The design goal is causal, reproducible detection: an event can use only graph state available before its timestamp group, while the graph remains continuous across calendar batch boundaries.")

heading(doc, "2. System design")
doc.add_paragraph("The controlled replayer validates timestamp and source-row ordering, derives all decisions for an equal-timestamp group from pre-group state, then applies the whole group. The detector engine uses bounded graph search and existing rule definitions. Candidates carry reason codes and remain manual-review-only. The review API publishes accepted candidates through JSON endpoints and SSE.")
doc.add_paragraph("Figure 1 is provided as editable SVG/Mermaid/DOT sources in reports/diagrams/system_architecture.svg, system_architecture.mmd, and system_architecture.dot.")
doc.add_paragraph("The candidate store uses Redis when configured and reachable. Each account's latest candidate is persisted with a configurable TTL (default 24 hours); a new candidate refreshes the TTL. If Redis is unavailable at startup or operation time, the resilient store continues with bounded memory and preserves SSE publication. The API does not expose an automated-action route or accept a request field that can enable blocking.")

heading(doc, "3. Event-time and detector verification")
for text in [
    "The ordered source hash is 4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606 before and after replay.",
    "The exact six-transfer synopsis pass-through test verifies the 57,500/60,000 amount ratio, nearest-integer PASSTHRU_96 rounding, FANIN_3, FANOUT_3, HOLD_45M, 11:30 detection, and 90-minute streaming time-to-flag. The current-edge projection does not mutate graph state, so same-timestamp isolation remains causal.",
    "The replayer reports zero late/rejected events and zero temporal-search work-budget exhaustions on the full run; the configured branching cap was reached for some searches.",
    "The official final-detector M6 run is in event_time/m6_final_20261103. A second run produced byte-identical streaming, daily, and weekly flags and identical semantic metrics after excluding generated timestamps, output paths, runtime, and throughput. The prior-detector 513,267-candidate outputs remain preserved under event_time/m6 as historical baseline evidence.",
]:
    bullet(doc, text)
figure(doc, CHARTS / "model_v1_precision_recall.png", "Figure 2. Existing locked event-time v1 model performance; model artifacts were not changed.")

heading(doc, "4. M6 three-mode comparison")
doc.add_paragraph("The table and charts below are the official final-detector M6 results from event_time/m6_final_20261103/weekly_batch_metrics.json. All three modes use the same detector engine and continuous 86,400-second graph replay and differ only in candidate availability. Streaming makes a candidate available at detection; daily batch closes at the next fixed UTC day boundary; weekly batch closes at the next Monday 00:00 UTC boundary. The rolling graph is never reset at a week boundary. If the dataset ends during a week, the final partial week is closed at the following Monday 00:00 UTC boundary rather than at the dataset end. AUPRC is inapplicable because M6 candidates are deterministic binary rules without calibrated scores.")
table(doc, ["Metric", "Streaming", "Daily batch", "Weekly batch"], [
    ("Candidates", *(m6_text(mode, "candidate_count") for mode in m6_modes)),
    ("Transaction precision", *(m6_text(mode, "transaction_precision", 8) for mode in m6_modes)),
    ("Transaction recall", *(m6_text(mode, "transaction_recall", 6) for mode in m6_modes)),
    ("AUPRC", *("N/A" for _ in m6_modes)),
    ("Escaped labelled transactions", *(m6_text(mode, "escaped_labeled_transaction_count") for mode in m6_modes)),
    ("Escaped labelled amount", *(m6_text(mode, "escaped_labeled_amount", 4) for mode in m6_modes)),
    ("Accounts with labelled activity", *(m6_text(mode, "accounts_with_labeled_transactions") for mode in m6_modes)),
    ("Accounts flagged", *(m6_text(mode, "accounts_flagged") for mode in m6_modes)),
    ("Time-to-flag count", *(m6_text(mode, "time_to_flag_count") for mode in m6_modes)),
    ("Time-to-flag median", *(m6_text(mode, "time_to_flag_median_seconds") + " s" for mode in m6_modes)),
    ("Time-to-flag p90", *(m6_text(mode, "time_to_flag_p90_seconds") + " s" for mode in m6_modes)),
    ("Availability-delay median", *(m6_text(mode, "availability_delay_median_seconds") + " s" for mode in m6_modes)),
    ("Availability-delay p90", *(m6_text(mode, "availability_delay_p90_seconds") + " s" for mode in m6_modes)),
])
figure(doc, CHARTS / "m6_time_to_flag.png", "Figure 3. M6 time-to-flag comparison.")
figure(doc, CHARTS / "m6_escaped_money.png", "Figure 4. M6 escaped labelled money comparison.")
doc.add_paragraph("The prior-detector M6 files in event_time/m6 remain unchanged as historical baseline figures: 513,267 candidates, with time-to-flag medians of 31,980 s, 79,380 s, and 319,380 s for streaming, daily, and weekly. They are not mixed into the final-detector table or charts. For the final run, time-to-flag credit is given only when detection time is at or after the account's first labelled laundering timestamp. Escaped money counts each labelled laundering transaction once and only when neither endpoint had an available candidate strictly before that transaction.")

heading(doc, "5. Full-run performance")
table(doc, ["Measure", "Verified result"], [
    ("Exact command", "go run ./cmd/replayer -input event_time/ordered_transactions.csv -speed 0 -policy rules -api-url '' -metrics-out event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json"),
    ("Input rows / timestamp groups", "5,078,345 / 15,018"),
    ("Wall-clock runtime", "78.152845541 s"),
    ("Throughput", "64,979.6558 rows/s"),
    ("Processing latency", "p50 0.002292 ms; p95 0.004542 ms; p99 0.006250 ms"),
    ("Peak Go heap", "748,278,848 bytes; runtime MemStats HeapAlloc peak"),
    ("Peak Go runtime Sys", "974,687,720 bytes on the benchmark replay; runtime MemStats Sys peak; not OS RSS"),
    ("Native-terminal OS memory follow-up", "Max RSS 975,699,968 bytes; peak memory footprint 947,422,504 bytes; 2 GB target met in one darwin/arm64 run"),
    ("Candidates / errors / late events", "3,012,071 / 0 API errors / 0 late or rejected"),
    ("Search budget", "10,156,690 searches; 78,343,918 edges; 0 work-budget exhaustions; 2,231,564 branching-cap hits"),
    ("Machine", "Go 1.27.3; darwin; arm64"),
])
doc.add_paragraph("The native-terminal follow-up measured macOS maximum RSS of 975,699,968 bytes and peak memory footprint of 947,422,504 bytes for a full replay, below 2 GB in that run. The replayer JSON records Go heap 735,166,648 bytes and Go runtime Sys 966,610,408 bytes; these are distinct memory measures. The earlier managed-shell attempt was blocked. Full evidence is in event_time/benchmarks/replay_full_no_pacing_rules_osrss_20261104.md and event_time/benchmarks/replay_full_no_pacing_rules_osrss_native_20261104.json.")
figure(doc, CHARTS / "replay_latency.png", "Figure 5. Core processing latency percentiles.")
figure(doc, CHARTS / "replay_throughput.png", "Figure 6. Full replay throughput.")
doc.add_paragraph("The core measurement disabled API delivery and used no intentional pacing. A separate local benchmark measured candidate POST through Redis persistence to delivery at an active SSE subscriber; it excludes detector/feature processing and browser rendering. The full-replayer HTTP delivery sample and complete transaction-to-browser p99 were not measured. No complete end-to-end target claim is inferred from the API-only path.")

heading(doc, "5.1 Synopsis performance targets")
table(doc, ["Target", "Status", "Evidence"], [
    ("Throughput at least 5,000 events/s", "Achieved", "Final core replay: 64,979.6558 rows/s; API delivery disabled"),
    ("End-to-end p99 at most 1 second", "Partial", "POST-to-SSE p99 0.864 ms in one local run; excludes detection and browser rendering"),
    ("Redis lookup p99 at most 10 ms", "Achieved in one local run", "10,000 lookups; p99 0.117 ms on darwin/arm64 with Redis 8.10.2"),
    ("Peak memory at most 2 GB", "Achieved in one local run", "macOS /usr/bin/time -l max RSS 975,699,968 B; full replay on darwin/arm64"),
    ("Flags within seconds", "Not achieved", "The exact worked example reaches availability after 90 minutes from the first labelled event; final-detector M6 medians are 22,260/64,140/312,660 s"),
])

heading(doc, "6. API, Redis, and dashboard")
doc.add_paragraph("The API compatibility surface is GET /health, GET /risk/{account}, GET /api/flags, GET /events, POST /api/flags, and the embedded dashboard at /. In a user-run local session, /health reported Redis, POST returned HTTP 202, and /risk/{account} retrieved a manual-review-only candidate. The account TTL refreshed toward the configured 24 hours; the corrected Redis TTL-refresh integration test and both Redis-aware Go packages passed against Redis 8.10.2.")
doc.add_paragraph("The latest 10,000-request riskbench run completed with 10,000 successes, zero errors, and p50/p95/p99 of 0.136/0.170/0.275 ms on darwin/arm64 with 8 CPUs. The live POST-to-SSE benchmark completed 1,000 deliveries with zero errors and p50/p95/p99 of 0.356/0.530/0.864 ms. A real `event: flag` frame was captured; a 5-second Redis account key expired and `/risk/{account}` then returned `flagged:false`. The full 24-hour expiration interval was not waited out, and browser rendering was not included in the latency measurement. Docker Compose was not exercised because Docker is not installed.")

heading(doc, "7. Pattern-level evaluation")
doc.add_paragraph("Every transaction listed in HI-Small_Patterns.txt was matched exactly and uniquely to HI-Small_Trans.csv using all 11 original columns, then linked by its zero-based source-row position to the event-time mapping and detector outputs. The final detector flagged 454/3,209 listed pattern transactions (14.15%); 159/370 rings had at least one candidate, while 21/370 had every listed transaction flagged. This is retrospective overlap conditional on the transactions enumerated in the pattern file; it does not measure recall across all 5,177 labelled transactions or establish prospective performance. The rule-candidate result is distinct from LightGBM model performance. Full counts and hashes are in event_time/pattern_evaluation/pattern_recall.md and pattern_recall.json.")

doc.add_page_break()
heading(doc, "8. Verification checklist and limitations")
table(doc, ["Requirement", "Status", "Evidence"], [
    ("Exact synopsis pass-through dry run", "Achieved", "internal/batchsim/simulator_test.go and internal/detectors/rules_test.go; exact six transfers, amounts, FANIN_3, FANOUT_3, PASSTHRU_96, HOLD_45M, and timing"),
    ("Full ordered replayer without source mutation", "Achieved", "event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json; source hash"),
    ("Three-mode final-detector M6 reproducibility", "Achieved", "event_time/m6_final_20261103; second run has byte-identical flags and identical semantic metrics"),
    ("Full core performance report", "Achieved", "event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json; native-terminal RSS follow-up also recorded"),
    ("API delivery sample", "Achieved for the measured API/SSE path", "1,000 POST-to-SSE deliveries; p99 0.864 ms; detector and browser rendering excluded"),
    ("Real Redis integration / lookup benchmark", "Achieved in local runs", "latest 10,000/10,000 lookups succeeded; p99 0.275 ms; refresh and short-TTL expiration verified"),
    ("Pattern-level transaction recall", "Measured on listed patterns", "454/3,209 (14.15%); exact one-to-one join; not all labelled transactions"),
    ("Institute/team/guide details", "Achieved", "Exact supplied UPIShield_Synopsis.pdf"),
    ("GitHub delivery", "Achieved", "private repository published at prasadjh-074/upisheild; verified project history on main"),
])

heading(doc, "Conclusion")
doc.add_paragraph("The demonstrated UPIShield milestone is a reproducible, causal, manual-review-only event-time pipeline with an exact synopsis worked-example test, an official final-detector three-mode M6 evaluation, and full core replay measurements. The prior-detector M6 output remains available as a clearly labelled historical baseline. The exact worked example and final dataset results do not support a within-seconds claim. A local Redis-backed lookup benchmark met the 10 ms target, a full replay measured maximum RSS below 2 GB, and the API candidate POST-to-SSE p99 was below 1 second in one local run. Pattern recall is now measured on the 3,209 listed ground-truth rows, but this is not all labelled activity or prospective evidence. The complete transaction-to-browser path and natural 24-hour expiry remain unverified; the release remains manual-review-only.")

heading(doc, "Evidence index")
for path in [
    "event_time/m6_final_20261103/weekly_batch_metrics.json",
    "event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json",
    "event_time/benchmarks/replay_full_no_pacing_rules_osrss_native_20261104.json",
    "event_time/benchmarks/live_post_sse_delivery_20261104.md",
    "event_time/benchmarks/live_post_sse_delivery_20261104.json",
    "event_time/pattern_evaluation/pattern_recall.json",
    "cmd/deliverybench/main.go",
]:
    bullet(doc, path)

doc.save(OUT)
print(OUT)
