"""Phase2 verification evidence/report builder. Never fits or changes serving logic."""
from pathlib import Path
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import json,hashlib,re,subprocess,shutil,copy
ROOT=Path(__file__).resolve().parents[2];O=ROOT/'reports/final_completion/phase2';W=O/'work'
def read(p):return json.loads(Path(p).read_text())
def save(n,d):(O/n).write_text(json.dumps(d,indent=2)+'\n')
def doc(n,t):(O/n).write_text(t.strip()+'\n')
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def table(h,rr):return '| '+' | '.join(h)+' |\n|'+'|'.join(['---']*len(h))+'|\n'+'\n'.join('| '+' | '.join(map(str,r))+' |' for r in rr)+'\n'
def parsebench(path):
 text=Path(path).read_text();d={k:v if v.count('.')>1 else (float(v) if '.' in v else int(v)) for k,v in re.findall(r'([a-zA-Z_0-9]+)=([0-9.]+)(?=\s|$)',text)};d['raw_output']=str(Path(path).relative_to(ROOT));return d

def main():
 ledger=read(O/'protected_hashes_before.json');assert all(sha(ROOT/p)==v for p,v in ledger.items()),'protected artifact changed'
 original=read(ROOT/'reports/final_completion/phase1/run1/currency_metrics.json');before=read(ROOT/'reports/final_completion/phase1/verification_evidence.json');cores=[]
 for i in [1,2,3]:
  path=W/f'core_run{i}';m=read(path/'currency_metrics.json');assert m['rows_processed']==5078345 and m['timestamp_groups']==15018 and m['total_labeled_transactions']==5177 and m['graph_window_seconds']==86400
  for mode in ['streaming','daily_batch','weekly_batch']:
   for k in ['candidate_count','flagged_transaction_count','flagged_labeled_transaction_count','transaction_precision','transaction_recall','accounts_flagged','time_to_flag_count','time_to_flag_median_seconds','time_to_flag_p90_seconds']:
    assert m[mode][k]==original[mode][k],(mode,k)
  assert m['simulated_exposure_proxy']==original['simulated_exposure_proxy']
  for file,h in before['byte_identical_flag_file_hashes'].items():assert sha(path/file)==h
  raw=(path/'native_resources.txt').read_text();real,user,system=map(float,re.search(r'([\d.]+) real\s+([\d.]+) user\s+([\d.]+) sys',raw).groups());rss=int(re.search(r'(\d+)\s+maximum resident set size',raw).group(1));cores.append({'repeat':i,'rows':m['rows_processed'],'full_process_wall_seconds':real,'throughput_events_per_second':m['rows_processed']/real,'peak_rss_bytes':rss,'CPU_user_seconds':user,'CPU_system_seconds':system,'process_CPU_percent_of_one_core':100*(user+system)/real,'Go_replay_runtime_seconds':m['streaming']['runtime_seconds'],'source_mapping_sha256':m['mapping_sha256'],'raw_ledger_sha256':m['raw_input_sha256']})
 e2e=[read(W/f'e2e_run{i}/result.json') for i in [1,2,3]];burst=read(W/'burst_default/result.json');demo=read(W/'live_demo/result.json');later=read(W/'live_demo_after_load/result.json')
 for d in e2e:
  m=d['replay_metrics'];assert m['rows_processed']==6600 and m['candidate_count']==1100 and m['api_accepted']==1100 and m['api_dropped']==0 and m['api_failed']==0 and m['api_rejected']==0 and d['duplicate_event_ids']==0 and d['manual_review_only'] and d['reason_codes_match_synopsis'] and not d['errors'];assert d['latency']['validated_input_ready_to_SSE']['samples']==1000
 lookups=[parsebench(W/f'riskbench{i}.txt') for i in [1,2,3]];deliveries=[parsebench(W/f'deliverybench{i}.txt') for i in [1,2,3]]
 assert all(d['sample_count']==10000 and d['successful']==10000 and d['errors']==0 for d in lookups);assert all(d['sample_count']==1000 and d['successful']==1000 and d['errors']==0 for d in deliveries)
 checks=read(O/'live_failure_and_ttl_checks.json');ml=read(O/'ml_audit_evidence.json');assert all(c['rejected'] for c in checks['invalid_requests']);assert checks['default_ttl']['near_24h'] and checks['default_ttl']['refreshed'];assert ml['maximum_absolute_error']<=1e-12
 go=[json.loads(s) for s in (O/'go_tests.jsonl').read_text().splitlines() if s.strip()];counts=Counter(r['Action'] for r in go if r.get('Test'));assert counts['pass']==132 and not counts['fail'] and not counts['skip'];py=(O/'python_tests.txt').read_text();assert '\nOK\n' in py;pycount=int(re.search(r'Ran (\d+) tests',py).group(1));race=(O/'race_tests.txt').read_text();assert 'FAIL' not in race
 ax=(O/'dashboard_live.txt').read_text();ax2=(O/'dashboard_after_benchmark.txt').read_text();assert 'ACCOUNT 10003 SOURCE ROW 5' in ax and 'Manual review only' in ax and 'FANIN_3' in ax and 'text 101' in ax2 and 'text 100' in ax2
 releases={}
 for p in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=read(ROOT/p);assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;releases[p]={'release_status':d['release_status'],'automated_actions_allowed':False}
 hardware={'CPU':subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True).strip(),'logical_CPUs':int(subprocess.check_output(['sysctl','-n','hw.ncpu'],text=True)),'RAM_bytes':int(subprocess.check_output(['sysctl','-n','hw.memsize'],text=True)),'macOS':subprocess.check_output(['sw_vers','-productVersion'],text=True).strip(),'Go':subprocess.check_output(['go','version'],text=True).strip(),'Python':subprocess.check_output([str(ROOT/'venv/bin/python'),'--version'],text=True).strip(),'Redis':subprocess.check_output(['redis-server','--version'],text=True).strip(),'Docker_available':shutil.which('docker') is not None}
 targets=[
 {'commitment':'throughput >=5000 transactions/s','status':('PASS for full-data corrected offline core; sustained full-data Redis/UI throughput UNVERIFIED' if min(d['throughput_events_per_second'] for d in cores)>=5000 else 'FAIL for measured core throughput; sustained full-data Redis/UI throughput UNVERIFIED'),'measured_min':min(d['throughput_events_per_second'] for d in cores),'unit':'events/s','scope':'three complete original-ledger currency-aware replays; all rows and process startup/load/hash/output included'},
 {'commitment':'end-to-end p99 <=1000ms','status':('PASS to active SSE client in configured fixture; full dashboard-render p99 UNVERIFIED' if max(d['latency']['validated_input_ready_to_SSE']['p99_ms'] for d in e2e)<=1000 else 'FAIL even to active SSE client; dashboard-render p99 UNVERIFIED'),'measured_worst':max(d['latency']['validated_input_ready_to_SSE']['p99_ms'] for d in e2e),'unit':'ms','scope':'read-ready transaction through grouping, graph/detection/candidate,4096 queue,HTTP,Redis and native SSE subscriber; excludes browser render; single-unit engineering fixture'},
 {'commitment':'Redis HTTP lookup p99 <=10ms','status':('PASS for tested local hot-account workload' if max(d['p99_ms'] for d in lookups)<=10 else 'FAIL for tested local lookup workload'),'measured_worst':max(d['p99_ms'] for d in lookups),'unit':'ms','scope':'three10,000 measured requests,100 warmup each,1 sequential client'},
 {'commitment':'peak memory <=2000000000 bytes','status':('PASS for full-data core process; combined full-data live-stack peak UNVERIFIED' if max(d['peak_rss_bytes'] for d in cores)<=2000000000 else 'FAIL for core memory; combined live-stack peak UNVERIFIED'),'measured_worst':max(d['peak_rss_bytes'] for d in cores),'unit':'bytes','scope':'native maxRSS of compiled corrected core command; no inference that API/Redis under full-dataset live traffic share this bound'},
 {'commitment':'payment-time availability <100ms','status':'PASS for existing-flag lookup only; preauthorization scoring UNVERIFIED','measured_worst':max(d['p99_ms'] for d in lookups),'unit':'ms','scope':'completed-ledger receiving-side features cannot be assumed available before authorization'},
 {'commitment':'zero unexpected dropped candidates','status':'FAIL under default burst; PASS only for tested4096-queue fixture','dropped_default':burst['replay_metrics']['api_dropped'],'generated_default':burst['replay_metrics']['candidate_count'],'dropped_configured':[d['replay_metrics']['api_dropped'] for d in e2e]},
 {'commitment':'per-account TTL expiry and refresh','status':'PASS while Redis healthy; expiration consistency FAIL in recent list and fallback','natural_24h_expiration':'UNTESTED'},
 {'commitment':'reliable SSE reconnect','status':'FAIL for recovery of missed events; live delivery PASS','scope':'no protocol id frame or replay from Last-Event-ID'},
 {'commitment':'corrected currency-aware full live integration','status':'UNVERIFIED','scope':'corrected core verified independently; successful live demo/latency uses existing single-amount replayer on a single-unit fixture'},
 {'commitment':'frozen experimental ML shared train/serve schema','status':'NOT INTEGRATED','scope':'83raw/148encoded experimental contract vs current12-input Go scorer; no promotion'},
 {'commitment':'Docker Compose','status':'UNTESTED: Docker unavailable'},
 {'commitment':'general within-seconds laundering discovery','status':'NOT ESTABLISHED; event processing is distinct from labeled-activity TTF','observed_first_label_TTF_median_seconds':41700,'observed_first_label_TTF_p90_seconds':381300,'scope':'conditional176 detected accounts of6357 involved accounts; no universal seconds claim'},
 {'commitment':'manual-review-only / no financial actions','status':'PASS in tested normal/failure paths and four preserved release files'}]
 targets[0]['configured_fixture_live_events_per_second_min']=min(d['replay_metrics']['throughput_events_per_second'] for d in e2e)
 evidence={'generated_local_time':datetime.now(ZoneInfo('Asia/Kolkata')).isoformat(),'phase_status':'verification complete with failures/unverified commitments; not production-ready','hardware':hardware,'targets':targets,'full_data_core_repetitions':cores,'traced_fixture_repetitions':e2e,'default_queue_burst':burst,'lookup_benchmarks':lookups,'post_to_SSE_benchmarks':deliveries,'functional_demo':demo,'post_history_demo':later,'failure_and_TTL_checks':checks,'ML_audit':ml,'Go_test_cases':dict(counts),'Python_tests_passed':pycount,'race_tests_passed':True,'protected_hash_count':len(ledger),'all_protected_hashes_unchanged':True,'release_statuses':releases,'dashboard_screenshots':['dashboard_candidate.png','dashboard_after_benchmark.png'],'event_identifier_definition':'duplicate checks use candidate flag.id in JSON payload; SSE protocol id frames are absent','production_application_modified':False,'ML_training_or_promotion':False,'review_pilot_run':False,'push_or_deployment':False,'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'experimental/completionphase2').rglob('*') if p.is_file() and p.suffix in ['.go','.py']}}
 if (O/'cleanup.json').exists():evidence['cleanup']=read(O/'cleanup.json')
 save('verification_evidence.json',evidence)
 semantic_rows=[]
 for mode in ['streaming','daily_batch','weekly_batch']:
  m=original[mode];semantic_rows.append([mode,m['candidate_count'],m['flagged_transaction_count'],m['flagged_labeled_transaction_count'],m['transaction_precision'],m['transaction_recall'],m['accounts_flagged'],m['time_to_flag_count'],m['time_to_flag_median_seconds'],m['time_to_flag_p90_seconds']])
 doc('phase1_metric_semantics_audit.md', '''# Phase1 measurement semantics audit

The preserved Phase1 source, evidence and metric definitions were reviewed before benchmarking. This phase rechecks every key count, TTF quantile and currency exposure map through three fresh complete runs; each of the three CSV flag files matches its Phase1 SHA-256. Historical files are not rewritten.

TTF begins at the first **labeled transaction involving either account endpoint** in the observation window. A credit requires detection_timestamp >= first_labeled_timestamp; a detection before that onset is not retroactively credited because its daily/weekly availability was delayed. Measure availability−onset in event time. This is defensible observed-labeled-activity timing, not proof of first lifetime fraud, initiation-time prevention or universal seconds-to-discovery. Quantiles condition on detected accounts;6181 of6357 involved accounts remain undetected in the baseline. Left/right censoring and unequal detected cohorts matter. Phase1B separately reports first-observed activity and completion timing for supplied attempts.

Every mode uses the same causal24h currency-aware graph, six-hour fan-in, bounded path rules and identical transaction population. Expire before each timestamp group; project only the current transaction; commit all group edges afterward. Daily/weekly candidates become available at next UTC day/Monday boundaries, including final partial batches. This compares **availability schedules**, not intrinsic batch CPU speed. No later row influences an earlier detection.

'''+table(['Mode','Candidate records','Unique flagged tx','Unique tx TP','Tx precision','Tx recall','Flagged accounts','TTF accounts','Median(s)','p90(s)'],semantic_rows)+'''
Candidate records count(account,source-row) pairs and may flag both endpoints. Precision264/178132 =0.1482047%; recall264/5177 =5.0994785%. Distinct accounts7631 and detected account timing176 use different units and cannot become transaction denominators. Candidate-record TP/FP is a separate statistic. Per-pattern positive-only recall does not create a labeled negative population or adjudicated case precision.

Four exact per-payment-currency exposure maps distinguish all vs labeled flow and generic earlier flags vs eligible post-onset flags. Received graph amounts retain receiving currency; outgoing amounts retain payment currency. Flag availability must be strictly earlier than a transaction to reduce exposure; same-time detections do not prevent same-group transactions. These are **simulated exposure proxies, not proven financial loss, recovered money or actually blocked transfers**. Observed flows end at the last recorded transaction. Do not add currencies or relabel the sum as rupees; no FX rates or future transactions were invented. Old pre-repair mixed-currency M6 amounts remain historical and are not used as corrected results.

Binary unranked rule candidates do not have a meaningful ranking AUPRC in this comparison. Experimental LightGBM AP, scored thresholds and base rates are separate historical metrics. The engineering fixtures below use label0 for every row and must never be used as fraud-accuracy evidence.
''')
 coretable=table(['Repeat','Rows','Full wall(s)','Events/s','Peak RSS(bytes)','User CPU(s)','System CPU(s)','CPU % of1core'],[[d['repeat'],d['rows'],d['full_process_wall_seconds'],round(d['throughput_events_per_second'],2),d['peak_rss_bytes'],d['CPU_user_seconds'],d['CPU_system_seconds'],round(d['process_CPU_percent_of_one_core'],1)] for d in cores])
 targettable=table(['Commitment','Status'],[[d['commitment'],d['status']] for d in targets])
 e2etable=[]
 for i,d in enumerate(e2e,1):
  lat=d['latency'];e2etable.append([i,d['wall_seconds'],d['replay_metrics']['throughput_events_per_second'],d['replay_metrics']['api_accepted'],lat['validated_input_ready_to_SSE']['p50_ms'],lat['validated_input_ready_to_SSE']['p95_ms'],lat['validated_input_ready_to_SSE']['p99_ms'],lat['async_queue_and_handoff']['p99_ms'],lat['detector_processing']['p99_ms']])
 doc('performance_benchmarks.md','# Measured performance and scope\n\n'+targettable+'\n## Hardware and workload\n\n```json\n'+json.dumps(hardware,indent=2)+'\n```\n\n'+'''Single local laptop, loopback HTTP/TCP, current compiled application. No production or remote service was deployed. Core runs were sequential, each with a fresh process/empty graph and the full5,078,345-row ledger; no intra-run warmup rows were excluded. File/cache warming is not controlled; the benchmark includes raw loading, alignment, hashing, graph work and all three output files. Native `/usr/bin/time -l` supplies full process wall,user/system CPU and maxRSS in bytes on macOS. CPU percentage is relative to one core; Go runtime may use the eight available CPUs. This is process utilization, not whole-machine monitoring. Existing unrelated user services were left running.

'''+coretable+'\n## Instrumented live fixture\n\n'+'''Each repetition replays1100 independent six-transfer worked-example cases:6600 transactions,1100 expected rule candidates; first100 successful candidates are warmup and1000 are measured. Labels are all0 and irrelevant to functional expectations. Producer graph processing is sequential; one bounded asynchronous HTTP worker and one active native SSE benchmark reader are used. Browser tab was closed during latency runs. Candidate processing and SSE receipt use the same process monotonic clock, without subtracting ledger2022 timestamps from2026 wall times.

An observation-only copy of the existing replayer adds timestamps around source-row availability, grouping/expiration, detector work and enqueue. It uses unchanged production graph/detector/API/Redis code; no application source was modified. The fixture is single-unit because the live replayer accepts a single Amount field. It does not certify full-data multi-currency live integration. Measurements include tracing overhead.

'''+table(['Repeat','Whole run(s)','Replay events/s','Accepted','E2E p50(ms)','p95(ms)','p99(ms)','Queue p99(ms)','Detector p99(ms)'],e2etable)+'''
End-to-end here means CSV row read-ready→timestamp-group buffering/expiration→graph/detector/candidate→async queue→HTTP/API→Redis→one native SSE client. It excludes browser paint, analyst completion and intentionally paced real time (all runs use speed0). Stage quantiles overlap in scope and **must not be added** to manufacture an end-to-end percentile. API POST roundtrip, POST-to-SSE, queue delay and detector processing are separately retained in JSON. SSE receipt may precede POST response receipt; this is not negative server latency. A production dashboard-render p99 remains unverified.

The default256 queue dropped'''+str(burst['replay_metrics']['api_dropped'])+' of1100 candidates; only'+str(burst['replay_metrics']['api_accepted'])+''' were accepted. Its successful-subset p99 cannot qualify a zero-loss SLA. One worker draining Redis-backed HTTP requests cannot absorb the detector's unpaced burst. Queue4096 absorbed this finite fixture with zero drops in all repeats, but does not establish unlimited sustained throughput or prevent backlog latency on larger bursts. No default setting was changed.

## Real Redis lookup

'''+table(['Repeat','Measured requests','Successful','Errors','Warmup','p50(ms)','p95(ms)','p99(ms)'],[[i,d['sample_count'],d['successful'],d['errors'],100,d['p50_ms'],d['p95_ms'],d['p99_ms']] for i,d in enumerate(lookups,1)])+'''
One sequential HTTP client repeatedly looks up one seeded hot account; connection reuse and local cache apply. Each request is timed through response-body drain. No broad cold-key/concurrent-bank workload is claimed. The10ms lookup target passes this workload; prior0.117/0.183ms results remain historical evidence and were not overwritten by these new observations. The `/risk` JSON field `latency_ms:0` on missing accounts is a placeholder, not this measurement.

## Independent POST-to-SSE transport microbenchmark

'''+table(['Repeat','Samples','Warmup','Errors','p50(ms)','p95(ms)','p99(ms)'],[[i,d['sample_count'],20,d['errors'],d['p50_ms'],d['p95_ms'],d['p99_ms']] for i,d in enumerate(deliveries,1)])+'''
This narrower measurement covers API validation, Redis persistence and delivery to one active SSE client. It excludes graph/detection, candidate queue and browser rendering. It must not replace the traced end-to-end result. API/Redis were running during core tests but not under full-dataset candidate traffic; their simultaneous full-stack peak memory is unverified. Corrected-core maxRSS passes2GB, not an unmeasured full-system bound.
''')
 doc('end_to_end_integration.md','''# Live integration: successful path and observed failure modes

A deterministic six-transfer transaction fixture was replayed through the existing graph/rule replayer, not injected as a fabricated detector decision. The last19,500 transfer at source row5 produced account10003 with FANIN_3,FANOUT_3,HOLD_45M,PASSTHRU_96. It reached the local Redis-backed API, `/risk/10003`, a real TCP SSE reader and the Chrome dashboard. HTTP202 and native event capture are in `work/live_demo`; `dashboard_live.txt`/`dashboard_candidate.png` show the actual visible card and Redis backend. It is a synthetic engineering example, not a labeled laundering success or ML prediction.

![Verified worked-example candidate](dashboard_candidate.png)

The dashboard shows Model score:Not supplied, which is correct for a rule candidate. API `/risk` returns risk_score0 for absent model scores; that is not evidence of actual zero model risk. The dataset/event timestamps use the project's UTC convention, while the browser displays local IST:11:30UTC becomes17:00IST. API `detection_time` is the2026 wall creation time, distinct from2022 `detection_timestamp` event time. No event timestamps were shifted to improve timing.

A fresh post-benchmark page loaded100 recent candidates; its session counter was already100 before a new SSE event. One replayed candidate raised it to101 while visible cards stayed100. Thus the bounded display works, but the session counter counts bootstrap records as well as live events; it is not strictly 'events received since open'. AX evidence is in `dashboard_after_benchmark.txt`. Initial clear screenshot above contains the full expected candidate; later bulk screenshot is a queue view.

## Verified statuses

'''+table(['Check','Actual result'],[
 ['Normal fixture propagation','PASS: each of3 runs generated/accepted1100 candidates;1000 measured after warmup; no failed/rejected HTTP sends'],
 ['Single payload ID duplication','PASS within healthy active-stream traces:0 duplicate flag.id values. These are JSON candidate IDs; no SSE protocol id frame is emitted'],
 ['Default queue zero-loss','FAIL:831/1100 dropped before API with default256-slot queue'],
 ['Configured finite-burst zero-loss','PASS within tested4096 queue fixture; no inferred hub delivery drops'],
 ['API safety rejection','PASS: client automatic-decision/release and malformed/negative requests rejected; exact status/bodies in live_failure_and_ttl_checks.json'],
 ['Default24h TTL refresh','PASS: measuredPTTL counts down and refreshes close to86,400,000ms'],
 ['Compressed2s account expiration','PASS: expired account lookup returnsflagged:false'],
 ['Recent list TTL consistency','FAIL: same expired account remains in the refreshed recent list'],
 ['Runtime Redis outage availability','PASS: backend switches to memory, newPOST returns202, manual-only preserved'],
 ['Fallback expiration consistency','FAIL: previously expired account becomesflagged:true after fallback'],
 ['SSE reconnect recovery','FAIL/unsupported: candidate posted while disconnected was not replayed even with Last-Event-ID'],
 ['Dashboard normal synchronization','PASS: actualChrome card, expected reasons, manual-only, visible queue≤100'],
 ['Dashboard exactly-once/reconnect/render timing','UNVERIFIED/unsupported: no client ID deduplication, protocol resume or rendering p99 telemetry'],
 ['Corrected currency adapter→API→dashboard','UNVERIFIED: raw-ledger adapter and live single-amount replay remain separate paths']])+'''
## Delivery, TTL and identifier limits

Healthy-stream payload IDs are assigned by RedisINCR. Repeating the same business payload creates a new candidate ID; no idempotency key or exactly-once business-event contract exists. The SSE wire sends event/data but no id field, and ignores Last-Event-ID. The dashboard reconnects by creating a new EventSource, with no durable replay or deduplication. A healthy-session duplicate test does not certify reconnection delivery.

Health's dropped_events adds bounded recent-history evictions and hub subscriber drops. At the failure-test snapshot all'''+str(checks['main_dropped_counter_breakdown']['health_combined'])+''' were history evictions, with inferred hub drops0. These are not the replay client's831 queue drops, which never reached the server. Expected display rotation at100 cards is another separate bounded-history behavior.

Storage uses JSON strings with RedisSET and a bounded recent list, rather than the literal Redis hash representation described in the synopsis. This is a documented implementation deviation, not a reason to claim a nonexistent HSET test.

The default24h TTL was measured decreasing/refreshed. Natural24h expiration is **untested**, without waiting a day. An isolated2s test proved per-account Redis expiration. Because the recent list TTL refreshes as a whole, old entries survive while other accounts refresh the list. The fallback store has no TTL, so an expired primary record can reappear after outage. This can display stale risk even though financial actions remain disabled. These failures are preserved as evidence, not waived by passing unit tests.

Independent short-TTL Redis was stopped only as a deliberate failure test. Existing user Redis/API processes on16379/18080 were never stopped. All newly started services bind loopback only and are cleaned up after verification; no production deployment occurred.
''')
 doc('ml_integration_audit.md', '''# Training/serving compatibility and frozen-model audit

No model was trained, exported, replaced, promoted or used with reviewer outcomes. All frozen/released model and threshold hashes remain unchanged.

| Path | Actual contract | Integration status |
|---|---|---|
| Existing Go source-order streamer |12 numeric features, trained historical edge-count meanings, float32 rounding beforeLeaves inference; root model/source-order threshold | Existing parity and release-guard tests pass; preserves ingestion-order semantics, not proof of strict causal event-time generalization |
| Existing event-time replayer ML policy |12 precomputed predictors from event_time features; saved threshold/release gate; checks row timestamp/label | Scores archived features; not current currency-aware online feature generation |
| Corrected recorded-ledger experiment |83 causal raw features, train-only numeric transforms/scaler/vocabulary→148 encoded inputs; frozenPython LightGBM artifact | Not wired to12-input Go scorer; dimensional mismatch must be rejected, not silently mapped |
| Phase1/1B rule engine |currency-local counts, amounts,6h/24h state and bounded temporal signals; no model score | Rule metrics are distinct from all LightGBM metrics |

Go's feature-count guard and fixed-row probability parity are necessary but do not prove matching semantic order, window duration, current-row timing, currency policy or schema version. Two12-input variants can still differ in these meanings. The corrected83/148 contract cannot be sent to the old scorer. No receiving-side feature availability before payment authorization is established. The source dataset is a synthetic bank-transfer stand-in, not liveUPI.

The root source-order model was evaluated in ingestion order; the raw file contains timestamp inversions, so its metrics must not be relabeled strict event-time performance. The historical event-time v1 model's saved threshold had6.54% precision and0.56% recall. The separate corrected Phase4 experiment had64.54%/43.03% validation precision/recall and66.89%/50.47% historical diagnostic precision/recall, AP0.55396 at frozen threshold0.09536953007773108. Those are not deployed API performance, independent generalization or Phase1 rule accuracy. Phase5/6 identified missing independent validation, ACH dependence and insufficient scenario provenance; these remain unresolved.

Read-only frozen-model reproduction checked200 fixed historical rows against cached predictions: maximum absolute difference'''+str(ml['maximum_absolute_error'])+''' within1e-12. No estimatorfit or feature regeneration occurred. The full Go suite also ran source-order/event-time Python-probability parity, linear-tree rejection, schema/count, file alignment and manual-release guards. Tests do not authorize promotion.

Model score:Not supplied on a rule card is expected. `/risk` risk_score0 without a model score and `latency_ms:0` on a missing account are API compatibility placeholders, not inference/latency evidence. API clients can provide model_score without model-hash provenance; acceptance as a manual candidate does not attest that a frozen model generated it. Phase3 needs an approved versioned schema/feature/order contract before any new live experimental-model integration.

Exact frozen artifact hashes, old model headers/threshold text and prediction reproduction are retained in `ml_audit_evidence.json`.
''')
 doc('reproducibility.md', '''# Reproduction, tests and preserved artifacts

Branch:'''+subprocess.check_output(['git','branch','--show-current'],text=True).strip()+'''. All new verification source is under `experimental/completionphase2/`; no production application source was changed. The trace copy differs only by package name, an arrival timestamp field and an optional timestamp callback before async enqueue. Production graph/detectors/API/Redis code are reused. Existing Phase1/1B code and historical outputs remain protected.

Tests:132 Go test cases passed,0 failed,0 skipped with `UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:26379`. Unlike previous skipped runs, all4 Redis integration tests actually ran. API/store/replayer race tests passed; `internal/api` has no separate test files. Python regression:'''+str(pycount)+''' passed, excluding unrelated review-workflow tests; no review pilot or fit ran. These passing regressions do not negate the separate live expiration/reconnect/overload failures.

All'''+str(len(ledger))+''' pre-existing protected hashes matched, including Phase1/1B evidence, datasets, model/threshold/preprocessing artifacts, production source and unrelated review files. Four releases remain manual_review_only and automated_actions_allowed=false. Source/benchmark hashes and raw measurement records are in `verification_evidence.json`. Docker is absent, so Compose was **not executed**; inspecting YAML is not a Compose pass. Natural24h TTL expiry remains untested. Prior benchmark records were not overwritten.

## Local commands used

Start from the project and use unused loopback ports. Do not stop existing user services or reuse completed evidence directories:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
go build -o /tmp/upishield-p2-api ./cmd/api
go build -o /tmp/upishield-p2-batchsim ./cmd/batchsim
go build -o /tmp/upishield-p2-e2e ./experimental/completionphase2/cmd
redis-server --bind 127.0.0.1 --port 26379 --save "" --appendonly no
```

In a second Terminal:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
/tmp/upishield-p2-api -addr 127.0.0.1:28080 -redis-addr 127.0.0.1:26379 -candidate-ttl 24h
```

In a third Terminal, use a new output path:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
/tmp/upishield-p2-e2e -out reports/final_completion/phase2/work/reproduce_e2e_new -queue 4096
go run ./cmd/riskbench -api-url http://127.0.0.1:28080 -redis-addr 127.0.0.1:26379 -account 98129999 -samples 10000 -warmup 100
go run ./cmd/deliverybench -api-url http://127.0.0.1:28080 -samples 1000 -warmup 20
UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:26379 GOCACHE=/tmp/upisheild-go-cache go test -count=1 ./...
```

For native core measurements, use a fresh directory and the original locally supplied ledger/mapping:

```bash
mkdir -p reports/final_completion/phase2/work/reproduce_core_new
/usr/bin/time -l -o reports/final_completion/phase2/work/reproduce_core_new/native_resources.txt \
 /tmp/upishield-p2-batchsim -mapping event_time/ordered_transactions.csv -raw-input HI-Small_Trans.csv \
 -out-dir reports/final_completion/phase2/work/reproduce_core_new -graph-window-seconds 86400
```

The failure script assumes a **separate test-owned Redis26380/API28081 with2s TTL** and deliberately shuts that Redis down. Do not point it at a user/production service. The original failure evidence is already preserved; repeating it is not required to inspect this audit. No FLUSH or deletion of user data occurred. Three audit-specific regression tests also passed, covering semantic-version parsing, drop denominators and warmup/ID accounting (`audit_evidence_tests.txt`). The report builder revalidates existing official runs, logs and protected hashes; rerunning it trains nothing. A report parser initially treated Redis semantic version8.10.2 as a number; parsing was corrected without changing measurements. The original error is preserved in `work/report_parser_failure.txt`. No commit, push or production deployment was attempted.
''')
 doc('remaining_gaps_phase3.md','''# Phase3 priorities and remaining commitments

1. **Fix expiration consistency before relying on fallback/recent risk views.** A key can expire while old recent-list entries remain, and fallback resurrects an expired candidate. Define expiry timestamps consistently across primary, mirror, lists and lookup; add live regression coverage. Current unit tests pass but do not cover this observed semantic inconsistency.
2. **Define a loss/backpressure contract.** Default256 queue dropped831/1100 candidates in the burst. A4096 queue passed the finite fixture, not unlimited load. Decide bounded blocking, throttling, durable buffering or explicit loss handling; measure sustained full-data live traffic and queue-age limits. Do not change defaults based only on this small benchmark without review.
3. **Define resumable delivery and business idempotency.** SSE has no protocolid or replay; candidates posted while disconnected are missed. Duplicate POSTs become distinct IDs. The UI has no ID deduplication and can miscount bootstrap records as session events. Healthy active-stream payload uniqueness is not exactly-once delivery. Preserve manual review.
4. **Connect the corrected currency-aware core to the live API in an approved versioned path.** Current full-data core and the successful single-unit live fixture are separate evidence. Do not pretend the cleaned one-amount replayer is currency-qualified or swap model feature meanings silently.
5. **Measure final rendering and joint load.** Source-ready→SSE p99 passed the configured engineering fixture, but full dashboard-render p99, combined full-data live-stack memory and sustained Redis delivery throughput remain unverified. Add browser-render telemetry/controlled load and report each stage separately. Do not sum stage p99s or use microbenchmarks as full-path SLA.
6. **Keep ML research separate from release.** The83/148-feature experimental scorer does not match the12-input Go contract. Freeze hashes/thresholds; require a reviewed schema and preprocessing implementation before integration, with no retraining/promotion implied. Historical metrics and poor ordinary-period review-capacity results remain limitations.
7. **Academic documentation reconciliation.** Carry current measured scope, TTL/reconnect/drop failures, model limitations, simulation-only exposure and missing independent labels into the final report/slides. Do not claim all synopsis outcomes or production readiness. Within-seconds laundering discovery is not established by subsecond event processing.
8. **Environment-only untested items.** Docker Compose is untested because Docker is unavailable. Natural24h expiry is untested; compressed expiry and default TTL measurement are valid narrower evidence. Neither warrants waiting a day or installing new infrastructure in this phase.

Phase2 verification is complete because each commitment has a measured pass/fail or explicit unverified status. These findings are not approval to deploy, replace rules/models, automate financial decisions or use AI review judgments as labels. No Git push was performed.
''')
 doc('README.md','# Final Completion Phase2 — verification with explicit failures\n\n'+targettable+'\nCore throughput and memory and local lookup targets pass their measured scopes. The live fixture reaches Redis/API/SSE/dashboard, but default-queue loss, inconsistent expiration and missing reconnect recovery remain real failures. Full browser-render p99 and corrected-currency full live integration remain unverified. This is not a production-readiness claim.\n\n'+ '\n'.join('- ['+n+']('+n+')' for n in ['phase1_metric_semantics_audit.md','performance_benchmarks.md','end_to_end_integration.md','ml_integration_audit.md','reproducibility.md','remaining_gaps_phase3.md','verification_evidence.json'])+'\n\n![Actual manual-review candidate](dashboard_candidate.png)')
 print(json.dumps({'core':cores,'Go':dict(counts),'Python':pycount,'protected':len(ledger),'targets':targets},indent=2))
if __name__=='__main__':main()
