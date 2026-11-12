# UPIShield final technical report

UPIShield is a demonstrable academic streaming manual-review prototype. Three confirmed reliability failures are repaired and tested. It is not production-ready: rule precision is weak, historical ML robustness is unresolved, and full-ledger live-stack performance remains unverified.

## Academic details

Dr. AMBEDKAR INSTITUTE OF TECHNOLOGY, Bengaluru 560056; Autonomous Institute affiliated to Visvesvaraya Technological University, Belagavi; NAAC A. School of Computer Science and Engineering, Information Science and Engineering Programme. Mini Project ISM606, Bachelor of Engineering, academic year 2025–26. Students: Prasad Jagadish Hemadri 1DA24IS074, Rida Fatima 1DA24IS083, Shibi Skandhan 1DA24IS089. Guide: Dr. Girija S, Assistant Professor, ISE Programme. Names, course and year follow the original PDF, not the placeholder DOCX draft.

## Scope and evidence

The supplied IBM synthetic bank-transfer ledger has 5,078,345 transactions and 5,177 laundering labels (0.10194%). It is a UPI-oriented stand-in, not real UPI production data. Chronological processing uses 15,018 timestamp groups and source row as deterministic tie-breaker. Review outcomes, AI opinions and pattern labels are not used as serving features. No training or threshold change occurred in this final phase.

## System and detection

The corrected offline core expires transactions before deriving each timestamp group's features, uses only strictly earlier state, then ingests the entire group. Monetary activity is separated by recorded debit/credit currency; no invented FX conversion is used. Per-account adjacency and peer references support expiry. Rules cover 6 h fan-in,24 h fan-out and pass-through, holding, chains and strictly temporal cycles to 5 hops. Bounded search can miss paths. Native-unit minimum thresholds lack economic calibration across currencies.

The live legacy replayer supplies source-row candidates through a 256-slot backpressured queue. The API normalizes manual-review decisions, persists to Redis and an expiry-preserving bounded memory mirror, then publishes SSE. Wire IDs support bounded reconnect recovery; the dashboard keeps 100 active cards and human review remains final. The corrected currency engine passed one real Redis/API/SSE fixture; a full-ledger corrected live path remains unverified. See architecture.svg and requirements_traceability.md for scope distinctions.

## Worked example

Three credits at 10:00,10:20,10:45 total 60000 INR. Three debits at 11:05,11:10,11:30 total 57500 INR. The final 19500 INR transfer completes the fan-out/pass-through example:57500/60000=0.95833, rendered PASSTHRU_96. Last credit→trigger holding is 45 minutes; first activity→trigger TTF is 90 minutes. The graph/detector fixture emits FANIN_3_6H, FANOUT_3, HOLD_45M and related reasons. A candidate does not prove laundering or authorize blocking. Browser times use local timezone; ledger example clock is UTC.

## Detection quality and batch comparison

The corrected rule baseline produced 178749 account-candidate records,178132 unique flagged transactions and 7631 flagged accounts. It flagged 264 of 5177 labeled transactions: 0.1482% transaction precision,5.0995% recall. Record-level precision uses 266 TP and 178483 FP, a different unit. Phase 1B development alternatives did not establish lower false positives while preserving precision and recall; no production replacement was authorized.

Identical rules/data produced streaming TTF median 41700 s, p90 381300 s; daily 96480/427320 s; weekly 345540/714300 s. These are conditional on 176 eligible detected accounts, not all 6357 labeled involved accounts. 6,181 are censored. Exposure is a per-currency simulated ledger proxy, not proven or prevented financial loss. Streaming reduces availability delay; batch runtime was similar and is not claimed inherently slower. Exact maps are in streaming_vs_batch.json.

## ML integration and limitations

The historical event-time v1 model at its saved threshold had 6.54% precision,0.56% recall,153 alerts and 10 TP; that poor result remains unchanged. The corrected frozen Phase 4/5 experiment had historical 66.89% precision,50.47% recall, F1 0.5753, AP 0.553963, with ordinary-period 53.33% precision and 42.03% recall. It is not a fresh independent result. All 3209 supplied joined pattern transactions areACH. The frozen model generated no non-ACH true positives at its threshold; independent behavioural generalization remains unestablished. Removing format did not fix it. The corrected experimental 83 raw/148 encoded feature contract is not compatible with the legacy 12-input live Go scorer, so it was not silently promoted. Existing Go/Python parity and frozen hashes are preserved. No AI review results became labels.

## Reliability repairs

The previous queue overflow silently lost 831/1100 generated candidates. Backpressure now accounts for all admitted attempts, surfaces cancellation and drains cooperatively. Three default 256 bursts delivered 3300/3300 with no failures, rejects or drops. TTL now uses one absolute deadline across Redis, recent entries and fallback; recovery preserves IDs and expiry. Real 2 s expiry/outage/restart checks passed; natural 24 h expiry was not observed. SSE epoch/sequence IDs, atomic snapshot cursors and bounded 1000-event/24 h replay recover missed events or issue an explicit reset. A slow reader disconnects and resumes rather than silently skipping. This is bounded recovery, not durable exactly-once business processing or crash recovery.

## Performance and verification

Fresh quiet fixture input-ready→SSE p99 ranged 263.958–403.871 ms, worst 403.871 ms, with 6600 transactions/1100 candidates per run,100 warmup and 1000 measured candidates. The initial preoptimization contended run had 4353.888 ms p99 and is preserved. Fresh 10000-request local hot-account lookup:0 errors,0.155 ms p99. POST-to-SSE:1000 successes,0 errors,0.631 ms p99. Browser paint is not part of these percentiles.

Reused Phase 2 native corrected-core measurements processed all 5,078,345 rows at 145595–152686 events/s, maxRSS 1663942656 B. They exceed 5000 events/s and meet 2 GB for that process. Full-dataset sustained API/Redis/browser throughput, aggregate live-stack memory and browser-render p99 remain unverified. Fast event handling does not establish fast accurate laundering detection.

152 Go tests passed,0 failed,0 skipped using real Redis;59 Python regressions passed; races passed across 5 packages;10 queue stress repetitions passed. Chrome showed exactly 1 new example card,100 visible cards, manual review and no console errors. Expiry/reconnect evidence and raw benchmark outputs accompany this report. 442 protected-file hashes remained identical; 8 serving-source hashes intentionally changed for the approved repairs. No historical data/model/threshold/release file changed.

## Release recommendation

Suitable for academic demonstration as an explainable manual-review prototype with transparent negative results. Not suitable for automated financial actions or a production-readiness claim. Docker is unavailable and Compose untested. Natural 24 h expiry, full-data live currency integration, browser-render latency, combined live-stack memory, independent model validation and calibrated cross-currency review economics remain gaps. No new research service, retraining, reviewer-label ingestion, pilot, production deployment, push or merge occurred. A dedicated local commit captures only approved source repairs and academic artifacts; unrelated review files remain untouched.
