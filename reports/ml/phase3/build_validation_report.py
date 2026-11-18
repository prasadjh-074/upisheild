"""Read-only joins and Phase 3 documentation; never fits or scores a model."""
from pathlib import Path
import csv,json,hashlib,math,statistics,re
from decimal import Decimal
from collections import Counter
from itertools import zip_longest
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(str(v) for v in row)+' |' for row in rows])
def main():
 manifests=[json.loads((OUT/name/'manifest.json').read_text()) for name in ['generated_sample','determinism_run','validated_run']]
 assert all(m['status']=='complete' and m['summary']['rows_processed']==5078345 and m['summary']['timestamp_groups']==15018 for m in manifests)
 assert len({m['feature_sha256'] for m in manifests})==1
 assert len({m['summary']['schema_sha256'] for m in manifests})==1
 for name,m in zip(['generated_sample','determinism_run','validated_run'],manifests):assert sha(OUT/name/'features.csv')==m['feature_sha256']
 schema=json.loads((OUT/'generated_sample/schema.json').read_text());features=schema['feature_columns'];metadata=schema['excluded_metadata_columns'];assert len(features)==83 and len(set(features))==83
 with (OUT/'generated_sample/features.csv').open() as f:
  reader=csv.DictReader(f);assert reader.fieldnames==metadata+features;sample=list(reader)
 for row in sample:
  for key in features[3:]:
   if row[key]!='':assert math.isfinite(float(row[key])),(key,row[key])
 samples={int(row['EventTimePosition']):row for row in sample};assert len(samples)==len(sample)==526
 # Reconstruct exact sparse-tail raw-pattern trace. Target labels never enter features.
 patterns={};attempt=0;kind=None
 with (ROOT/'HI-Small_Patterns.txt').open() as f:
  for line in f:
   if line.startswith('BEGIN LAUNDERING ATTEMPT'):
    attempt+=1;kind=line.split(' - ',1)[1].split(':',1)[0].strip()
   elif line.startswith('2022/') and line[:10]>='2022/09/11':
    key=tuple(next(csv.reader([line])));assert key not in patterns;patterns[key]=(attempt,kind)
 trace={};raw_tail_count=0;raw_tail_pos=0
 with (ROOT/'HI-Small_Trans.csv').open() as f:
  reader=csv.reader(f);next(reader)
  for src,row in enumerate(reader):
   if row[0]>='2022/09/11':raw_tail_count+=1;raw_tail_pos+=int(row[10])
   if tuple(row) in patterns:
    attempt,kind=patterns[tuple(row)];assert int(row[10])==1;trace[src]={'SourceRowPosition':src,'TimestampRaw':row[0],'AttemptID':attempt,'PatternType':kind,'PaymentCurrency':row[8],'ReceivingCurrency':row[6],'Is_Laundering':1}
 assert len(trace)==len(patterns)==raw_tail_pos==655 and raw_tail_count==1108
 comparison=[];trace_mapped=0
 with (ROOT/'event_time/ordered_transactions.csv').open() as mf,(ROOT/'event_time/ml_features.csv').open() as vf:
  maps=csv.DictReader(mf);v1=csv.DictReader(vf)
  for pos,pair in enumerate(zip_longest(maps,v1)):
   m,old=pair;assert m is not None and old is not None
   src=int(m['SourceRowPosition'])
   if src in trace:
    trace[src].update({'EventTimePosition':pos,'Timestamp':m['Timestamp'],'FromID':m['FromID'],'ToID':m['ToID']});trace_mapped+=1
   if pos not in samples:continue
   new=samples[pos]
   for key in metadata:assert new[key]==m[key],(pos,key,new[key],m[key])
   assert old['Timestamp']==new['Timestamp'] and old['Is_Laundering']==new['Is_Laundering']
   comparison.append({'EventTimePosition':pos,'SourceRowPosition':src,'Timestamp':m['Timestamp'],'PaymentCurrency':new['PaymentCurrency'],'ReceivingCurrency':new['ReceivingCurrency'],'v1_Sender_InAmt_7d_pooled_paid':old['Sender_InAmt24h'],'phase3_Sender_InAmt_24h_payment_currency_received':new['Sender_InAmountInCurrency_86400s'],'v1_Sender_OutAmt_7d_pooled_paid':old['Sender_OutAmt24h'],'phase3_Sender_OutAmt_24h_payment_currency_paid':new['Sender_OutAmountInCurrency_86400s'],'v1_Receiver_InAmt_7d_pooled_paid':old['Receiver_InAmt24h'],'phase3_Receiver_InAmt_24h_receiving_currency_received':new['Receiver_InAmountInCurrency_86400s'],'v1_Sender_InTransferCount_7d':old['Sender_InDeg'],'phase3_Sender_InPeerCount_24h':new['Sender_InPeers_86400s']})
 assert len(comparison)==526 and trace_mapped==655 and pos+1==5078345
 for name,rows in [('before_after_comparison.csv',comparison),('late_pattern_trace.csv',sorted(trace.values(),key=lambda r:int(r['EventTimePosition'])))]:
  with (OUT/name).open('w') as f:
   writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
 development=[r for r in sample if int(r['EventTimePosition'])<4062781]
 profile={}
 for key in features[3:]:
  vals=[float(r[key]) for r in development if r[key]!=''];profile[key]={'observed':len(vals),'missing':len(development)-len(vals),'distinct_observed':len(set(vals)),'min':min(vals) if vals else None,'median':statistics.median(vals) if vals else None,'max':max(vals) if vals else None}
 changes={}
 for name,a,b in [('sender_in','v1_Sender_InAmt_7d_pooled_paid','phase3_Sender_InAmt_24h_payment_currency_received'),('sender_out','v1_Sender_OutAmt_7d_pooled_paid','phase3_Sender_OutAmt_24h_payment_currency_paid'),('receiver_in','v1_Receiver_InAmt_7d_pooled_paid','phase3_Receiver_InAmt_24h_receiving_currency_received')]:changes[name]=sum(Decimal(r[a])!=Decimal(r[b]) for r in comparison)
 protected=json.loads((OUT/'protected_hashes_before.json').read_text());after={p:sha(ROOT/p) for p in protected};assert protected==after
 releases={}
 for p in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=json.loads((ROOT/p).read_text());assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;releases[p]=d['release_status']
 go=(OUT/'go_suite_results.txt').read_text();assert 'FAIL' not in go and 'ok  ' in go
 python={}
 for p in OUT.glob('python*_results.txt'):
  s=p.read_text();assert s.rstrip().endswith('OK'),p;python[p.name]=int(re.search(r'Ran (\d+) tests?',s).group(1))
 assert sum(python.values())==48
 evidence={'status':'pipeline_repair_validated_no_training','feature_count':len(features),'sample_rows':len(sample),'sample_development_rows':len(development),'features_deterministic_three_full_replays':True,'feature_sha256':manifests[0]['feature_sha256'],'schema_sha256':manifests[0]['summary']['schema_sha256'],'runtime_seconds':[m['runtime_seconds'] for m in manifests],'all_rows_processed_each_run':5078345,'labels_preserved':True,'full_training_table_materialized':False,'before_after_numeric_discrepancy_counts':changes,'comparison_scope':'changes combine expiry/window/currency/received-vs-paid/count-vs-peer semantics; not a single-factor ablation or comparable money delta','development_sample_profile':profile,'late_pattern_trace_unique_positive_rows':655,'late_total_rows':1108,'late_pattern_type_counts':dict(Counter(r['PatternType'] for r in trace.values())),'python_tests':python,'go_passed_tests':len(re.findall(r'^--- PASS:',go,re.M)),'go_skipped_tests':re.findall(r'^--- SKIP: (.+)$',go,re.M),'release_status':releases,'protected_hashes_unchanged':True,'protected_hashes_after':after,'new_model_training_performed':False,'source_files':{str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'experimental/phase3').rglob('*.go'))}}
 (OUT/'validation_evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');(OUT/'corrected_feature_schema.json').write_text(json.dumps(schema,indent=2)+'\n')
 counts=manifests[0]['population_counts'];poprows=[[k,v['Rows'],v['Positives'],f"{100*v['Positives']/v['Rows']:.5f}%"] for k,v in counts.items()]
 (OUT/'temporal_evaluation_design.md').write_text('''# Temporal evaluation design

All 5,078,345 rows and 5,177 benchmark labels remain in the evaluation population. Reuse the original contiguous train/validation/test positions and keep timestamp groups intact. The new CLI checks the split manifest for complete coverage, equal-time boundaries and unchanged class counts before writing features. Historical test is already examined diagnostic evidence, not fresh confirmation.

'''+table(['Population','Rows','Positive labels','Prevalence'],poprows)+'''

The pooled historical test is the headline population. Additionally report its ordinary-period and sparse-tail subpopulations separately with sample counts, prevalence, PR-AUC and operating-point confusion matrices when a future model is trained. Do not drop either segment or select a cutoff to optimize scores. The September 11 UTC scenario boundary is fixed from prior investigation.

`late_pattern_trace.csv` provides exact 11-field raw joins for all 655 tail positives, original source/event positions and supplied attempt IDs/types. Every row maps uniquely. This establishes membership in supplied patterns; it does not establish the original generator horizon or insertion algorithm. Original generator configuration/seed remains unavailable. A normal-activity horizon ending before some attempts is a hypothesis.

Capacity reporting must state its unit: transactions or connected cases, per full split or per UTC day. Whole-day top-K rankings are retrospective day-close triage and cannot justify causal live time-to-flag claims. Sparse, high-prevalence tail days disproportionately affect fixed daily quotas: show segment-specific totals and a random-within-day expectation as context, keep the full population, and do not advertise quota changes as improved model generalization. Any live admission policy must be fixed on validation and evaluated in chronological order without future daily scores.

Do not use existing historical test/late-tail label patterns to choose new features or thresholds. Any future learned preprocessing fits train only; feature/threshold choices use validation only. Fresh independent confirmation requires later labels or a compatible independent dataset. AI reviewer outputs are not labels.
''')
 (OUT/'corrected_feature_schema.md').write_text(f'''# Corrected recorded-ledger schema

Version `{schema['version']}`; contract SHA-256 `{evidence['schema_sha256']}`. Exact ordered 83 feature names, metadata exclusions, scale and policy appear in `corrected_feature_schema.json`. The CSV has six trace/target columns plus 83 features. The version, ordered names and contract hash are checked by `ValidateContract`; legacy/v3 schemas and reordered fields are rejected in tests. This schema cannot be passed to existing 12-feature models.

Prediction occurs after a ledger transaction is observed. Current paid/received amounts, their currencies and payment format are available at that boundary. **Payment-initiation/pre-settlement scoring is not supported**: it would require excluding unavailable received-side attributes and a separately versioned contract.

Both windows are exact `[t-W,t)` for W=3,600 and 86,400 seconds. Expire before group; all equal-time rows read pre-group state; then ingest the whole group. Stable ordering uses the existing `internal/eventtime.SortTransactions` timestamp/source-row sorter.

Sender monetary features query the current payment currency; receiver monetary features query the current receiving currency. Outgoing updates use Amount Paid/Payment Currency; incoming updates use Amount Received/Receiving Currency. Counts/peer topology may span currencies, while monetary sums, means, pass ratios and amount deviations never do. Raw currency strings are retained, including unseen values; internal enum/ID magnitudes are not features.

Amounts use checked int64 arithmetic at 1,000,000 units per currency unit, preserve six fractional digits exactly in sums/CSV, and fail on overflow, negative/nonfinite values, scientific notation or unsupported nonzero precision. All supplied raw amounts passed. Means, ratios and logs are derived floating-point quantities. No FX conversion or cross-currency value comparison is performed.

| Family | Definition |
| --- | --- |
| Current context | Payment/receiving currency, payment format, log1p paid/received values in their named currencies |
| Counts/velocity | Prior incoming/outgoing event counts per endpoint and window |
| Unique peers | Reference-counted distinct counterparties per endpoint/window, distinct from transaction counts |
| Recency | Time since latest active-window inbound/outbound; missing if no such history |
| Currency money | Prior in/out amount sums and means in the endpoint's query currency |
| Pass-through/count ratios | Out/in money ratio in the same currency, and out/in event-count ratio; missing at zero denominator |
| Missing/history flags | HasPriorIn/Out counts activity; NoInboundInCurrency means zero inbound amount, including zero-value history |
| Fan-in/out | At least three distinct historical peers; descriptive flags, not automatic decisions |
| Pair | Directed prior pair count, recency and history indicator per window |
| Rapid forwarding proxy | Same-currency prior inbound amount >0, latest inbound within 3,600 seconds, current paid amount >0 and <= window inbound amount; not a balance or proven path of funds |
| Amount deviation | log1p(current paid) minus log1p(sender prior outgoing mean in payment currency); missing without that currency's outgoing history |

Legacy monetary inventory: `TxAmount` was a paid native amount without its currency feature; the four sender/receiver InAmt/OutAmt fields pooled nominal amounts, and Sender_PassRatio divided those pooled sums. The repaired monetary families above carry explicit units, use received values for inflows and paid values for outflows, and make zero-denominator ratios missing. Old Rule_Hit and production cycle/chain flow-conservation outputs are not reused because those paths do not carry currency identity. Production detectors are unchanged; new fan flags use peer counts only.\n\nMissing numeric values are empty CSV fields, accompanied by applicable history/zero-denominator flags. Never interpret missing as an extreme duration. Future training must fit any imputation/scaling/category vocabulary on training only. No learned medians, target encodings or normalizers were fitted in this phase.
''')
 (OUT/'before_after_comparison.md').write_text(f'''# Before/after feature comparison

The representative sample contains {len(sample)} rows: every 10,000th original source row plus the first event each UTC day. Selection never reads labels. Every one of the 5,078,345 transactions updates state, including rows not retained. All sampled source/event positions, IDs, timestamps and labels match the saved v1 mapping; the comparison joins to the original v1 features.

`before_after_comparison.csv` preserves v1 and phase3 amounts with explicit currency/window names. Numerically changed rows: sender inbound {changes['sender_in']}, sender outbound {changes['sender_out']}, receiver inbound {changes['receiver_in']} out of {len(sample)}. These are numeric discrepancies, not economically comparable FX deltas. The comparison changes window (7d→24h), expiration timing, unit handling, received-vs-paid inflows, monetary serialization precision and count/peer semantics together. It is not a single-cause ablation and does not prove that expiration explains poor ML performance.

An isolated stale-state regression is preserved in Phase 2's real legacy/v3 fixture: inbound 10 at t=100 with W=86,400 is stale in legacy at t=86,501, while corrected expiry yields 0. Phase3 independently tests 1h and 24h boundaries and a brute-force strict-history reference. At t=100+W the old edge is included; at t=101+W it is excluded.

Development-only sample profiles are in `validation_evidence.json` ({len(development)} rows before the fixed validation end). Sender 24h currency-specific inbound amount has {profile['Sender_InAmountInCurrency_86400s']['distinct_observed']} observed values. The rolling currency amount-deviation feature is available for {profile['Sender_LogPaidVsPriorCurrencyMean_86400s']['observed']} rows with {profile['Sender_LogPaidVsPriorCurrencyMean_86400s']['distinct_observed']} distinct values; the directed-pair count has {profile['PairPriorCount_86400s']['distinct_observed']} distinct values, and the rapid-forwarding flag takes both 0 and 1. These establish nonconstant, available historical information, not predictive value. Actual predictive improvement remains untested because no model was trained. Multi-currency behavior is confirmed by both cross-currency test fixtures and Phase 2's 8,474 development nodes with multiple currencies.
''')
 (OUT/'reproduce.md').write_text('''# Reproduce Phase 3

Run from the project directory. Existing output directories are refused. Use a new suffix for reruns.

```sh
cd /Users/prasadhemadri99/Desktop/upisheild
go test -count=1 -v ./experimental/phase3/...
go test -count=1 -v ./...
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s ml -p 'test_*.py' -v

go run ./experimental/phase3/cmd \\
  -input HI-Small_Trans.csv \\
  -split-manifest event_time/split_manifest.json \\
  -out-dir reports/ml/phase3/sample_new_run \\
  -sample-every 10000
```

The input is the immutable original eleven-column source, not the currency-free cleaned CSV. The generator sorts by event time/source position and processes all rows. Sampling controls retained outputs only, never the historical state. Output is committed atomically from a partial CSV only after successful completion and an unchanged source hash. An interrupted run is marked INCOMPLETE; partial outputs are never training-ready.

For an eventual full feature table (not produced in this phase), use a fresh ignored directory and `-sample-every 1`:

```sh
go run ./experimental/phase3/cmd \\
  -input HI-Small_Trans.csv \\
  -split-manifest event_time/split_manifest.json \\
  -out-dir reports/ml/phase3/full_features_new_run \\
  -sample-every 1
```

This generates features only; it does not fit a model. Full tables can be large and must not be staged in Git. All generated sampled tables in this phase are small evidence artifacts, not a substitute for the complete training population. `build_validation_report.py` reproduces the joins, schema copy and reports from the three recorded replay outputs and immutable source artifacts.
''')
 (OUT/'training_readiness.md').write_text('''# Training readiness

**Pipeline repair accepted; no model training performed.** The experimental recorded-ledger generator has verified expiry, stable ordering, group isolation, currency separation, future/label invariance and deterministic output. Existing application code is unchanged. The full input was processed three times; small retained samples match byte-for-byte. All ground-truth rows and class counts remain intact.

Before actual fitting: materialize a fresh complete table with sample-every=1; validate schema/hash/completion marker, exact row count, source identity, fixed split boundaries and label counts. The current 526-row sample must never be used as the full training population. Fit imputation, scaling and categorical vocabulary only on training. Model consumers must enforce the new schema; existing 12-feature scorers cannot consume it. Prespecify the small development-only comparison and independent confirmation plan.

Limits: offline sorting retains the full input in memory; memory/RSS and live throughput are not measured here. Monetary arithmetic is limited to checked signed int64 micro-units and fails closed on unsupported precision/overflow. The source has no timezone annotation; UTC remains the project conversion convention. Received-side fields require an observed recorded transaction, not initiation-time availability. Rapid forwarding is a proxy, not proof of conserved flow or balance. No measured improvement in precision, recall or PR-AUC is claimed. Original generator horizon/seed remains unknown, and the historical test is not independent confirmation.

All four releases remain manual_review_only with automatic actions false. No reviewer outcomes entered features or labels, no pilot ran, no saved threshold/model was changed, and no deployment or GitHub push occurred.
''')
 skips=evidence['go_skipped_tests']; (OUT/'regression_test_results.md').write_text('# Regression and existing test evidence\n\n'+f"Go test suite: {evidence['go_passed_tests']} passed tests; skipped integration checks: {skips}. Redis-dependent skips are existing environment requirements, not passed integration results. The eight new regression tests all passed. Full output is in `go_suite_results.txt` and `new_regression_tests.txt`.\n\n"+table(['Python suite','Passed tests'],python.items())+f"\n\nTotal Python tests: {sum(python.values())}; all reported OK. No review pilot or model training was invoked; review-workflow unit tests use synthetic fixtures only.\n\nThe CLI also refused an existing output directory as intended; see `overwrite_guard_evidence.txt`.\n\nCovered: 1h/24h expiration, inclusive lower/exclusive upper boundaries, same-time isolation, raw bank/account identity, exact settlement currencies, self/cross-currency transfers, unseen currencies, zero denominators, fixed-point precision/overflow, chronological sorting, schema swapping, deterministic/future/label invariance, duplicate row rejection, split class-count/group guards and independent brute-force historical reference.\n")
 (OUT/'feature_pipeline_repair_report.md').write_text(f'''# UPIShield Phase 3 feature pipeline repair

Branch: `experiment/ml-phase3-repair-20261111`. Result: **experimental recorded-ledger pipeline validated; no training**.

The v3 lifecycle can safely replace v1's flawed timing in this isolated pipeline: advance expiration before each timestamp group, derive features, then ingest that group. The existing v3 sorter is reused. Currency-free production graph state cannot support the repaired monetary contract, so a separate checked fixed-point state was implemented under `experimental/phase3/`; production applications and historical implementations remain untouched.

Three full replays each processed **5,078,345 transactions / 15,018 timestamp groups**. Each retained **526 label-independent sample rows** from fully updated state. All outputs are byte-identical: `{evidence['feature_sha256']}`. Full replay runtimes: {evidence['runtime_seconds']} seconds. These are offline generation runtimes, not live serving performance. Fixed source/split counts are shown in `temporal_evaluation_design.md`.

The 83-feature schema binds explicit 1h/24h windows, prior counts/peers/recency, repeated pairs, currency-specific sums/means/ratios, payment context, fan-in/out, and a documented rapid-forwarding proxy. Inflows use received currency/amount; outflows use paid currency/amount. No FX equivalence is assumed. Exact schema and limitations are in `corrected_feature_schema.md` and JSON.

All 655 sparse-tail positive rows join uniquely to supplied laundering-pattern records; detailed IDs/types/source positions are retained in `late_pattern_trace.csv`. They remain in all population counts. Scenario boundaries are documented without inventing unavailable generator metadata. Daily quota effects are explicitly separated from live detection and model improvement.

Before/after values for 526 actual rows are in `before_after_comparison.csv`; changes combine multiple known semantic repairs and are not an isolated model ablation. New feature availability/variation is described using the development sample only. Predictive usefulness is untested.

Verification: {evidence['go_passed_tests']} passing Go tests, {sum(python.values())} passing Python tests, and deterministic three-replay hashes. Existing Redis integration skips are named in `regression_test_results.md`. All {len(protected)} protected hashes match; all four release documents remain manual-review-only. No model, threshold, original dataset, application logic or review workflow was modified. No full feature table or model weight was committed.

Required deliverables: `corrected_feature_schema.json`, `before_after_comparison.md`/CSV, `temporal_evaluation_design.md`, `regression_test_results.md`, `reproduce.md`, `training_readiness.md`, and `validation_evidence.json`. The pipeline is prepared for a separate training phase subject to full-table materialization and training-only preprocessing. Nothing in this phase authorizes training/deployment or indicates improved ML metrics.
''')
 print(json.dumps({'sample_rows':len(sample),'features':len(features),'changed_numeric_values':changes,'go_passed':evidence['go_passed_tests'],'python_passed':sum(python.values()),'skipped':skips,'protected_hashes_unchanged':True},indent=2))
if __name__=='__main__':main()
