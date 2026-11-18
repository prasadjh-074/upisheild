"""Build final core-verification reports from actual Go replay/test outputs."""
from pathlib import Path
from collections import Counter,defaultdict
import json,hashlib,re,importlib.util,csv,copy,subprocess
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).parent
# parents: phase1 -> final_completion -> reports -> project root.
def read(p):return json.loads(p.read_text())
def write(name,d):(OUT/name).write_text(json.dumps(d,indent=2)+'\n')
def doc(name,s):(OUT/name).write_text(s.strip()+'\n')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for x in iter(lambda:f.read(4194304),b''):h.update(x)
 return h.hexdigest()
def table(h,rr):return '| '+' | '.join(h)+' |\n|'+'|'.join(['---']*len(h))+'|\n'+'\n'.join('| '+' | '.join(map(str,r))+' |' for r in rr)+'\n'
def main():
 runs=[read(OUT/f'run{i}/currency_metrics.json') for i in [1,2]]
 def semantic(d):
  d=copy.deepcopy(d)
  for key in ['generated_utc','streaming_flags_path','daily_batch_flags_path','weekly_batch_flags_path']:d.pop(key,None)
  for mode in ['streaming','daily_batch','weekly_batch']:
   for key in ['runtime_seconds','throughput_rows_per_second']:d[mode].pop(key,None)
  return d
 assert semantic(runs[0])==semantic(runs[1]),'semantic replay mismatch'
 hashes={}
 for name in ['streaming_flags.csv','daily_batch_flags.csv','weekly_batch_flags.csv']:
  a,b=sha(OUT/'run1'/name),sha(OUT/'run2'/name);assert a==b;hashes[name]=a
 ledger=read(OUT/'protected_hashes_before.json');after={p:sha(ROOT/p) for p in ledger};assert ledger==after,'protected artifact changed'
 release={}
 for p in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=read(ROOT/p);assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;release[p]={'release_status':d['release_status'],'automated_actions_allowed':False}
 m=runs[0];assert m['rows_processed']==5078345 and m['timestamp_groups']==15018 and m['total_labeled_transactions']==5177
 assert m['graph_window_seconds']==86400 and m['underlying_detector_results_identical'] and not m['automated_actions_allowed']
 assert len({m[k]['candidate_count'] for k in ['streaming','daily_batch','weekly_batch']})==1
 go=[json.loads(s) for s in (OUT/'go_tests.jsonl').read_text().splitlines() if s.strip()];counts=Counter(r['Action'] for r in go if r.get('Test'));assert not counts['fail'];py=(OUT/'python_tests.txt').read_text();assert '\nOK\n' in py;pycount=int(re.search(r'Ran (\d+) tests',py).group(1));race=(OUT/'race_tests.txt').read_text();assert 'FAIL' not in race and race.count('ok  ')==4
 # Independent exact annotation joins are evaluation-only; no pattern label reaches a detector.
 spec=importlib.util.spec_from_file_location('patterns',ROOT/'ml/evaluate_pattern_recall.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);records=mod.load_patterns(ROOT/'HI-Small_Patterns.txt');matches=mod.join_exactly(ROOT/'HI-Small_Trans.csv',records)
 with (OUT/'run1/streaming_flags.csv').open() as f:flag_sources={int(r['SourceRowPosition']) for r in csv.DictReader(f)}
 joined=[]
 for r in records:
  assert len(matches[r['raw']])==1;source=matches[r['raw']][0];joined.append({'type':r['pattern'],'attempt':r['ring_id'],'source':source,'detected':source in flag_sources})
 assert len({r['source'] for r in joined})==len(joined)==3209
 coverage=[]
 for typ in sorted({r['type'] for r in joined}):
  rr=[r for r in joined if r['type']==typ];attempts=defaultdict(list)
  for r in rr:attempts[r['attempt']].append(r['detected'])
  coverage.append({'type':typ,'listed_positive_rows':len(rr),'detected_listed_rows':sum(r['detected'] for r in rr),'conditional_recall':sum(r['detected'] for r in rr)/len(rr),'attempts':len(attempts),'attempts_any_row_detected':sum(any(v) for v in attempts.values()),'attempts_all_listed_rows_detected':sum(all(v) for v in attempts.values())})
 write('pattern_coverage.json',{'exact_unique_joins':len(joined),'independent_validation':False,'type_specific_precision_unavailable_without_type_assigned_negative_population':True,'rows':coverage})
 resources={}
 for i in [1,2]:
  text=(OUT/f'run{i}/native_resources.txt').read_text();rss=int(re.search(r'(\d+)\s+maximum resident set size',text).group(1));wall=float(re.search(r'([\d.]+) real',text).group(1));resources[str(i)]={'peak_os_rss_bytes':rss,'full_process_wall_seconds':wall,'full_wall_rows_per_second':m['rows_processed']/wall,'scope':'native compiled batchsim process including raw loading, alignment, shared detector replay, 3 outputs/evaluators and hash verification; not live API latency'}
 evidence={'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'synopsis_path':'/Users/prasadhemadri99/Downloads/UPIShield_Synopsis.pdf','synopsis_sha256':sha(Path('/Users/prasadhemadri99/Downloads/UPIShield_Synopsis.pdf')),'rows':m['rows_processed'],'timestamp_groups':m['timestamp_groups'],'semantic_replay_metrics_identical':True,'byte_identical_flag_file_hashes':hashes,'protected_file_count':len(ledger),'protected_hashes_unchanged':True,'release_files':release,'go_test_cases':dict(counts),'python_tests_passed':pycount,'race_tests_passed_packages':4,'native_resources':resources,'binary_sha256':sha(Path('/tmp/upishield-core-phase1-batchsim-20261111')),'source_hashes':{p:sha(ROOT/p) for p in ['internal/graph/newgraph.go','internal/detectors/cycles.go','internal/detectors/rules.go','internal/batchsim/simulator.go','internal/batchsim/currency.go','internal/batchsim/currency_test.go','cmd/batchsim/main.go','cmd/replayer/main.go','internal/replayer/replayer.go','internal/replayer/replayer_test.go','internal/graph/currency_zero_state_test.go']},'failed_attempts_preserved':['failed_run_float_alignment/console.txt'],'intermediate_runs_not_final_evidence':['intermediate_run_before_edge_hardening/','pre_zero_reset_run1/','pre_zero_reset_run2/'],'production_deployment':False,'model_training':False,'github_push':False}
 write('verification_evidence.json',evidence)
 requirements=[
 ('R01','§4.2 M1','Time sorted replay and selectable 1–1000x','Implemented, prior tests + current regression','internal/replayer/replayer.go; internal/replayer/replayer_test.go','Existing cleaned replayer remains separate from the new currency adapter; rules now default to86400; see R02.'),
 ('R02','Objective1; §4.2 M2','24h graph with removal and updated amounts/peer counts','Verified in corrected raw-ledger mode','internal/graph/newgraph.go; internal/batchsim/currency.go; TestCurrencySixHourBoundaryAnd24HourExpiration','Cleaned rules now default to24h and expire before detection, but cannot recover currency provenance. Precomputed ML keeps its historical7d configuration; do not replace frozen feature semantics silently.'),
 ('R03','§4.2 M2–M3; Phase3 repair','Expire before detection; event ordering; same-time isolation; determinism','Verified','TestCurrencySameGroupCannotCreateFanIn; TestCurrencyFutureLabelAndReplayIndependence; two full matching runs','Offline adapter retains original ledger in memory. Live watermark policy is a separate existing component.'),
 ('R04','Phase3 integrity repair; raw multi-currency data','Currency-separated monetary state','Verified in raw-ledger mode','TestCurrencySeparationAndRecordedCredit; RunCurrency checks 5,078,345 aligned records','Legacy cleaned monetary summaries mixed units and are historical only. No FX conversion. Native 5000-unit thresholds are not economically calibrated across currencies.'),
 ('R05','Objective2; §4.2 M3','Fan-in ≥3 distinct senders within 6h','Verified','TestCurrencySixHourBoundaryAnd24HourExpiration; TestCurrencyDistinctPeersNotTransferCounts','Adds 6h sender degree while amounts/fan-out stay 24h. A lone signal remains a candidate precursor, not an automatic action.'),
 ('R06','Objective2; §4.3','Fan-out, pass-through, short holding and reason codes','Verified, established policy explicitly bounded','TestCurrencySynopsisFanPassAndHolding; TestCurrencyShortHoldBoundaryAndNegativePassThrough','Pass-through uses 0.80–1.20 with minimum5000 native units; short hold≤60min annotates an established candidate, not an independent enforcement trigger.'),
 ('R07','Objective2; §4.2 M3','Forwarding chains and cycles ≤5 hops, strictly increasing timestamps','Verified bounded implementation','TestCurrencyTemporalPositiveNegativeAndHopBounds; TestCurrencyCycleWindowBoundary; existing detector cap tests','2–5-hop cycles and 3–5-hop maximal chains. Branch16/work4096 can miss paths; FX bridges and self transfers excluded.'),
 ('R08','§4.3','Six-transfer worked example and 90-minute TTF','Verified','TestCurrencySynopsisFanPassAndHolding; TestCurrencyEndToEndModesAndRefuseOverwrite; TestSynopsisPassThroughUsesCurrentEdgeAndRoundsRatio','Legacy exact reason string remains tested; new mode adds explicit 6h/short-hold annotations.'),
 ('R09','§4.2 M4; §4.4','LightGBM, chronological evaluation, no IDs/labels as inputs','Implemented experimental; generalization unverified','reports/ml/phase4/PHASE4_REPORT.md; reports/ml/phase5/PHASE5_REPORT.md; reports/ml/phase6/PHASE6_REPORT.md','Frozen experimental historical P/R66.89/50.47%; non-ACH weakness persists. No training in this phase.'),
 ('R10','§4.2 M4','Shared train/serve feature path','Partial','experimental/phase3; Phase4 frozen schema; existing cmd/streamer parity tests','83/148-feature experimental model is not integrated into live 12-feature scorer. No silent model replacement authorized.'),
 ('R11','§4.4','Threshold chosen using money escaped plus false-alarm costs','Missing approved cost specification','Phase4 validation-F1 selection and historical precision policy','No agreed currency conversion or false-alert cost; cannot claim cost-based optimization. Saved thresholds preserved.'),
 ('R12','Objective3; §4.2 M5','Redis TTL store and risk API p99≤10ms','Previously measured; not remeasured here','reports/verification_20261103.md (Nov11 lookup p99 .183ms,10,000 successes,0 errors)','Redis hash vs serialized-value storage differs from literal synopsis implementation. Natural24h expiry untested. Current 4 Redis integration tests skip without endpoint.'),
 ('R13','§4.2 M6; §6.1','Identical streaming/daily/weekly detector/data comparison','Verified current corrected mode','run1/currency_metrics.json; run2/currency_metrics.json; byte-identical CSV evidence','This compares availability schedules, not proof that batch compute is slower. Prior M6 outputs preserved and not substituted.'),
 ('R14','Objective4; §4.4','TTF median/p90; precision/recall; flagged accounts','Verified with units/censoring definitions','streaming_vs_batch.md; run1/currency_metrics.json','TTF is conditional on accounts detected after first label; no universal within-seconds claim. Transaction precision does not prove account guilt.'),
 ('R15','Objective4; §4.4','Money before flag and suspicious-activity-to-detection','Verified simulated exposure proxies','streaming_vs_batch.md; simulated_exposure_proxy in currency metrics','Exact per-currency totals only; observed ledger flows, no intervention, prevented loss or recoverability claims.'),
 ('R16','§4.4; §6.1','AUPRC and recall per supplied pattern','Applicable evidence separated','pattern_coverage.json; frozen Phase4/5 AP reports','AUPRC not applied to this unranked binary comparison; exact 3209 pattern rows allow conditional recall, not independent generalization.'),
 ('R17','§6.1','≥5000eps and≤2GB laptop memory','Measured for current offline core process','native_resources.txt in two runs; verification_evidence.json','Full process throughput/RSS distinct from microbenchmark, serving and browser latency. No production SLA.'),
 ('R18','§2.1; §6.1','Within-seconds discovery; end-to-end p99≤1s; payment-time<100ms','Unverified or not achieved','Current TTF metrics; prior API/delivery timing excludes full detector/browser path','Model/data accuracy and long TTF prevent universal seconds claim. Full corrected-core→Redis→dashboard latency needs Phase2 verification.'),
 ('R19','§5; §6.2','SSE live dashboard and demo','Implemented and previously verified; corrected-core integration pending','cmd/api/static; reports/verification_20261103.md; teacher demo handout','Not launched or modified here; no new browser/Redis measurement claimed.'),
 ('R20','§5; §6.2','Compose, GitHub, reports/slides/UML and monitoring','Partial / historical deliverables present','docker-compose.yml; README.md; reports/final/','Compose untested; Prometheus/Grafana absent from Compose. Existing final report/deck need Phase2/3 reconciliation with current evidence; no push performed.'),
 ('R21','Current release constraints','Manual review only; no automated financial decisions or AI labels','Verified preserved','Four release-status JSON files and248 protected hashes','No review pilot, reviewer-label ingestion, model retraining, production deployment or push.'),
 ]
 write('requirements_traceability.json',[dict(zip(['id','synopsis_reference','requirement','status','evidence','limitation'],r)) for r in requirements])
 doc('requirements_audit.md','# Requirements traceability audit\n\nSource: `/Users/prasadhemadri99/Downloads/UPIShield_Synopsis.pdf`, SHA-256 '+evidence['synopsis_sha256']+'. The original WhatsApp temporary path is gone; this verified local copy was read with Poppler after the local pypdf import was unavailable. Synopsis printed page3 (PDF page5) was also rendered and inspected. `synopsis_extracted.txt` retains the requirements text. EDA/Phase1 and Phase2–6 reports were read before code changes.\n\nVerified means implemented and tested in the named path. Partial/missing/unverified statuses distinguish unavailable scope or evidence. Statuses do not automatically transfer to every historical command or the live API.\n\n'+table(['ID','Source','Requirement','Status','Evidence','Limitations'],requirements))
 modes=['streaming','daily_batch','weekly_batch'];summary=[]
 for mode in modes:
  d=m[mode];summary.append([mode,d['candidate_count'],d['flagged_transaction_count'],f"{d['transaction_precision']*100:.4f}%",f"{d['transaction_recall']*100:.4f}%",d['accounts_flagged'],d['time_to_flag_count'],d['time_to_flag_median_seconds'],d['time_to_flag_p90_seconds'],d['availability_delay_median_seconds'],d['availability_delay_p90_seconds']])
 moneytables=[]
 for field,title in [('labeled_money_moved_before_any_endpoint_flag_by_payment_currency','Labeled paid amount before either endpoint has an earlier available flag'),('all_money_moved_before_any_endpoint_flag_by_payment_currency','All paid amount before either endpoint has an earlier available flag'),('all_money_from_first_labeled_activity_until_eligible_flag_by_payment_currency','All paid amount from labeled activity until an eligible endpoint flag'),('labeled_money_from_first_labeled_activity_until_eligible_flag_by_payment_currency','Labeled paid amount from labeled activity until an eligible endpoint flag')]:
  currencies=sorted(set().union(*(m['simulated_exposure_proxy'][mode][field] for mode in modes)))
  moneytables.append('## '+title+'\n\n'+table(['Payment currency']+modes,[[c]+[m['simulated_exposure_proxy'][mode][field].get(c,'0.000000') for mode in modes] for c in currencies]))
 doc('streaming_vs_batch.md','# Corrected streaming / daily / weekly comparison\n\nAll5,078,345 rows,15,018 timestamp groups and5,177 laundering labels were retained; prevalence '+f"{5177/5078345*100:.4f}%"+'. One canonical 24h currency-aware causal detector stream feeds three availability policies. Every source row is aligned on original timestamp, both bank/account-derived IDs, exact paid micro-units and label. Original currency and credit/debit fields are required. No sorting of labels or future scores chooses flags.\n\n'+table(['Mode','Account-candidate records','Unique flagged transaction rows','Tx precision','Tx recall','Flagged accounts','TTF observed accounts','TTF median(s)','TTF p90(s)','Availability median(s)','Availability p90(s)'],summary)+f"\n{m['streaming']['accounts_with_labeled_transactions']} accounts participate in labeled rows. Only {m['streaming']['time_to_flag_count']} have an eligible flag; {m['streaming']['accounts_with_labeled_transactions']-m['streaming']['time_to_flag_count']} remain undetected/right-censored. TTF quantiles condition on detected accounts and are not all-account detection guarantees. Account IDs mean involvement in observed labeled transfers, not confirmed mule guilt. Candidate-record precision and unique transaction precision use different denominators; main table uses unique transactions. These full-dataset rule results are not held-out ML metrics.\n\n"+'''## Timing and exposure definitions

Streaming availability equals detection event time; daily availability is the next UTC00:00; weekly availability is the next Monday00:00. State continues across boundaries. Final partial days/weeks close at the next fixed boundary, not at the last record. Any availability after the observation end is a simulated schedule; no unobserved later transactions are invented.

TTF starts at the account's first labeled transfer timestamp. Only a flag with detection_timestamp≥first_label_timestamp is eligible. Measure availability_timestamp−first_label_timestamp. A pre-label detection is never credited merely because its batch availability was delayed. Availability delay separately means availability−detection.

Money escaped is a **simulated exposure proxy, not proven financial loss**. Transactions execute unchanged; no blocking, recovery or financial intervention is simulated. A flag can protect the next group only when available strictly before that group's timestamp. Each transaction amount is counted at most once per proxy, even if both endpoints are involved. Monetary maps use recorded paid currency and six-decimal arbitrary-precision integer totals, without summing currencies or inventing FX. Received-side monetary graph state uses recorded receiving currency/amount.

The first pair of proxies counts all/labeled paid flows while neither endpoint has an earlier available flag, including flags predating laundering labels. The onset pair counts all/labeled flows after at least one endpoint's first observed labeled activity and before either such endpoint has an eligible later detection available. This distinguishes generic prior flags from evidence tied to the observed labeled activity. Labels are used for evaluation attribution only, never to choose candidates. Exposure stops at the final observed transaction.

Batch candidates are derived causally at each historical event and revealed only at close. This is deliberately the same detector with delayed availability, not a different day-end graph or a claim of slower batch compute. No future rows are fed into earlier features. AUPRC is not used for unranked binary rule candidates; frozen-model AP remains historical Phase4/5 evidence.

'''+ '\n\n'.join(moneytables)+'\n\n## Reproducibility and runtime\n\nAll three flag files match byte-for-byte across two complete runs; semantic metrics match after excluding timestamps, paths and runtime fields. `verification_evidence.json` records hashes.\n\n'+table(['Run','Native full wall(s)','Full wall rows/s','Peak RSS(bytes)'],[[i,r['full_process_wall_seconds'],round(r['full_wall_rows_per_second'],2),r['peak_os_rss_bytes']] for i,r in resources.items()])+ '\nFull process timing includes raw load and replay/output/hash validation. Per-mode runtime fields share the same process and do not measure independently faster streaming compute. No API, Redis or browser latency was measured. This corrected study does not replace earlier immutable M6 outputs. It changes stale expiry, currency semantics, six-hour fan-in, two-hop cycle coverage and zero-amount handling, so older mixed-unit totals and detector counts are not directly comparable.')
 patterntable=table(['Type','Listed positive rows','Detected rows','Conditional recall','Attempts','Any listed row detected','All listed rows detected'],[[r['type'],r['listed_positive_rows'],r['detected_listed_rows'],f"{r['conditional_recall']*100:.2f}%",r['attempts'],r['attempts_any_row_detected'],r['attempts_all_listed_rows_detected']] for r in coverage])
 doc('pattern_detector_verification.md', '''# Pattern detector verification

The implementation reuses `SlidingGraph`, `ProjectAccountNode`, the established two-signal rule policy, and bounded temporal DFS. The adapter adds sparse currency-local account IDs, a six-hour fan-in view, recorded debit/credit amounts and explicit incomplete-side edges for FX. Legacy zero-valued optional fields retain old single-amount graph behavior. Rule-state sums use floating-point arithmetic from the existing graph; empty-side totals are explicitly reset to zero after expiration. Exact monetary exposure is computed separately with scaled arbitrary-precision integers. Threshold-adjacent floating-point effects remain a numerical limitation, not financial accounting precision. Existing frozen prediction parity tests pass; no feature exporter, training script, model, threshold, API or dashboard was edited.

| Detector | Verified semantics | Positive/negative/boundary evidence |
|---|---|---|
| Fan-in | ≥3 different senders in[t−6h,t), plus projected current row; reference counts remove a peer only after its last edge expires | `TestCurrencyDistinctPeersNotTransferCounts`, `TestCurrencySixHourBoundaryAnd24HourExpiration`, synopsis fixture |
| Fan-out | ≥3 different receivers in24h plus projected current row | distinct-peer negative and synopsis positive tests |
| Pass-through | currency-local out/in in[0.80,1.20], minimum incoming5000 native units | synopsis96%, low ratio/minimum negative, separate-currency/recorded-credit tests |
| Short hold | strictly prior credit within≤3600s; annotation on a gated candidate, not a financial action | exact3600/3601s boundary, HOLD45M synopsis |
| Chains | maximal3–5 hop same-currency paths, strictly increasing time, within24h | every supported hop count positive, six-hop truncation negative, wrong-flow/zero/FX/same-time negatives |
| Cycles | 2–5 hops, increasing timestamps,24h, returning to source | each supported hop positive, equal-time negative, cutoff inclusion/exclusion and currency-negative cases |
| Explanations | sorted unique codes; currency fields identify amount units separately from account-state currency | synopsis/CSV/schema tests; identical complete flag outputs |

Path extension allows max(0.01,2% of larger recorded amount) difference at the intermediate account. Cross-currency bridges are excluded from paths even though debit/credit state updates are retained; no FX relation is inferred. Self-transfers do not enter this detector state. The bounded search can miss paths behind branch/work caps. Matching a path is not proof of laundering.

The six-transfer example remains a positive deterministic test:60,000in,57,500out, PASSTHRU96%, HOLD45M, candidate on the last19,500 transfer and90-minute account TTF. Existing exact legacy reason-string tests remain intact; the new mode adds FANIN_3_6H and SHORT_HOLD_LE_60M.

## Known supplied-pattern coverage (development evidence only)

All3,209 supplied rows rejoin uniquely through all11 raw fields. They cover only part of5,177 positive labels. All supplied patterns are ACH. Per-type precision/AP is unavailable because the annotation contains positives only, without a type-assigned negative population. All modes have identical selection coverage; availability differs.

'''+patterntable+'\nNo unseen-pattern or independent real-world generalization is claimed. Random/bipartite/stack template classifiers were not added: the synopsis requires their recall to be reported, not a fabricated detector for every generator type. `pattern_coverage.json` retains exact counts.\n\nTemporal work counters:\n\n```json\n'+json.dumps(m['temporal_search_counters'],indent=2)+'\n```\n\nMaximum examined edges per transaction: '+str(m['maximum_edges_examined_per_transaction'])+' against4096. Branch-cap hits remain a documented recall limitation.')
 doc('test_results.md',f'''# Actual test and integrity results

- Full Go suite: {counts['pass']} test cases passed; {counts['skip']} skipped; {counts['fail']} failed. The skipped cases require live Redis and were not presented as passing integration tests. Raw log:`go_tests.jsonl`.
- Python ML/regression suite: {pycount} passed; no fitting was invoked. Review-workflow tests were excluded and the pilot was not run. Raw log:`python_tests.txt`.
- Race detector: graph, detectors, batchsim and replayer packages passed. Raw log:`race_tests.txt`.
- Two final complete replays:5,078,345 rows each; identical semantic metrics and all3 flag-file hashes. Both use the final compiled detector version.
- {len(ledger)} protected artifact/report/review-file hashes match the pre-change snapshot. All4 release files remain manual_review_only and automated_actions_allowed=false. ML weights, thresholds, feature tables, original datasets and unrelated reviewer files were not edited.
- Native RSS/full-process wall time measured for the compiled command, separately from replay-only fields. No Redis/API/browser measurement was performed in this phase.

## Failed and intermediate attempts

The initial full replay failed at source row674491 because a decimal166061714364.73 was compared after two different float-rounding paths. Exact scaled-decimal alignment fixed the check without adding a loose tolerance. Regression tests cover this amount and distinguish a one-cent change. The failed console/resource log and partial outputs remain in `failed_run_float_alignment/`; they are not accepted final results.

A completed intermediate run preceded final zero-amount exclusion and currency-rejection counter hardening. It remains under `intermediate_run_before_edge_hardening/` and is not used as either determinism run. Its stored creation-time output paths were retained unchanged when archived. Two additional pre-reset runs are archived under `pre_zero_reset_run1/` and `pre_zero_reset_run2/`. A new regression exposed a9.765625e-6 residual after the final large/small monetary edges expired; `rounded_expiration_before_fix.txt` preserves the failing test. Zero-count sides now reset their amounts exactly to zero. Final evidence comes only from run1/run2, built after that graph repair. The separately repaired rule replayer defaults to24h and expires before detection; precomputed ML configuration is preserved.

The optional local pypdf module was unavailable; installed Poppler successfully extracted/rendered the actual synopsis. No missing-source assumption or substituted planning PDF was used.

This is engineering verification, not an accuracy promotion: current rule recall and precision remain poor, and the existing independent-data/model limitations are not solved by passing tests.
''')
 doc('reproduction_commands.md', '''# Reproduction (no training or deployment)

1. Open Terminal and enter the project directory:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
```

2. Run regressions and compile the existing simulator with the raw-ledger adapter:

```bash
GOCACHE=/tmp/upisheild-go-cache go test -count=1 ./...
GOCACHE=/tmp/upisheild-go-cache go test -race -count=1 ./internal/graph ./internal/detectors ./internal/batchsim
go build -o /tmp/upishield-core-phase1-batchsim-20261111 ./cmd/batchsim
```

3. Choose a **new output directory**, then replay. Existing flag/metrics paths are refused:

```bash
mkdir -p reports/final_completion/phase1/reproduction_new
/usr/bin/time -l -o reports/final_completion/phase1/reproduction_new/native_resources.txt \
  /tmp/upishield-core-phase1-batchsim-20261111 \
  -mapping event_time/ordered_transactions.csv \
  -raw-input HI-Small_Trans.csv \
  -out-dir reports/final_completion/phase1/reproduction_new \
  -graph-window-seconds 86400
```

The original raw CSV and existing ordered mapping must be supplied locally; neither is regenerated. Currency mode rejects row misalignment, duplicate source positions, unsorted input, invalid labels/money and unsupported graph windows. Flags preserve original10 columns plus PaymentCurrency,AmountReceived,ReceivingCurrency,AccountStateCurrency. Amount is the recorded paid amount; account-state currency identifies the local graph, not an FX-converted amount. These are manual-review candidates only.

4. Read `currency_metrics.json` in that new directory. Compare per-currency maps; never add all currencies into a rupee total. Do not confuse process runtime, availability delay and laundering-onset time-to-flag.

5. To regenerate these reports after the two official runs and test logs exist:

```bash
venv/bin/python reports/final_completion/phase1/build_reports.py
```

The script verifies the preserved artifact hashes, two complete runs, exact pattern joins, test logs and release policy before writing reports. It trains nothing. Large CSV evidence directories are ignored locally; the JSON summaries, source and report evidence can be reviewed without raw datasets or weights. No Git commit/push was performed.
''')
 doc('remaining_gaps_phase2.md','''# Remaining gaps for Final Completion Phase2

1. Integrate the verified currency-aware24h adapter into a controlled live replay→API→SSE demo without changing frozen-model inputs. The cleaned rule replayer now defaults to24h and expires before detection, but its monetary state is not currency-qualified. Precomputed ML retains its historical7d configuration. Label the cleaned currency limitation; do not call it the repaired currency-aware live pipeline.
2. Decide a versioned train/serve contract for the frozen83/148-feature experimental scorer versus the existing12-feature live scorer. Phase1 did not replace either model or claim experimental-model live deployment. No retraining or threshold replacement is authorized by this report.
3. Keep the rule engine's low precision/recall and long TTF visible. It passes functional fixtures but does not satisfy universal seconds-to-detect, production fraud accuracy or independent pattern-generalization claims.
4. Obtain complete scenario/type provenance and a genuinely untouched compatible labeled ledger, especially non-ACH structured patterns. This remains a data requirement, not a reason to use AI judgments as labels.
5. Define native-currency minimum-volume policy and real false-alert costs before any cost-based model threshold claim. No common monetary total or financial loss can be inferred without authorized conversion/cost data.
6. Measure corrected full-path detector→store→lookup→SSE/browser p50/p95/p99 on an unrestricted local setup. Preserve prior lookup p99.183ms as prior evidence, not a new measurement. Natural24h Redis expiration and Compose remain untested; do not wait24h as part of this phase.
7. Reconcile root README/report/presentation/teacher demo with the current corrected comparison. Prior M6 outputs are archived and contain different rules/window semantics and mixed-currency amounts; do not relabel them as this run.
8. Decide whether Prometheus/Grafana are required for academic scope; Compose currently contains Redis/API only. Redpanda is an optional synopsis upgrade, not a core blocker.
9. Keep branch/workspace review and any GitHub push as a separate authorized action. Five untracked review-workflow files remain untouched. Do not publish raw ledgers, models or unrelated review data.

Core detection and comparison now have evidence-backed status. These gaps are explicitly pending; this phase does not assert the complete synopsis or production readiness.
''')
 doc('README.md','# Final Completion — Phase1\n\n**Core detector and three-mode comparison verified; whole-project completion is not claimed.**\n\n'+table(['Mode','Candidate records','Transaction precision','Transaction recall','TTF median / p90(s)'],[[mode,m[mode]['candidate_count'],f"{m[mode]['transaction_precision']*100:.4f}%",f"{m[mode]['transaction_recall']*100:.4f}%",str(m[mode]['time_to_flag_median_seconds'])+' / '+str(m[mode]['time_to_flag_p90_seconds'])] for mode in modes])+ '\n248 protected hashes unchanged;4 releases manual_review_only; no retraining, deployment or push.\n\n'+ '\n'.join('- ['+name+']('+name+')' for name in ['requirements_audit.md','pattern_detector_verification.md','streaming_vs_batch.md','test_results.md','reproduction_commands.md','remaining_gaps_phase2.md','verification_evidence.json'])+'\n\nUse run1/run2 for final evidence only. Failed/intermediate attempts are preserved and identified. Exposure is a per-currency simulation proxy, not proven loss.')
 print(json.dumps({'go_tests':dict(counts),'python_tests':pycount,'protected':len(ledger),'flag_hashes_identical':hashes,'resources':resources,'patterns':coverage},indent=2))
if __name__=='__main__':main()
