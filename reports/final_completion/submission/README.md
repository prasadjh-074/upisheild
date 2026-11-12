# UPIShield academic submission

This is the final evidence-backed submission for an academic streaming manual-review prototype. It is **not production-ready**. Do not interpret a candidate as a fraud verdict or enable automated financial actions.

Start with the corrected synopsis, technical report and presentation. Use the complete 25-row traceability matrix to distinguish PASS, FAIL, PARTIAL and UNVERIFIED requirements.

| Deliverable | Files |
|---|---|
| Corrected synopsis | `UPIShield_Corrected_Synopsis.pdf`, `.docx` |
| Technical report | `UPIShield_Final_Technical_Report.pdf`, `.docx`, `final_technical_report.md` |
| Presentation | `UPIShield_Final_Presentation.pptx` (9 slides) |
| Requirements | `requirements_traceability.md`, `.json` |
| Measurements | `benchmark_results.md`, `.json`, `riskbench.txt`, `deliverybench.txt` |
| Fair batch comparison | `streaming_vs_batch.md`, `.json` |
| Reliability | `reliability_repair_verification.md`, `live_reliability_evidence.json`, `verification_evidence.json` |
| Architecture | `architecture.svg`, `.png`, `.mmd` |
| Demo | `demo_guide.md`, `dashboard_live.jpg`, `dashboard_candidate.jpg`, `dashboard_evidence.json`, `sse_reconnect_capture.txt` |
| Reproduction | `reproduction_instructions.md`; source under `experimental/completionphase3/` |

Fresh Phase 3 measurements: three default-queue bursts delivered 3,300/3,300 candidates with zero failures/rejects/drops. Worst quiet input-ready-to-SSE p99 was 403.871 ms, excluding browser rendering. Lookup: 10,000 successful local hot-account requests, zero errors, p99 0.155 ms. Real compressed expiry, outage/recovery and bounded SSE reconnect checks passed. Reused full-data core throughput/memory measurements are explicitly identified as Phase 2 evidence.

All 152 Go tests and 59 existing Python regressions passed; race checks passed in five packages, and ten queue stress repetitions passed. Package acceptance checks are recorded separately in `submission_acceptance_tests.txt`. Immutable model/data/release/report artifacts are preserved. Eight pre-existing serving/test-source hashes intentionally differ for the repairs; they are not counted as unchanged immutable artifacts.

Important limitations: 0.1482% rule transaction precision and 5.0995% recall; long conditional detection times; historical corrected ML results are not independent generalization; experimental features are not a compatible live model replacement. Full-data live currency integration, browser-render p99 and combined live-stack peak memory are unverified. Docker Compose and natural 24-hour expiry are untested. Bounded process-local SSE recovery and memory fallback do not provide durable crash recovery or distributed exactly-once processing.

The original PDF's institutional cover is preserved exactly in the corrected PDF. The editable DOCX reconstructs its cover text and logos and provides editable body text and a three-student plan. Original PDF and draft DOCX remain unchanged. No raw datasets, model weights, credentials, environment files or untracked review-workflow files are included.

The package depends on the locally supplied immutable dataset and frozen experiment files for reproducing historical numerical regressions; those large/private prerequisites are intentionally not distributed. Do not infer that a data-free clone reproduces every data-dependent test without those inputs. No retraining, pilot, deployment, push or merge is authorized by these instructions.
