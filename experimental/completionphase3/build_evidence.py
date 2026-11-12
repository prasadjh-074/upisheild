"""Compile actual evidence; no fitting, no serving configuration changes."""
import json,hashlib,re,collections,shutil,datetime
from pathlib import Path
R=Path(__file__).resolve().parents[2];O=R/'reports/final_completion/phase3';S=R/'reports/final_completion/submission';W=O/'work'
def read(p):return json.loads(Path(p).read_text())
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def save(p,d):Path(p).write_text(json.dumps(d,indent=2)+'\n')
def doc(n,t):(S/n).write_text(t.strip()+'\n')
def table(headers,rows):return '| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+'\n'.join('| '+' | '.join(str(v) for v in row)+' |' for row in rows)+'\n'
old=read(O/'protected_hashes_before.json')
# Only sources explicitly repaired or prerequisites from the approved Phase1
# are expected to differ. Every historical artifact remains immutable.
allowed={'internal/flags/redis_integration_test.go','cmd/api/main.go','internal/api/server.go','internal/api/static/app.js','internal/flags/flags.go','internal/flags/redis_store.go','internal/flags/resilient_store.go','internal/replayer/replayer.go','internal/replayer/replayer_test.go'}
changed=[];unchanged={}
for p,h in old.items():
 now=sha(R/p)
 if now!=h:
  assert p in allowed,('unexpected protected change',p)
  changed.append({'path':p,'before_sha256':h,'after_sha256':now,'reason':'approved reliability source repair; not an immutable model/data artifact'})
 else:unchanged[p]=h
save(O/'protected_hashes_after.json',{'unchanged':unchanged,'intentional_source_repairs':changed,'unexpected_changes':[]})
p2=read(R/'reports/final_completion/phase2/verification_evidence.json');m6=read(R/'reports/final_completion/phase1/run1/currency_metrics.json');live=read(O/'live_reliability_evidence.json');ui=read(O/'dashboard_evidence.json')
assert live['compressed_ttl']['pass'] and live['runtime_failure_recovery']['pass'] and live['SSE_reconnect']['pass'] and live['replay_window_expiration']['pass']
assert ui['sessionCounter']=='1' and ui['matchingCards']==1 and ui['visibleQueue']=='100' and not ui['browserErrors']
bursts=[]
for i in [2,3,4]:
 d=read(W/f'default_burst_run{i}/result.json');mm=d['replay_metrics'];assert mm['api_accepted']==1100 and mm['api_queued']==1100 and mm['api_dropped']==0 and mm['api_failed']==0 and mm['api_rejected']==0 and d['duplicate_event_ids']==0 and d['manual_review_only'] and not d['errors']
 bursts.append(d)
worst=max(d['latency']['validated_input_ready_to_SSE']['p99_ms'] for d in bursts)
look=(O/'riskbench.txt').read_text();delivery=(O/'deliverybench.txt').read_text();assert 'successful=10000 errors=0' in look and 'p99_ms=0.155' in look
assert 'successful=1000 errors=0' in delivery
rows=[json.loads(x) for x in (O/'go_tests.jsonl').read_text().splitlines() if x.strip()];counts=collections.Counter(x['Action'] for x in rows if x.get('Test'));assert counts['pass']==152 and not counts['fail'] and not counts['skip']
assert 'Ran 59 tests' in (O/'python_tests.txt').read_text() and '\nOK\n' in (O/'python_tests.txt').read_text()
assert 'FAIL' not in (O/'race_tests.txt').read_text() and (O/'race_tests.txt').read_text().count('ok  ')==5
assert 'FAIL' not in (O/'stress_repetitions.txt').read_text()
releases={}
for p in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
 d=read(R/p);assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;releases[p]={'release_status':d['release_status'],'automated_actions_allowed':False,'sha256':sha(R/p)}
