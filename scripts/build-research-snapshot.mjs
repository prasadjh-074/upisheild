import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
const root = process.cwd(),
  sources = [];
function evidence(file, scope, json = true) {
  const raw = fs.readFileSync(path.join(root, file));
  const id = "source-" + sources.length;
  sources.push({
    id,
    path: file,
    sha256: crypto.createHash("sha256").update(raw).digest("hex"),
    scope,
  });
  return { id, data: json ? JSON.parse(raw) : raw.toString() };
}
const currency = evidence(
  "reports/final_completion/phase1/run1/currency_metrics.json",
  "Full original-ledger corrected rule replay; identical rules across schedules",
);
const core = evidence(
  "reports/final_completion/phase2/verification_evidence.json",
  "Historical offline core repeats and hardware; superseded reliability failures are not current failures",
);
const reliability = evidence(
  "reports/final_completion/phase3/verification_evidence.json",
  "Historical repaired default-queue fixture, not a full-data live-stack benchmark",
);
const ttl = evidence(
  "reports/final_completion/phase3/live_reliability_evidence.json",
  "Historical Redis expiration/reconnect evidence; natural24h expiry untested",
);
const risk = evidence(
  "reports/final_completion/phase3/riskbench.txt",
  "Historical local sequential hot-account HTTP lookup",
  false,
);
const model = evidence(
  "reports/ml/ml_recovery_20261116/all_results.json",
  "Known validation and historical development partitions; no independent confirmation",
);
const selection = evidence(
  "reports/ml/ml_recovery_20261116/decision.json",
  "Predeclared larger validation AP improvement gate failed",
);
const operating = evidence(
  "reports/ml/ml_recovery_20261116/operating_points.json",
  "Validation-selected experimental cutoffs, not live settings",
);
const non = evidence(
  "reports/ml/non_ach_recovery_20261116/metrics.json",
  "Targeted nonACH study; exactly2new fits; REJECT under fixed100individual alerts/day",
);
const provenance = evidence(
  "reports/ml/non_ach_recovery_20261116/pattern_provenance_check.json",
  "Corrected mapping:3208ACH and1Bitcoin; incomplete pattern membership",
);
const compact = (m) =>
  Object.fromEntries(
    [
      "rows",
      "positives",
      "prevalence",
      "threshold",
      "tp",
      "fp",
      "fn",
      "tn",
      "alerts",
      "precision",
      "recall",
      "f1",
      "average_precision",
      "precision_wilson95",
      "fp_per1000",
    ]
      .filter((k) => k in m)
      .map((k) => [k, m[k]]),
  );
