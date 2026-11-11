# ML performance recovery plan

## Current decision

Keep all releases `manual_review_only`. Do not tune against the previously
examined test periods or promote a threshold from them.

The strongest source-order evaluation used the validation-selected locked
threshold `0.6342798965047625`. On the examined test period it produced 79
candidates, 68 true positives and 11 false positives: 86.08% precision,
5.44% recall, AUPRC 0.1941, and a 95% Wilson precision interval of 76.76% to
92.04%. It fails the 90% precision and 90% lower-bound release gates. The
event-time v1 test result was 6.54% precision and 0.56% recall at its saved
threshold. Event-time v3 had AUPRC 0.0352 on test but no validation threshold
qualified, so the explicit threshold-1.0 fallback emitted zero alerts.

The case-workload experiment found more pattern coverage from ML rankings, but
not at baseline labeled precision. At 50 cases per validation day, v1 ranked
47.91% of listed pattern transactions, with 0.191% labeled transaction
precision and 1,662 transactions per selected case on average. One selected
case contained 175,585 transactions. Case size must be controlled before
claiming that a case budget represents a reviewable workload.

Existing evidence is development/retrospective only. The historical pattern
labels and test periods have been examined. The 741-row source-order review
queue is still pending, and its current workbook exposes historical labels;
those labels are not blinded analyst outcomes.

## Work completed in this step

- Audited the existing model evaluations, review queue, feedback workflow, and
  release gate.
- Added `reviewer_outcome.schema.json` as the contract for future blinded,
  adjudicated reviewer outcomes.
- No model, threshold, feature, alert, review workbook, or release-status file
  was changed.

## Blinded review and experiment tooling prepared (2026-11-11)

- Added `build_blinded_review_tasks.py` and generated the ignored local pilot
  under `outputs/blinded_ml_review_pilot_20261111/` from the already examined
  event-time-v3 validation window.
- The pilot has 120 tasks across three UTC days: 60 daily top-ranked rows and
  60 score-stratified controls. Task order is shuffled; tasks omit scores,
  ranks, sample roles, source-row positions, split positions, and historical
  source labels. The builder does not load `Is_Laundering`.
- `private_mapping.csv` stores selection strata, inclusion probabilities,
  model scores, and row joins. It is Git-ignored and must not be shared with
  reviewers. Top-ranked rows are a ranking sample, not model alerts; the v3
  threshold remains 1.0.
- Added a Label Studio labeling form and protocol in
  `ml/blinded_review_workflow.md`, plus an MLflow adapter that logs the
  existing aggregate development comparison without fitting or registering a
  model.
- This is validation-window workflow rehearsal only, not independent
  confirmation. Human judgments require adjudication and remain separate from
  synthetic dataset labels. No released artifacts or release statuses changed.

Next required evidence: conduct the blinded review, adjudicate disagreements,
and obtain later or independent labels before fitting a reviewer-outcome model
or making a generalization claim. The existing examined validation data must
not be treated as a new holdout.

## Development-only experiment completed

While waiting for fresh outcomes, three LightGBM settings were compared using
only the existing v3 feature schema. The first 80% of the train interval was
the fit set; the later 20% of train, with timestamp groups intact, selected the
configuration. The model was refit on the full train interval and compared on
the previously examined validation interval. No test feature or label rows
were loaded.

The selected current-shape setting had internal selection AUPRC `0.01868` and
validation AUPRC `0.02191`, below the saved v3 baseline validation AUPRC
`0.02228`. The shallow regularized variant and mild positive-weight variant
had lower internal selection AUPRCs (`0.01702` and `0.01772`). At 50 cases per
validation day, the saved model and development candidate both had 0.178%
transaction precision; neither reduced the very large case size. No threshold
was selected and no release artifact changed. The full report is
`event_time_v3/dev_model_comparison/README.md`.

This small search does not prove that LightGBM cannot improve. It shows these
three modest parameter changes did not improve this development comparison.
Increasing model complexity or changing weights again is not the next
evidence-backed step.

## Stage 1: collect usable labels