requirements=[
['M1 ordered 1–1000x replay','PASS','Go replayer/event-time tests','Ordered, timestamp-group isolated replay','Global batch sort loads ledger in memory'],
['M2 rolling 24h graph and stale-edge expiry','PASS','Phase1 two full runs + graph/currency regressions','5,078,345 rows; 15,018 groups','Active-window state and full input are separate memory costs'],
['Currency-separated monetary state','PARTIAL','Currency live fixture and Phase1 full-data core','INR positive reaches Redis/SSE; mixed-unit negative has zero flags','Legacy cleaned replayer has no currency fields; no full-data live currency claim'],
['M3 fan-in/out, pass-through and holding','PASS','Deterministic positive/negative/boundary tests','FANIN_3_6H, FANOUT_3, PASSTHRU_96, HOLD_45M','Heuristic thresholds; 5000 native units are not equal economic value across currencies'],
['M3 strictly temporal chains and cycles up to five hops','PASS','Positive/negative/time/amount/hop/cap regressions','Bounded chronological search','Branch16/work4096 can miss paths; FX flow paths excluded'],
['Worked example timing and reasons','PASS','Currency live test + dashboard engineering demo','Last credit10:45; flag11:30; holding45min; first activity TTF90min','Engineering fixture is not laundering precision evidence'],
['M4 frozen LightGBM parity','PASS','Existing Go/Python parity + Phase2 frozen audit','12-input serving parity; 148-input frozen experiment preserved','No model retrained or promoted'],
['M4 corrected experimental training-serving contract','PARTIAL','Phase2 ML integration audit','83raw/148encoded vs legacy12-input serving schema','Corrected experimental model not wired to live scorer'],
['M4 independent behavioural generalization','UNVERIFIED','Phase5/6 reports','Historical frozen P66.89%, R50.47%; non-ACH R0%','Historical test examined; no independent compatible labels'],
['Cost-based threshold objective','PARTIAL','Training/evaluation reports','Validation-selected frozen thresholds retained','No approved cross-currency loss or false-alert cost'],
['M5 Redis expiry, refresh, fallback and recovery','PASS','Real short-TTL/restart tests + races','2s expiration consistent; recovery preserves original deadline and IDs','Single API writer; bounded memory fallback; not durable on API crash'],
['Natural 24h expiration','UNVERIFIED','Default PTTL measured near24h; compressed expiry tested','No24h wait performed','Untested; compressed test is not natural24h observation'],
['M5 Redis lookup p99<=10ms','PASS','Fresh10000-request riskbench','10000 successes,0errors,p99 .155ms','Local sequential hot account; not cold-key or bank scale'],
['Default-queue burst admission and delivery','PASS','Three1100-candidate native bursts; stress/cancel tests','3300/3300 accepted,0failed/rejected/dropped','Healthy local API/Redis, graceful/cooperative shutdown; no crash/exactly-once guarantee'],
['SSE recovery and dashboard synchronization','PASS','Real Last-Event-ID reconnect + Chrome screenshot','Ordered replay, explicit reset, one live card, no browser errors','1000events or24h, process-local epoch; beyond window requires snapshot'],
['M6 same-detector streaming/daily/weekly','PASS','Two deterministic Phase1 runs; Phase2 reproduction','178749 candidate records each; detector results identical','Batch compute is not shown slower; availability differs'],
['TTF, precision/recall and exposure semantics','PASS','Phase1 semantics audit and exact per-currency exposure','P .1482%, R5.0995%; stream median41700s','TTF conditional on176detected; exposure proxy is not proven financial loss'],
['General within-seconds laundering discovery','FAIL','Full-data TTF and weak detector precision','Median first-label TTF41700s, p90 381300s','Processing speed does not establish early accurate detection'],
['Throughput>=5000events/s','PASS','Phase2 three native complete core runs reused','145595–152686events/s','Offline corrected core; sustained full-data live-stack unverified'],
['End-to-end p99<=1second','PARTIAL','Three repaired default-queue fixture repetitions',f'Worst {worst:.3f}ms to native SSE client','No browser-render or full-data live-stack p99; finite fixture only'],
['Peak memory<=2GB','PARTIAL','Phase2 native maxRSS reused','Worst1663942656B corrected core','Combined full-data API/Redis/browser peak unverified'],
['Pattern-level recall','PARTIAL','Phase1 exact pattern joins; Phase6 provenance audit','3209 supplied records uniquely joined; allACH','No independent unseen-pattern holdout; non-ACH pattern labels missing'],
['Docker Compose / optional monitoring','UNVERIFIED','Compose present; Docker unavailable','Not executed; no Grafana/Prometheus claim','Not required to demonstrate verified native local prototype'],
['Manual review only and no financial actions','PASS','Four protected release files; rejection/safety tests','automated_actions_allowed=false','Human review needed; AI review outputs never training labels'],
['Academic report, synopsis, slides and demo','PASS','Submission inventory + rendered visual QA','Dedicated academic submission package','No production readiness claim; upstream push intentionally not performed']]
save(S/'requirements_traceability.json',{'requirements':[dict(zip(['requirement','status','evidence','measured_result','limitation'],r)) for r in requirements]})
doc('requirements_traceability.md','# Final synopsis traceability\n\nScope follows the original academic synopsis. PASS applies only to the evidence and scope named; it does not certify a production system.\n\n'+table(['Synopsis requirement','Status','Test evidence','Measured result','Remaining limitation'],requirements))
bench={'hardware':p2['hardware'],'repaired_default_queue_fixture':bursts,'lookup_raw':look,'post_to_SSE_raw':delivery,'historical_core_measurements_reused':p2['full_data_core_repetitions'],'initial_preoptimization_contended_burst':read(W/'default_burst_run1/result.json'),'full_data_live_stack_verified':False,'browser_render_p99_verified':False}
save(S/'benchmark_results.json',bench);save(S/'streaming_vs_batch.json',m6)
save(O/'verification_evidence.json',{'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'academic manual-review prototype; not production-ready','tests':{'Go_passed':152,'Go_failed':0,'Go_skipped':0,'Python_passed':59,'race_packages_passed':5,'queue_stress_repetitions':10},'repaired_default_queue_bursts':[{k:d[k] for k in ['cases','transactions','queue_capacity','replay_metrics','duplicate_event_ids','latency']} for d in bursts],'worst_fixture_p99_ms':worst,'lookup_p99_ms':.155,'live_checks':live,'dashboard':ui,'release_statuses':releases,'protected_artifacts_unchanged_count':len(unchanged),'intentional_reliability_source_changes':changed,'unexpected_protected_changes':[],'constraints':{'ML_training':False,'model_promotion':False,'review_pilot':False,'reviewer_labels_used':False,'production_deployment':False,'push':False}})
reliability=f'''# Reliability repairs and verification

The three Phase2 failures were repaired and verified locally on2026-11-12. The release remains manual-review-only. This establishes an academic prototype under stated conditions, not production readiness.

## Bounded candidate admission

The existing256-slot async queue now blocks the producer until a slot is available. It no longer drops on overflow. Cancellation/closed admission returns false, increments the not-admitted counter, and makes replay return an error. Close stops admission, releases waiting producers, drains admitted work, and cancels delivery after30seconds. Sinks must honor context. Every admitted attempt is accounted as accepted, rejected or failed; there is no automatic HTTP retry because a lost response can conceal server acceptance.

Three quiet native bursts each processed6600 fixture transactions and delivered1100/1100 candidates through Redis and SSE with queue256, one HTTP worker,100warmup and1000measured samples. There were0queue drops,0HTTP failures/rejections,0duplicate payload IDs and no benchmark errors. Worst input-ready→SSE p99 was{worst:.3f}ms. Ten repetitions of queue stress/cancellation/shutdown tests passed. Zero loss is established for these healthy finite bursts and graceful cooperative drain; it does not cover process crashes, unbounded sustained overload, ambiguous HTTP failures, beyond-retention storage, or distributed exactly-once processing.

An initial contended run before eliminating avoidable recent-list scans delivered1100/1100 but had4353.888ms p99. It is retained in benchmark_results.json and classified as a failed latency observation for that earlier implementation/load. Three final quiet measurements are separately identified; this is not a guarantee under arbitrary CPU contention.

## One lifetime across Redis, recent and fallback

Every new accepted candidate receives a server-owned absolute expires_at. Redis uses absolute PXAT; recent lists filter entry deadlines; the bounded memory store uses the same deadline. Mirror reads deduplicate by ID and never refresh expiry. New candidate events can refresh an account with a new ID/deadline. Legacy records without a known absolute expiry are conservatively inactive; they are not assigned a fresh lifetime on read.

A runtime outage switches to bounded memory. Operations periodically retry recovery after a1s retry interval, copy only unexpired retained records, preserve IDs/deadlines, and advance the Redis ID sequence. Recovery is serialized with access. The supported topology is one API writer per Redis prefix, not multiple partitioned writers. The in-memory mirror retains at most1000 recent candidates; older account state may be unavailable during an outage. It is not a durable ledger or complete all-account failover replica. Redis capacity evictions are exposed separately from SSE disconnects.

Real compressed2s tests verified countdown, refresh, account expiry, recent-list expiry, no stale fallback resurrection, Redis restart and unchanged recovered expiry. Default24h PTTL refresh was measured; natural24h expiry remains UNTESTED. Redis server clocks and API clocks must be synchronized. All five package race checks passed.

## Bounded SSE recovery

Each event has a wire id of process-epoch:sequence. Subscribe and replay selection share one lock. Last-Event-ID resumes strictly after the acknowledged cursor; an initial snapshot includes an atomic cursor for race-free connection. Retention is the latest1000 events or24hours, whichever is shorter, in memory. Cursor expiry, invalid cursors or process restart produce an explicit reset event and snapshot reload. Expired candidates are not replayed as active.

A slow subscriber whose128-slot live queue fills is disconnected rather than silently skipping later events. Browser-native EventSource retry preserves its cursor; replay supplies missed events inside the retained window. Duplicate card IDs are suppressed; the browser displays at most100 active candidates, expires them locally, and counts only new session events. A reset cannot recover a full historical audit outside retention. API restarts lose replay memory; the epoch identifies that gap. Delivery to a connected browser is not an application-level durable acknowledgment.

Real disconnect/reconnect recovered two missed events in order with stable IDs, no replay of the acknowledged event, and an explicit reset after1002 additional posts. Unit/race tests cover atomic subscribe, ordering, time/count expiry and overflow. Chrome showed one worked-example card, session count1, visible100 and no console errors. GUI offline/reconnect timing was not separately measured.

## Currency-aware fixture

Six INR transfers passed through the corrected currency book, causal detector, HTTP, Redis, lookup and native SSE. One19500INR candidate was emitted at source5 with FANIN_3_6H and related reasons. A mixed USD-in/INR-out negative fixture produced no candidates. This is an engineering integration fixture, not full-ledger live currency verification. Existing cleaned replayer/API amounts carry no currency provenance; do not feed mixed-currency amounts to that legacy path or claim a full corrected experimental ML live integration.

## Regression and safety

152Go tests passed,0failed,0skipped with real test-owned Redis.59Python tests passed without fitting or pilot execution. Race tests passed for flags, API, replayer, currency simulator and API command; ten stress repetitions passed. {len(unchanged)}protected files retained their hashes; {len(changed)}expected serving-source repairs differ from the pre-change source snapshot. No immutable dataset, model, threshold, historical result, workbook or release-status file changed. All four releases remain manual_review_only and automated_actions_allowed=false.
'''
doc('reliability_repair_verification.md',reliability)
perf='# Final benchmark results\n\nFresh Phase3 results are distinguished from reused Phase2 core evidence. Hardware: AppleM2,8CPUs,16GiB,macOS26.2,Go1.27.3,Redis8.10.2.\n\n'+table(['Run','Queue','Transactions','Accepted','Errors/drops','Warmup/measured','Input-ready→SSE p99(ms)'],[[i,256,6600,1100,'0/0','100/1000',f'{d["latency"]["validated_input_ready_to_SSE"]["p99_ms"]:.6f}'] for i,d in enumerate(bursts,1)])+f'''\nOne producer, one HTTP worker, one native SSE reader, no replay pacing. Times use the same monotonic process clock; input readiness is after CSV read/validation, not disk acquisition. Backpressure may slow source consumption; throughput includes the full replay/drain duration. Browser rendering and analyst time are excluded. Stage percentiles overlap and must not be added. No full-data live-stack p99 is measured.

Lookup:10000successes,0errors,100warmup,one sequential hot account, p50 .104ms,p95 .119ms,p99 .155ms. POST-start→SSE:1000successes,0errors,20warmup,p50 .297ms,p95 .559ms,p99 .631ms. These narrower measurements do not replace source-to-SSE.

Reused Phase2 full-data corrected core:5,078,345rows,15,018groups,three repetitions145594.75–152686.26events/s, maxRSS1663942656B. These core measurements did not include full-dataset API/Redis/browser traffic; combined stack memory and sustained live throughput remain unverified. Core detector code was unchanged in Phase3. Prior benchmark history .275/.117/.183ms and Phase2 .408/.329/.492ms lookup p99 remains intact; these are different runs, not values to average into a new percentile.

Earlier Phase2 queue256 lost831/1100; the new zero-loss runs supersede that behavior under the stated fixture. The initial preoptimization contended Phase3 run had4353.888ms p99 with zero loss and remains recorded. Natural24h expiration and Compose are untested; neither is claimed passed. No fraud-detection-delay improvement follows from transport latency.
'''
doc('benchmark_results.md',perf)
mode_rows=[]
for name in ['streaming','daily_batch','weekly_batch']:
 d=m6[name];mode_rows.append([name,d['candidate_count'],d['flagged_transaction_count'],d['accounts_flagged'],d['time_to_flag_count'],d['time_to_flag_median_seconds'],d['time_to_flag_p90_seconds']])
doc('streaming_vs_batch.md','# Streaming versus batch\n\nReused corrected Phase1 comparison, deterministically reproduced in Phase2; no historical metrics overwritten. All modes share the same input,24h graph, detectors and eligible causal information. Only flag availability differs.\n\n'+table(['Mode','Candidate records','Unique flagged transactions','Flagged accounts','Credited accounts','TTF median(s)','TTF p90(s)'],mode_rows)+'''\nTransaction precision264/178132=.1482047%; recall264/5177=5.0994785%. Candidate-record precision266/178749=.1488120% uses a different denominator. These are not account guilt or adjudicated case precision.6,357 accounts are involved in labeled transfers;176 have an eligible later detection and6,181 are censored. Conditional detected-account TTF is not population-wide early recall.

For each account, onset is its first labeled transfer as either endpoint. Only detections at or after onset are eligible; TTF is availability minus onset. Same-time-group state is isolated. A daily boundary is the next00:00UTC; weekly is followingMonday00:00UTC, including partial final weeks. No future batch data enters earlier detector state.

Money escaped is a simulated exposure proxy. Endpoint protection requires a flag available strictly before a transaction. Separate measures cover all and labeled flows before any endpoint flag, and between first labeled activity and the eligible later flag. Exact totals are retained separately by payment currency in streaming_vs_batch.json; no FX rates, cross-currency total, prevented loss or actual financial-loss claim is made. Binary unranked rules have no reported AUPRC here. Different batch schedules demonstrate availability delay, not inherently slower computation.
''')
report=f'''# UPIShield final technical report

UPIShield is a demonstrable academic streaming manual-review prototype. Three confirmed reliability failures are repaired and tested. It is not production-ready: rule precision is weak, historical ML robustness is unresolved, and full-ledger live-stack performance remains unverified.

## Academic details

Dr. AMBEDKAR INSTITUTE OF TECHNOLOGY, Bengaluru560056; Autonomous Institute affiliated to Visvesvaraya Technological University, Belagavi; NAAC A. School of Computer Science and Engineering, Information Science and Engineering Programme. Mini ProjectISM606, Bachelor of Engineering, academic year2025–26. Students:Prasad Jagadish Hemadri1DA24IS074, Rida Fatima1DA24IS083, Shibi Skandhan1DA24IS089. Guide:Dr.GirijaS, Assistant Professor,ISE Programme. Names, course and year follow the original PDF, not the placeholder DOCX draft.

## Scope and evidence

The supplied IBM synthetic bank-transfer ledger has5,078,345 transactions and5,177 laundering labels (.10194%). It is a UPI-oriented stand-in, not real UPI production data. Chronological processing uses15,018timestamp groups and source row as deterministic tie-breaker. Review outcomes, AI opinions and pattern labels are not used as serving features. No training or threshold change occurred in this final phase.

## System and detection

The corrected offline core expires transactions before deriving each timestamp group's features, uses only strictly earlier state, then ingests the entire group. Monetary activity is separated by recorded debit/credit currency; no invented FX conversion is used. Per-account adjacency and peer references support expiry. Rules cover6h fan-in,24h fan-out and pass-through,holding,chains and strictly temporal cycles to5hops. Bounded search can miss paths. Native-unit minimum thresholds lack economic calibration across currencies.

The live legacy replayer supplies source-row candidates through a256-slot backpressured queue. The API normalizes manual-review decisions, persists to Redis and an expiry-preserving bounded memory mirror, then publishes SSE. Wire IDs support bounded reconnect recovery; the dashboard keeps100 active cards and human review remains final. The corrected currency engine passed one real Redis/API/SSE fixture; a full-ledger corrected live path remains unverified. See architecture.svg and requirements_traceability.md for scope distinctions.

## Worked example

Three credits at10:00,10:20,10:45 total60000INR. Three debits at11:05,11:10,11:30 total57500INR. The final19500INR transfer completes the fan-out/pass-through example:57500/60000=.95833, renderedPASSTHRU_96. Last credit→trigger holding is45minutes; first activity→trigger TTF is90minutes. The graph/detector fixture emits FANIN_3_6H,FANOUT_3,HOLD_45M and related reasons. A candidate does not prove laundering or authorize blocking. Browser times use local timezone; ledger example clock is UTC.

## Detection quality and batch comparison

The corrected rule baseline produced178749 account-candidate records,178132 unique flagged transactions and7631 flagged accounts. It flagged264 of5177 labeled transactions: .1482%transaction precision,5.0995%recall. Record-level precision uses266TP and178483FP, a different unit. Phase1B development alternatives did not establish lower false positives while preserving precision and recall; no production replacement was authorized.

Identical rules/data produced streaming TTF median41700s,p90 381300s; daily96480/427320s; weekly345540/714300s. These are conditional on176 eligible detected accounts, not all6357 labeled involved accounts. 6,181 are censored. Exposure is a per-currency simulated ledger proxy, not proven or prevented financial loss. Streaming reduces availability delay; batch runtime was similar and is not claimed inherently slower. Exact maps are in streaming_vs_batch.json.

## ML integration and limitations

The historical event-time v1 model at its saved threshold had6.54%precision,.56%recall,153alerts and10TP; that poor result remains unchanged. The corrected frozen Phase4/5 experiment had historical66.89%precision,50.47%recall,F1 .5753,AP .553963, with ordinary-period53.33%precision and42.03%recall. It is not a fresh independent result. All3209 supplied joined pattern transactions areACH. The frozen model generated no non-ACH true positives at its threshold; independent behavioural generalization remains unestablished. Removing format did not fix it. The corrected experimental83raw/148encoded feature contract is not compatible with the legacy12-input live Go scorer, so it was not silently promoted. Existing Go/Python parity and frozen hashes are preserved. No AI review results became labels.

## Reliability repairs

The previous queue overflow silently lost831/1100 generated candidates. Backpressure now accounts for all admitted attempts, surfaces cancellation and drains cooperatively. Three default256 bursts delivered3300/3300 with no failures, rejects or drops. TTL now uses one absolute deadline across Redis, recent entries and fallback; recovery preserves IDs and expiry. Real2s expiry/outage/restart checks passed; natural24h expiry was not observed. SSE epoch/sequence IDs, atomic snapshot cursors and bounded1000-event/24h replay recover missed events or issue an explicit reset. A slow reader disconnects and resumes rather than silently skipping. This is bounded recovery, not durable exactly-once business processing or crash recovery.

## Performance and verification

Fresh quiet fixture input-ready→SSE p99 ranged263.958–403.871ms, worst{worst:.3f}ms, with6600transactions/1100candidates per run,100warmup and1000measured candidates. The initial preoptimization contended run had4353.888ms p99 and is preserved. Fresh10000-request local hot-account lookup:0errors,.155ms p99. POST-to-SSE:1000successes,0errors,.631ms p99. Browser paint is not part of these percentiles.

Reused Phase2 native corrected-core measurements processed all5,078,345rows at145595–152686events/s, maxRSS1663942656B. They exceed5000events/s and meet2GB for that process. Full-dataset sustained API/Redis/browser throughput, aggregate live-stack memory and browser-render p99 remain unverified. Fast event handling does not establish fast accurate laundering detection.

152Go tests passed,0failed,0skipped using real Redis;59Python regressions passed; races passed across5packages;10queue stress repetitions passed. Chrome showed exactly1new example card,100visible cards, manual review and no console errors. Expiry/reconnect evidence and raw benchmark outputs accompany this report. {len(unchanged)}protected-file hashes remained identical; {len(changed)}serving-source hashes intentionally changed for the approved repairs. No historical data/model/threshold/release file changed.

## Release recommendation

Suitable for academic demonstration as an explainable manual-review prototype with transparent negative results. Not suitable for automated financial actions or a production-readiness claim. Docker is unavailable and Compose untested. Natural24h expiry, full-data live currency integration, browser-render latency, combined live-stack memory, independent model validation and calibrated cross-currency review economics remain gaps. No new research service, retraining, reviewer-label ingestion, pilot, production deployment, push or merge occurred. A dedicated local commit captures only approved source repairs and academic artifacts; unrelated review files remain untouched.
'''
doc('final_technical_report.md',report)
# Human-readable summaries use normal typography; replace compressed number/word
# boundaries in the prose, preserving code paths and exact JSON evidence.
for name in ['requirements_traceability.md','reliability_repair_verification.md','benchmark_results.md','streaming_vs_batch.md','final_technical_report.md']:
 p=S/name
 text=p.read_text();text=re.sub(r'(?<=[a-zA-Z%])(?=\d)', ' ',text);text=re.sub(r'(?<=\d)(?=[a-zA-Z])',' ',text)
 # Don't corrupt URLs, paths, requirement IDs or source variable names: source
 # paths appear in fenced reproduction docs separately, not these prose files.
 for a,b in {'Mini ProjectISM 606':'Mini Project ISM606','Dr.GirijaS':'Dr. Girija S','renderedPASSTHRU':'rendered PASSTHRU','AppleM2':'Apple M2','F 1':'F1','p 90':'p90','v 1':'v1','p 99':'p99','p 95':'p95','p 50':'p50','M 2':'M2','1 DA 24 IS 074':'1DA24IS074','1 DA 24 IS 083':'1DA24IS083','1 DA 24 IS 089':'1DA24IS089','FANIN_3_6 H':'FANIN_3_6H','HOLD_45 M':'HOLD_45M','Phase 1 B':'Phase 1B'}.items(): text=text.replace(a,b)
 text=re.sub(r'(?<=[\s(,:=])\.(?=\d)','0.',text);text=re.sub(r'(?<=%)(?=[A-Za-z])',' ',text);text=re.sub(r',(?=[A-Za-z])',', ',text);text=re.sub(r':(?=[A-Za-z])',': ',text);text=re.sub(r';(?=[A-Za-z])','; ',text)
 p.write_text(text)
for p in ['live_reliability_evidence.json','dashboard_evidence.json','verification_evidence.json','protected_hashes_after.json','riskbench.txt','deliverybench.txt','race_tests.txt','currency_live_fixture.txt','sse_reconnect_capture.txt','dashboard_live.jpg','dashboard_candidate.jpg']:
 shutil.copyfile(O/p,S/p)
print('Evidence compiled',counts,'unchanged',len(unchanged),'approved source repairs',len(changed))