const selected = selection.data.selected;
const modes = ["streaming", "daily_batch", "weekly_batch"].map((mode) => ({
  mode,
  ...Object.fromEntries(
    [
      "candidate_count",
      "flagged_transaction_count",
      "flagged_labeled_transaction_count",
      "candidate_record_precision",
      "transaction_precision",
      "transaction_recall",
      "accounts_flagged",
      "time_to_flag_count",
      "time_to_flag_median_seconds",
      "time_to_flag_p90_seconds",
      "availability_delay_median_seconds",
      "availability_delay_p90_seconds",
      "escaped_labeled_transaction_count",
    ].map((k) => [k, currency.data[mode][k]]),
  ),
}));
const families = {};
for (const [code, count] of Object.entries(
  currency.data.streaming.reason_code_distribution,
)) {
  const family = code.split("_")[0];
  families[family] = (families[family] || 0) + count;
}
const parse = (regex) => {
  const m = risk.data.match(regex);
  if (!m) throw Error("Missing measured riskbench field " + regex);
  return Number(m[1]);
};
const snapshot = {
  schema_version: 1,
  built_at: new Date().toISOString(),
  kind: "offline_research_snapshot",
  sources,
  dataset: {
    name: "IBM AMLworld HI-Small",
    rows: currency.data.rows_processed,
    positive_labels: currency.data.total_labeled_transactions,
    sha256: currency.data.raw_input_sha256,
    observation_start: currency.data.observation_start_inclusive,
    observation_end: currency.data.observation_last_event_inclusive,
    description:
      "Synthetic bank-transfer research data; not actual UPI customer transactions",
    source: currency.id,
  },
  rules: {
    source: currency.id,
    graph_window_seconds: currency.data.graph_window_seconds,
    modes,
    time_definition: currency.data.time_to_flag_rule,
    monetary_policy: currency.data.monetary_policy,
    exposure: currency.data.simulated_exposure_proxy,
    reason_mentions: families,
    auprc_applicable: false,
  },
  benchmarks: {
    core_source: core.id,
    reliability_source: reliability.id,
    lookup_source: risk.id,
    hardware: core.data.hardware,
    core: core.data.full_data_core_repetitions,
    fixture_p99_ms: reliability.data.worst_fixture_p99_ms,
    fixture_transactions: 6600,
    fixture_candidates: 1100,
    lookup: {
      samples: parse(/sample_count=(\d+)/),
      successful: parse(/successful=(\d+)/),
      errors: parse(/errors=(\d+)/),
      p50_ms: parse(/p50_ms=([\d.]+)/),
      p95_ms: parse(/p95_ms=([\d.]+)/),
      p99_ms: parse(/p99_ms=([\d.]+)/),
    },
    natural_24h_expiry_tested:
      ttl.data.default_ttl.natural_24h_expiration_tested,
    docker_compose_tested: false,
    ttl_source: ttl.id,
    ttl_refresh: ttl.data.default_ttl,
    reconnect: ttl.data.SSE_reconnect,
    fixture_scope:
      "Transaction read-ready through detector, queue, HTTP, Redis and native SSE subscriber. Excludes browser paint; finite default-queue fixture, not full-data live traffic.",
  },
  ml: {
    source: model.id,
    selection_source: selection.id,
    operating_source: operating.id,
    selected,
    decision: selection.data,
    models: ["frozen_Phase4", selected].map((name) => ({
      name,
      label:
        name === "frozen_Phase4"
          ? "Frozen Phase 4 LightGBM"
          : "November 16 LightGBM + XGBoost",
      threshold: model.data[name].threshold,
      validation: compact(model.data[name].populations.validation_all),
      historical: compact(model.data[name].populations.historical_all),
      ordinary: compact(model.data[name].populations.historical_ordinary),
      late: compact(model.data[name].populations.historical_tail),
      ACH: compact(model.data[name].populations.historical_ACH),
      nonACH: compact(model.data[name].populations.historical_nonACH),
    })),
    operating: operating.data.map((r) => ({
      method: r.method,
      split: r.split,
      policy: r.policy,
      threshold: r.selection.threshold,
      metrics: r.metrics ? compact(r.metrics) : null,
      ordinary: r.ordinary ? compact(r.ordinary) : null,
    })),
    split: {
      train: [0, 3046861],
      validation: [3046861, 4062781],
      historical: [4062781, 5078345],
    },
    limitations: [
      "Validation and historical partitions have already been examined.",
      "Independent generalization is unverified.",
      "Experimental models are not deployed by this dashboard.",
      "Synthetic scenario, format and currency shortcuts remain possible.",
      "Transaction scores are not adjudicated account probabilities.",
    ],
  },
  nonACH: {
    source: non.id,
    provenance_source: provenance.id,
    decision: non.data.final_decision.outcome,
    fits: non.data.new_fits,
    allocations: non.data.allocations.map((r) => ({
      method: r.method,
      split: r.split,
      ACH_budget: r.ACH_budget,
      nonACH_budget: r.nonACH_budget,
      ACH: compact(r.groups.ACH),
      nonACH: compact(r.groups.nonACH),
      overall: compact(r.groups.all),
      ordinary: compact(r.groups.ordinary),
      ACH_TP_lost: r.ACH_TP_lost,
      extra_FP: r.incremental_total_FP,
      utilization: r.utilization_observed_days,
    })),
    comparison: non.data.model_comparison.rows.map((r) => ({
      method: r.method,
      split: r.split,
      Cheque: compact(r.groups.Cheque),
      CreditCard: compact(r.groups["Credit Card"]),
      nonACH: compact(r.groups.nonACH),
    })),
    provenance: {
      mapped: provenance.data.exact_source_mappings,
      ACH: provenance.data.listed_ACH,
      Bitcoin: provenance.data.listed_nonACH,
      nonACH_unassigned: provenance.data.nonACH_without_listed_pattern,
    },
  },
};
for (const source of sources)
  if (!source.sha256 || !source.path) throw Error("Missing provenance");
fs.writeFileSync(
  "internal/api/static/research.json",
  JSON.stringify(snapshot, null, 2) + "\n",
);
console.log(
  "Research snapshot built from",
  sources.length,
  "verified local artifacts",
);
