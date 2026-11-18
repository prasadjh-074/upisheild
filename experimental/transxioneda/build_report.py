"""Assemble the research report from measured EDA only; no data/model mutations."""
from pathlib import Path
import json,sys
R=Path(__file__).resolve().parents[2];O=R/'reports/ml/transxion_eda_20261116'
def read(p):return json.loads((O/p).read_text())
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(str(x).replace('|','/').replace('\n',' ') for x in row)+' |' for row in rows])
def fmt(x):
 if isinstance(x,int):return f'{x:,}'
 if isinstance(x,float):return f'{x:,.5g}'
 return str(x)
def main():
 s=read('summary.json');src=read('download_manifest.json');compat=read('schema_compatibility.json');art=read('shortcut_diagnostics.json');extra=read('focused_artifact_diagnostics.json');figs=read('figure_manifest.json')
 columnrows=[]
 for r in s['raw_column_quality']:
  dtype='binary Int8 target' if r['column']=='Is Laundering' else 'Float64, native currency units' if r['column'].startswith('Amount ') else 'parsed naive datetime' if r['column']=='Timestamp' else 'categorical identifier' if 'Account' in r['column'] or 'Bank' in r['column'] else 'categorical string'
  columnrows.append([r['column'],dtype,r['unique'],r['nulls'],r['blank_strings']])
 byformat=table(['Payment format','Transactions','Positive labels','Prevalence'],[[r['Payment Format'],fmt(r['transactions']),fmt(r['positives']),f"{100*r['prevalence']:.4f}%"] for r in s['format']])
 bycur=table(['Payment currency','Transactions','Positive labels','Prevalence'],[[r['Payment Currency'],fmt(r['transactions']),fmt(r['positives']),f"{100*r['prevalence']:.4f}%"] for r in s['paid_currency']])
 cny=[r for r in s['amount_statistics'] if r['side']=='paid' and r['currency']=='CNY'];amounttable=table(['CNY paid amount','Benign label','Laundering label'],[[k,fmt(cny[0][k]),fmt(cny[1][k])] for k in ['n','mean','median','std_population','min','q25','q75','q95','q99','max','skewness','iqr_outliers']])
 dims=table(['Observation','Measured value'],[['Transaction rows',fmt(s['rows'])],['Raw columns',s['columns']],['Benign labels',fmt(s['negatives'])],['Laundering labels',fmt(s['positives'])],['Positive fraction',f"{s['positive_percent']:.6f}%"],['Benign-to-positive ratio',f"{s['negative_to_positive_ratio']:.2f}:1"],['Distinct bank-account keys',fmt(s['unique_bank_account_keys'])],['Timestamp groups',fmt(s['timestamp_groups'])],['Recorded time span',s['first_timestamp']+' to '+s['last_timestamp']]])
 phases=table(['Descriptive event-time segment','Rows','Positives','Prevalence','Recorded first / last time'],[[r['segment'],fmt(r['rows']),fmt(r['positives']),f"{r['prevalence']*100:.4f}%",r['first_timestamp']+' / '+r['last_timestamp']] for r in s['descriptive_time_segments']])
 history=table(['Population / unit','N','No prior sender activity','No same-currency inbound24h','Prior pair seen24h'],[[r['unit'],fmt(r['n']),f"{r['no_prior_sender_activity']:,} ({100*r['no_prior_sender_activity']/r['n']:.2f}%)",f"{r['no_prior_currency_inbound24h']:,} ({100*r['no_prior_currency_inbound24h']/r['n']:.2f}%)",f"{r['prior_pair_seen24h']:,} ({100*r['prior_pair_seen24h']/r['n']:.2f}%)"] for r in s['history_coverage']])
 pp=table(['Categorical field','Rows outside frozen literal vocabulary','Fraction','New literal values'],[[r['feature'],fmt(r['rows_with_unseen_literal_category']),f"{100*r['fraction_unseen']:.2f}%",', '.join(r['unseen_literal_categories'])] for r in compat['categorical_compatibility']])
 kinds=table(['Endpoint','Profile kind','Transaction rows','Positive labels','Prevalence'],[[r['side'],r['profile_kind'],fmt(r['transactions']),fmt(r['positive_labels']),f"{100*r['prevalence']:.4f}%"] for r in extra['endpoint_profile_kind']])
 diagnostics=table(['Condition','Benign class fraction','Positive class fraction'],[[name,f"{100*next(r['class_fraction'] for r in art['rows'] if r['condition']==name and r['label']==0):.4f}%",f"{100*next(r['class_fraction'] for r in art['rows'] if r['condition']==name and r['label']==1):.4f}%"] for name in ['payment_currency_CNY','same_currency_paid_equals_received','source_second_equals_zero','paid_whole_native_unit']])
 figlinks='\n\n'.join(f"![{r['caption']}](eda_figures/{r['file']})\n\n{r['caption']}" for r in figs)
 findings=[
 ('The released files are internally readable and consistent',f"Both CSV parsers agree on {s['rows']:,} rows/{s['positives']:,} positive labels; transaction bytes match the publisher's Git-LFS SHA. Missing values, invalid numeric fields and exact duplicate excess are zero. This validates file integrity, not real-world label correctness."),
 ('Payment-format coverage is broader than the examined IBM patterns','Positive counts are Mobile1419, Card1245, Cash1050 and Transfer927. Format prevalences are close (0.138–0.158%). This supports a cross-format research study; actual model performance is unmeasured.'),
 ('Positive-currency coverage is narrow','All4641 positives use CNY on both sides and none is cross-currency. Seven other paid currencies have only benign labels. Multi-currency laundering generalization remains unsupported.'),
 ('Equal paid/received amounts are a potential generation shortcut','100% of positives have same-currency equal amounts versus8.397% of benign rows. This may reflect anomaly generation/embedding or fee mechanics. The cause is not established and this should not be advertised as a behavioural discovery.'),
 ('Amount precision is another strong artifact warning','All4641 positive CNY paid amounts fall off a0.01 native-unit grid versus9280/2892256 benign CNY rows (0.32086%). A future study must predefine representation/fee ablations using development data; learning this difference could produce misleading metrics.'),
 ('A new adapter is required','The11raw fields are structurally close, but78.03% of format values and100% of currency literal values are unseen by frozen IBM preprocessing. Currency-code identity can be audited separately from FX conversion; Card/Mobile/Transfer must not be silently mapped to ACH or Wire.'),
 ('Prior repeated pairs provide a behavioural hypothesis','A prior pair exists within24h for2330/4641positive transactions (50.20%) versus86026/3024529benign transactions (2.84%). It is a causal descriptive association, already represented in the old feature family, not proof of out-of-sample predictive gain.'),
 ('Receive-and-forward history is often absent','3371/4641positive transactions (72.64%) have no same-currency inbound in the prior24h. A receive-and-forward-only rule would not describe most labeled events under this observation policy; this does not establish that the events are inherently undetectable.'),
 ('Profiles join completely but need scrutiny','All47526observed account keys map to person/merchant profiles. Merchant-sender rows have37.60% label prevalence versus0.09077% for person senders. This is a synthetic cohort association, not a rule for judging merchants; metadata availability at prediction time is unverified.'),
 ('This is development evidence, not untouched confirmation','The entire2025ledger is now label-aware EDA exposed. Disjoint recorded dates exclude exact timestamped HI-row identity but not inherited motif dependence or external validity. Preserve a genuinely new compatible dataset/window for confirmation; no model is trained, scored or promoted here.')]
 clean=lambda text:__import__('re').sub(r'(?<=[A-Za-z])(\d)',r' \1',__import__('re').sub(r'(\d)(?=[A-Za-z])',r'\1 ',text))
 findings_text='\n\n'.join(f"{i}. **{title}.** {clean(body)}" for i,(title,body) in enumerate(findings,1))
 report=f'''# UPIShield TransXion EDA

Date:16 November2026. Scope:author-release acquisition and descriptive research only. No model fitting, frozen-model scoring, threshold change, review pilot, application change or deployment.

## 1. Executive summary and dataset choice

TransXion was selected for its account-to-account temporal structure, paid/received currency fields, published transaction labels and365-day coverage. Compared with the already examined IBM histories, it offers new payment-format categories and account-profile context. This is a reasoned research choice, not a guarantee of higher model scores. [Publisher release](https://github.com/chaos-max/TransXion), [dataset paper](https://arxiv.org/html/2604.17420v2).

The downloaded release matches published headline counts. Its broader format coverage is useful, but the observed CNY-only positives, equal paid/received amounts and excess numerical precision create serious shortcut-learning risks. It is suitable for a controlled development study after schema and artifact controls; it is not an already validated replacement for UPIShield's model or independent real-UPI confirmation.

## 2. Source, access and reproducibility

Pinned publisher commit:`{src['commit']}`. Transaction SHA-256:`{src['files'][0]['sha256']}`. The245159741-byte ledger matches its Git-LFS object hash and declared size. Person and merchant files were also downloaded; download_manifest.json lists every immutable URL/hash. No publisher scripts, generator, LLM, paid API or third-party executable was run.

The repository points to MIT licenses in its two software directories. No separate CSV-specific license was found; data reuse/redistribution scope therefore remains unverified. This task uses the author-published files for local academic EDA and does not redistribute the raw dataset or claim commercial permission. Paper licensing is not substituted for dataset licensing.

Raw files live under`raw/` and are ignored by Git. They are never sorted/repaired in place. All views and aggregate tables are separate. The existing completed academic submission and frozen artifacts are protected by hashes.

Full-label EDA explicitly exposes every temporal segment. No remaining portion of this file is described as a fresh independent confirmation set.

## 3. Dataset characteristics

{dims}

{table(['Column','Analytical type / role','Unique values','Nulls','Blank strings'],columnrows)}

Bank/account identifiers remain strings and are not continuous model features. Raw CSV fields were first read as strings for preservation, then timestamp, amount and binary-target fields were parsed explicitly. Account identity is the bank-account tuple; it is not an inferred global person identity. Person table:46400rows; merchant table:1330rows;47730unique profile accounts,204unused by the ledger. Every observed account matches a profile; no person/merchant key overlap or duplicate profile key was found.

## 4. Class imbalance and format coverage

{byformat}

The rare positive target has a99.8468% majority class; this makes the label near-constant by a99% rule but is not a reason to drop it. No input field is constant or exceeds99% dominance. Positive labels appear in all four formats. These are Mobile/Card/Transfer/Cash categories, not proof that their meanings match IBM's ACH/Cheque/Credit Card/Wire categories.

![Class distribution](eda_figures/01_class_distribution.png)

![Payment formats](eda_figures/02_payment_formats.png)

## 5. Data quality and currency handling

Exact duplicate record excess:0. Feature-identical groups with conflicting labels:0. Null/blank counts:0 in every raw column. All timestamps/amounts/labels parse; target values are exactly0/1. All paid/received values are finite and strictly positive. Source-adjacent timestamp inversions:0. There are39self-transfers,18positive; these are retained rather than removed to improve results.

{bycur}

All4641positives use CNY as both paid and received currency. Benign rows include151119cross-currency transfers; no positives are cross-currency. Amount means, quantiles, totals and outliers are calculated separately by side/currency. No exchange rate is invented and there is no pooled sum of heterogeneous money units. Full summaries cover all eight currencies in tables/native_amount_statistics.csv.

![Currency coverage](eda_figures/03_currency_coverage.png)

## 6. Numerical distributions and outliers

{amounttable}

Typical CNY amounts overlap strongly:benign median53.72, positive median52.71361. Means and standard deviations are sensitive to the long tails. IQR outlier flags are descriptive within each currency/class, not errors or laundering evidence. No outliers were removed or winsorized. Log axes are display transforms only; raw values are preserved.

![Native amount boxes](eda_figures/04_native_amount_boxplots.png)

![CNY distributions](eda_figures/05_CNY_amount_distributions.png)

## 7. Behaviour observable before the current timestamp group

Independent causal history summaries cover1h/24h incoming/outgoing counts,24h unique peers, prior sender-receiver relationships, time since previous activity, currency-separated inflow/outflow and current paid amount relative to strictly prior inbound. All equal-time rows are derived before that group's transactions are applied. The left boundary is inclusive:`[t−window,t)`; current/future group members cannot contaminate history.

{history}

First labeled sender events are account-incident proxies (3110accounts); transaction cohorts are different units. They must not be compared as equal-denominator rates. Recency uses−1 for missing history, distinctly from0; counts use0. Derived history buffers use float32 for memory, while direct raw amount summaries use Float64; native prior-flow summaries are approximate EDA quantities, not financial reconciliation or a serving artifact.

A prior repeated pair within24h occurs for50.20% of positive transactions versus2.84% of benign transactions. This motivates a controlled behavioural hypothesis; it does not prove predictive generalization. High frequency and many peers can be normal. Structuring-like repeated transfers and rapid forwarding can be described from these fields, but intent, account ownership, regulatory avoidance thresholds and proven financial loss cannot be established. Exact laundering ring/type recall is unavailable without publisher scenario membership.

![Prior history](eda_figures/08_causal_prior_state.png)

## 8. Correlation, redundancy and potential shortcuts

Spearman/Pearson correlations use a seeded label-independent uniform sample without replacement (seed20261116) ({s['correlation']['rows']:,}rows;{s['correlation']['positive_rows']}positives). Mixed-currency native amounts are excluded. Recency's−1missing sentinel remains and can affect rank correlations. Count/peer/recency correlations are descriptive, not a feature-selection rule; correlated variables may still carry different temporal information.

Within CNY, log paid/received amount Pearson correlation is{extra['CNY_log_amount_pearson']['matrix'][0][1]:.6f}. They are strongly related and also encode fee/equality differences. The target correlations for CNY log paid and received amounts are{extra['CNY_log_amount_pearson']['matrix'][0][2]:.6f}and{extra['CNY_log_amount_pearson']['matrix'][1][2]:.6f}; neither proves predictive value.

{diagnostics}

Every positive CNY paid amount lies off a0.01native-unit grid (absolute comparison tolerance1e-8), versus9280/2892256benign CNY rows (0.32086%). The same count holds on the received side. This could arise from anomaly insertion/scaling or another generation step; the EDA cannot establish causation. Do not introduce decimal-length/equality/currency flags merely to obtain high benchmark metrics. Currency/payment metadata or precision preprocessing must be tested by predefined development ablations and must preserve source data.

{ kinds }

A missing person-age join often denotes a merchant profile, not absent account information. Merchant-origin transactions are unusually label-enriched in this simulation. This may be a genuine generated role difference or another benchmark signature; it is not evidence that real merchants, age groups or genders are intrinsically suspicious. Profile fields have not been verified as available at prediction time and are not silently added to features.

![Correlations](eda_figures/09_correlation_heatmap.png)

![Generation signatures](eda_figures/10_generation_signatures.png)

## 9. Temporal distribution and evaluation design

The recorded data cover365calendar dates, with positive labels on all365dates and at most43positives on a day. Monthly positives range223–662. There is no counterpart of the old isolated655-positive sparse late cluster in the aggregate calendar counts, but this does not establish absence of drift. Format/currency and same-time isolation still require checks.

{phases}

These boundaries preserve timestamp groups and are label-independent descriptive60/20/20segments. Their labels have all been examined here, so none is an untouched holdout. Future experiment selection must use designated development data and reserve a genuinely unexamined compatible population for confirmation. Any future daily review simulation must state timestamp timezone and use causal admission rather than retrospective top-K. The CSV does not declare timezone; plots use the recorded naive calendar and make no verified UTC claim.

![Daily counts](eda_figures/06_daily_activity.png)

![Temporal profiles](eda_figures/07_temporal_class_profiles.png)

## 10. Compatibility with the frozen UPIShield experiment

{pp}

Although the11raw roles align structurally, header spelling, timestamp parsing, categorical taxonomy and currency spelling differ. New timestamps use ISO-style dates with seconds; the old raw loader expects slash-separated dates with minute precision. An explicit adapter must preserve the new seconds and timestamp groups. The frozen83raw/148encoded pipeline was not modified, run or scored. Directly feeding current strings to its categorical encoder would yield the out-of-vocabulary rates shown above. Currency identity mapping needs source-backed code/name equivalence, not FX conversion. Card is not automatically Credit Card; Mobile/Transfer are not automatically ACH/Wire. An adapter must preserve true unknowns instead of inventing matches.

Recorded HI dates are{compat['old_HI_timestamp_bounds']['min']}through{compat['old_HI_timestamp_bounds']['max']}; TransXion dates are2025. Their disjoint recorded intervals rule out exact timestamped source-row identity. This does not exclude related injected motifs, shared generator assumptions or semantic contamination; scenario provenance remains unresolved. Synthetic labels are publisher simulation annotations, not reviewer opinions or regulator-confirmed real laundering.

## 11. Recommended next work

1. Keep the academic application, thresholds and four manual-only releases unchanged.
2. Specify an isolated raw-schema adapter with explicit category/currency semantics and unknown handling. Do not call the frozen model compatible until raw-to-encoded parity is verified.
3. Predefine development-only checks with and without fee/equality, currency identity and precision-derived information. Compare graph-only and contextual baselines on the same populations; representation effects must not be sold as behavioural improvement.
4. Use the existing repeated-pair/recency/currency-flow feature families as hypotheses rather than adding features indiscriminately. Any next fit needs a new approved protocol and clear development-versus-confirmation labels.
5. Test format-specific and ordinary-period precision/recall/AP at causal case budgets. Non-CNY positive and cross-currency positive performance are not identifiable from this release; obtain additional compatible labels to assess them.
6. Keep profiles optional until their prediction-time availability and synthetic role shortcuts are understood; never use target/scenario fields, account IDs, AI opinions or reviewer outcomes as predictors/labels.
7. Do not infer higher ML precision from this EDA. No model performance has been measured on TransXion.

## 12. Ten prioritized findings

{findings_text}

## 13. Verification and limits

Two independent CSV parsers agree on exact row, positive and format-label counts. Eight focused causal-history tests passed (same-time isolation, expiration/boundary, FX-side currency separation, future noninterference, peers/pairs, ordering, determinism/no-label interface and schema/missing states). Raw-file hashes match their download manifest. New charts are aggregate-only; no full feature table or model weight is committed. Existing application code is unchanged, so this EDA does not claim a newly rerun Go/live-stack benchmark. All preservation results are in protected_hashes_after.json.

Official source:[TransXion](https://github.com/chaos-max/TransXion), [paper](https://arxiv.org/html/2604.17420v2). Numeric findings in this report come from the downloaded pinned files, not copied experimental scores from the paper. Correlations and class associations are observations; proposed causes and modeling benefits remain hypotheses.
'''
 import re
 report=re.sub(r'(`[^`]*`|https?://\S+)',lambda m:m.group(0),report)
 parts=re.split(r'(`[^`]*`|https?://\S+)',report)
 for k in range(0,len(parts),2):
  text=parts[k].replace('Float64','FLOATTYPE').replace('Int8','INTTYPE')
  text=re.sub(r'(?<=[A-Za-z])(?=\d)',' ',text)
  text=re.sub(r'(?<=\d)(?=[A-Za-z])',' ',text)
  text=re.sub(r'(?<!\d),(?=[A-Za-z0-9])',', ',text)
  parts[k]=text.replace('FLOATTYPE','Float64').replace('INTTYPE','Int8')
 report=''.join(parts).replace('Date:16 November2026','Date: 16 November 2026')
 (O/'UPIShield_TransXion_EDA_Report.md').write_text(report)
 (O/'top_10_findings.json').write_text(json.dumps([{'priority':i,'finding':title,'evidence':clean(body)} for i,(title,body) in enumerate(findings,1)],indent=2)+'\n')
 (O/'README.md').write_text('''# TransXion research EDA

Start with [UPIShield_TransXion_EDA_Report.md](UPIShield_TransXion_EDA_Report.md). It contains actual measured findings, ten priorities, figures and modeling limitations.

- raw/: pinned author files and licenses, ignored by Git; transaction 245159741 bytes. Never overwrite or commit these files.
- summary.json and tables/: measured aggregates; no model scores.
- download_manifest.json: provenance, commit, hashes and licensing caveat.
- schema_compatibility.json: contract/OOV checks; no raw adapter or model change.
- shortcut_diagnostics.json and focused_artifact_diagnostics.json: generator-signature warnings.
- verification_checks.json, protected_hashes_after.json and test_results.txt: verification evidence.
- eda_figures/:10 standalone scientific PNGs. Chart units and populations are stated.

This is development EDA, not untouched external validation. All model releases remain manual-review-only. No training, scoring, review pilot, deployment, commit or push is performed in this task.
''')
 (O/'reproduction_commands.md').write_text('''# Reproduction

Use the existing isolated Python environments; no package installation or environment modification was performed. Run from the repository root:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
venv/bin/python experimental/transxioneda/download.py
venv/bin/python experimental/transxioneda/analyze.py
venv/bin/python experimental/transxioneda/checks.py
venv/bin/python experimental/transxioneda/extra_checks.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/transxioneda -p 'test_*.py' -v
.venv-ml-tools/bin/python experimental/transxioneda/figures.py
venv/bin/python experimental/transxioneda/build_report.py
venv/bin/python experimental/transxioneda/verify.py
```

The downloader records the first acquisition commit and file hashes. It does not execute publisher code. For a new release, use a separate research output root rather than overwriting the pinned files. Raw files and private logs are ignored. Existing raw inputs, model files, thresholds and reports are not rewritten. Currency-separated native amounts are never pooled.

Analysis runtime:Python3.14.3/Polars2.0.0/NumPy2.5.4/SciPy1.18.1. Plotting uses existing .venv-ml-tools Python3.12.14/Matplotlib3.11.2/Pandas3.1.1/NumPy2.5.4 because plotting packages are absent from the bundled interpreter. No ML library is loaded and no model is trained or scored.
''')
 print('REPORT WRITTEN',len(report),'characters')
if __name__=='__main__':main()