Use a blinded review pack that omits model score, historical `Is_Laundering`,
and the model's decision. Show transaction context needed for judgment, but
keep the reviewer unaware of the model ranking and synthetic source label.

Review both:

1. Model candidates, so positive predictive value can be measured.
2. A reproducible sample of below-threshold transactions, stratified by UTC
   time block and score band, so missed cases can be found and selection bias
   can be measured.

Use the outcome vocabulary in `reviewer_outcome.schema.json`. Keep
`insufficient_evidence` and `inconclusive` unlabeled for binary model fitting;
never coerce them to legitimate. Record reviewer, review time, label maturity,
and evidence reference. Adjudicate disagreements before training. Preserve
reviewer outcomes separately from historical dataset labels.

The existing queue can be used for interface rehearsal, but its visible
historical labels make it unsuitable as a blinded evaluation cohort. Existing
labels may support exploratory development, but they do not replace fresh
review outcomes.

## Stage 2: establish the next evaluation windows

- Use the existing examined data only for development.
- Obtain a later labeled transaction window or an independent compatible data
  source. Freeze its start/end, source hash, and label-maturity cutoff before
  looking at model results.
- Keep accounts/rings intact across partitions where identifiers permit, so
  near-duplicate laundering episodes do not appear in both development and
  confirmation.
- Generate features using only information available before the scored event;
  preserve same-timestamp pre-group isolation.
- Evaluate once on the fresh confirmation window after the model and threshold
  are locked. Do not use that result to revise the same model.

If only synthetic data is available, create an independent non-template
generator/seed with unseen entities and harder legitimate lookalikes. Treat
this as synthetic confirmation, not real-world validation. Template-generated
pattern coverage is useful for software checks but can reward memorizing the
templates; [TransXion](https://doi.org/10.1145/3770855.3817550) discusses this
benchmark limitation and uses stochastic, non-template illicit subgraphs.

## Stage 3: improve the model with the current feature set first

Do not change production artifacts. On development data only, compare:

- Existing LightGBM baseline.
- A regularized logistic baseline.
- A small LightGBM search over tree depth/leaves, minimum leaf size,
  regularization, and mild class weights.

Do not use full inverse-frequency weighting; prior runs saturated scores.
Apply any negative downsampling to training only, retain the natural class
prevalence in validation, and calibrate probabilities only on a separate
chronological calibration segment. Threshold selection must not use test or
confirmation labels.

Use the current event-time model as the primary research path if the intended
claim is event-time streaming. Keep source-order scores as a separate
ingestion-order baseline; do not mix their metrics or feature semantics.

Only add new causal features after an ablation on training/validation shows a
repeatable gain. Potential features should encode prior-state activity (for
example, inbound-to-outbound lag and flow retention), not future transactions
or current timestamp-group updates. Time-respecting graph features are also
the focus of this [causal fraud-feature study](https://arxiv.org/abs/2603.06632).
A more complex model cannot recover information that is absent from the data.

## Stage 4: make review capacity real

Add a maximum transaction count per review unit, with oversized connected
components split into time-bounded child units while retaining a parent ring
identifier for ring-level evaluation. Report cases/day and transactions/day
separately. Set the cap with the actual reviewer; do not infer it from the
50/100/250/500 comparison budgets.

Report AUPRC, precision, recall, Wilson confidence interval, pattern
transaction recall, ring-any and full-ring coverage, repeat cases, and the
median/p90/maximum transactions per selected case. Report results at fixed
review capacity. Include performance by time block, pattern type, and label
maturity.

## Promotion gate

Retain the existing minimum of 25 alerts, point precision at least 90%, and
95% Wilson lower bound at least 90% on the fresh confirmation window. Add a
predeclared minimum recall at review capacity; precision alone can pass while
the model catches almost nothing. Automated actions remain disabled unless a
separate release decision authorizes them.

## Required input to continue

The next modeling step needs either:

- a later labeled window with stable row identifiers, event timestamps,
  sender/receiver identifiers, and outcomes after a stated maturity period; or
- an independent labeled dataset with compatible transaction and account
  fields.

Until then, the safe work is protocol/tooling and development-only experiments.
Any result from the already examined labels must be called retrospective.
