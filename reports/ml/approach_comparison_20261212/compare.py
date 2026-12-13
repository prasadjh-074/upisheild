"""Train, seal, and evaluate UPIShield's offline SAML-D comparison."""

import argparse
import csv
from datetime import datetime, timezone
import io
from itertools import islice
import json
from pathlib import Path
import platform
import sys
from zipfile import ZipFile

import lightgbm as lgb
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PRIOR = REPO / "reports/ml/saml_d_transfer_20261211"
SHARED = REPO / "experimental/samldtransfer"
sys.path.insert(0, str(SHARED))

from eval import (  # noqa: E402
    HEADER, daily_results, date_string, ratio, read_verified_labels, require, strata_metrics, wilson,
)
from train import PARAMETERS, PATIENCE, ROUNDS, select_threshold  # noqa: E402
from transfer_protocol import (  # noqa: E402
    CAP, SAML_START, SAML_STOP, SCHEMA_HASH, assert_lock, causal_admissions, load_bundle, sha256,
    write_json_new,
)


METHODS = ("ibm_frozen", "ibm_target_cutoff", "target_graph", "graph_rules", "target_amount")
REASONS = ("FAN_IN", "FAN_OUT", "PASS_THROUGH", "CHAIN", "CYCLE")
EDGE_DTYPE = np.dtype([("sender", "<u4"), ("receiver", "<u4"), ("motif", "u1")])
RELEASES = (
    "ml/release_status.json",
    "event_time/release_status.json",
    "event_time_v2/release_status.json",
    "event_time_v3/release_status.json",
)


def read_json(path):
    return json.loads(path.read_bytes())


def release_hashes():
    hashes = {}
    for name in RELEASES:
        path = REPO / name
        release = read_json(path)
        require(release["release_status"] == "manual_review_only" and
                release["automated_actions_allowed"] is False, f"Release guard differs: {name}")
        hashes[name] = sha256(path)
    return hashes


def code_hashes():
    files = [HERE / name for name in ("compare.py", "derive.go", "protocol.json")]
    files += [SHARED / name for name in ("eval.py", "train.py", "transfer_protocol.py")]
    files += [REPO / "internal/graph/newgraph.go", REPO / "internal/detectors/cycles.go", REPO / "go.mod"]
    return {str(path.relative_to(REPO)): sha256(path) for path in files}


def epoch(date_text):
    return int(datetime.fromisoformat(date_text).replace(tzinfo=timezone.utc).timestamp())


def split_ranges(rows, protocol):
    timestamps = rows["timestamp"]
    starts = [int(np.searchsorted(timestamps, epoch(protocol[name]))) for name in
              ("train_from_utc", "validate_from_utc", "compare_from_utc")]
    start, validation, compare = starts
    require(start == SAML_START and start < validation < compare < len(rows), "Invalid split ranges")
    for position in starts:
        ts = int(timestamps[position])
        require(timestamps[position - 1] < ts and ts - int(timestamps[0]) >= protocol["warmup_hours"] * 3600,
                "Timestamp group or history boundary differs")
    return {"warmup": [0, start], "train": [start, validation],
            "validation": [validation, compare], "comparison": [compare, len(rows)]}


def development_labels(archive, source, rows, formats, stop):
    """Open only the training and validation prefix after verifying the archive hash."""
    require(sha256(archive) == source["source_archive_sha256"], "SAML-D archive hash differs")
    codes = {name.casefold(): code for code, name in enumerate(formats)}
    labels = np.empty(stop, dtype=np.bool_)
    with ZipFile(archive) as zipped:
        require(zipped.namelist() == ["SAML-D.csv"], "Archive contents differ")
        with zipped.open("SAML-D.csv") as binary:
            with io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream)
                require(tuple(next(reader)) == HEADER, "SAML-D header differs")
                count = 0
                for position, row in enumerate(islice(reader, stop)):
                    index = rows[position]
                    stamp = epoch(row[1] + "T" + row[0])
                    require(len(row) == len(HEADER) and stamp == index["timestamp"] and
                            position == index["source_row"] and codes.get(row[9].casefold()) == index["payment_format"],
                            f"Development label alignment differs at {position}")
                    require(row[10] in {"0", "1"}, f"Invalid label at row {position}")
                    labels[position] = row[10] == "1"
                    count += 1
    require(count == stop, "Development prefix ended early")
    return labels


def extra_inputs(path, nrows):
    metadata = read_json(path / "metadata.json")
    require(metadata["rows"] == nrows and (path / "amount.f32").stat().st_size ==
            nrows * len(metadata["amount_columns"]) * 4 and
            (path / "endpoints.bin").stat().st_size == nrows * EDGE_DTYPE.itemsize, "Sidecar sizes differ")
    return metadata, np.memmap(path / "amount.f32", mode="r", dtype="<f4",
                               shape=(nrows, len(metadata["amount_columns"]))), np.memmap(
                               path / "endpoints.bin", mode="r", dtype=EDGE_DTYPE, shape=(nrows,))


def reason_mask(x, columns, edges):
    bits = np.array(edges["motif"], copy=True)
    for position, name in enumerate(("sender_in_peers_21600s", "sender_out_peers_21600s")):
        bits |= (x[:, columns.index(name)] >= 3).astype(np.uint8) << position
    require(np.all(bits < 32), "Unknown reason bits")
    return bits


def predict(model, x):
    scores = np.empty(len(x), dtype=np.float64)
    for start in range(0, len(x), 250_000):
        stop = min(len(x), start + 250_000)
        scores[start:stop] = model.predict(x[start:stop], num_threads=PARAMETERS["num_threads"])
    require(np.all(np.isfinite(scores)), "Nonfinite prediction")
    return scores


def fit(data, labels, names, train_range, validation_range, destination):
    train_rows, validation_rows = slice(*train_range), slice(*validation_range)
    positives = int(labels[train_rows].sum())
    training_count = train_range[1] - train_range[0]
    require(0 < positives < training_count, "Training requires both classes")
    params = {**PARAMETERS, "scale_pos_weight": ((training_count - positives) / positives)**0.5}
    dtrain = lgb.Dataset(data[train_rows], label=labels[train_rows], feature_name=names)
    dvalid = lgb.Dataset(data[validation_rows], label=labels[validation_rows], reference=dtrain, feature_name=names)
    history = {}
    model = lgb.train(params, dtrain, num_boost_round=ROUNDS, valid_sets=[dvalid], valid_names=["validation"],
                      callbacks=[lgb.early_stopping(PATIENCE, verbose=False), lgb.record_evaluation(history)])
    model.save_model(str(destination), num_iteration=model.best_iteration)
    return model, {"sha256": sha256(destination), "feature_columns": names, "parameters": params,
                   "best_iteration": model.best_iteration,
                   "validation_average_precision": model.best_score["validation"]["average_precision"]}


def days(timestamps):
    utc_day = timestamps // 86400
    bounds = np.r_[0, np.flatnonzero(utc_day[1:] != utc_day[:-1])+1, len(timestamps)]
    return ((int(utc_day[left]), int(left), int(right)) for left, right in zip(bounds[:-1], bounds[1:]))


def review_cases(timestamps, edges, scores, admitted, reasons, budget):
    """Group causal admissions within each UTC day, then rank at day close."""
    queues = []
    for day, left, right in days(timestamps):
        selected = (left + np.flatnonzero(admitted[left:right])).tolist()
        connected = {}
        parent = {}

        def root(node):
            while node != parent[node]:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        for position in selected:
            sender, receiver = int(edges["sender"][position]), int(edges["receiver"][position])
            for endpoint in (sender, receiver):
                parent.setdefault(endpoint, endpoint)
            parent[root(sender)] = root(receiver)
        for position in selected:
            connected.setdefault(root(int(edges["sender"][position])), []).append(position)
        groups = sorted(connected.values(), key=lambda group: (-max(scores[group]), group[0]))
        individually = sorted(selected, key=lambda pos: (-scores[pos], pos))
        queues.append({
            "day": day, "connected_cases": len(groups),
            "cases": [{"members": group, "pattern_mask": int(np.bitwise_or.reduce(reasons[group]))}
                      for group in groups[:budget]],
            "individual_transactions": individually[:budget],
        })
    return queues


def case_metrics(queue, labels, timestamps):
    reference = int(np.count_nonzero(labels))
    out = {}
    for mode in ("cases", "individual_transactions"):
        items, positive_items, rows, hits = 0, 0, 0, 0
        delays = []
        daily = []
        for day in queue:
            groups = ([entry["members"] for entry in day["cases"]] if mode == "cases"
                      else [[position] for position in day["individual_transactions"]])
            day_hits = day_positive_items = day_rows = 0
            for group in groups:
                positives = np.asarray(group, dtype=np.int64)[labels[group]]
                day_rows += len(group)
                day_hits += len(positives)
                day_positive_items += bool(len(positives))
                delays.extend(((day["day"]+1)*86400 - timestamps[positives]).tolist())
            items += len(groups)
            positive_items += day_positive_items
            rows += day_rows
            hits += day_hits
            daily.append({"utc_day": date_string(day["day"]), "items": len(groups),
                          "transactions_reviewed": day_rows, "positive_items": day_positive_items,
                          "positive_transactions": day_hits, "connected_cases_available": day["connected_cases"]})
        out[mode] = {
            "review_items": items, "positive_review_items": positive_items, "transactions_reviewed": rows,
            "positive_transactions": hits, "item_precision": ratio(positive_items, items),
            "item_precision_wilson_95": wilson(positive_items, items),
            "transaction_precision": ratio(hits, rows), "transaction_recall": ratio(hits, reference),
            "transaction_recall_wilson_95": wilson(hits, reference),
            "median_seconds_from_positive_transaction_to_review": float(np.median(delays)) if delays else None,
            "p90_seconds_from_positive_transaction_to_review": float(np.percentile(delays, 90)) if delays else None,
            "daily": daily,
        }
    return out


def artifact(path):
    return {"filename": path.name, "sha256": sha256(path)}


def freeze(args, manifest, schema, features, rows, protocol, ranges):
    require(not args.run.joinpath("seal.json").exists(), "Scores already sealed")
    releases = release_hashes()
    checksums = code_hashes()
    metadata, amounts, endpoints = extra_inputs(args.run / "features", len(rows))
    require(metadata["source_csv_sha256"] == manifest["source"]["source_csv_sha256"], "Amount source differs")
    compare_start, compare_stop = ranges["comparison"]
    comparison = slice(compare_start, compare_stop)
    validation = slice(*ranges["validation"])
    columns = schema["feature_columns"]
    original_lock = assert_lock(PRIOR / "phase3_model_lock.json", args.ibm_model, SCHEMA_HASH)
    original_model = lgb.Booster(model_file=str(args.ibm_model))
    require(original_model.feature_name() == columns, "IBM feature order differs")
    labels = development_labels(args.archive, manifest["source"], rows, schema["payment_format_codes"], compare_start)
    print(f"Joined {len(labels):,} warmup and development rows. Comparison labels remain unopened for this run.", flush=True)
    print(f"Fixed ranges {ranges}", flush=True)

    reason = reason_mask(features, columns, endpoints)
    rule_scores = np.unpackbits(reason[:, None], axis=1).sum(axis=1).astype(np.float64)
    original_scores = predict(original_model, features[validation.start:])
    graph_model, graph_meta = fit(features, labels, columns, ranges["train"], ranges["validation"],
                                  args.run / "target_graph.txt")
    graph_scores = predict(graph_model, features[validation.start:])
    print(f"Target graph model selected {graph_meta['best_iteration']} trees", flush=True)

    combined = np.concatenate((features, amounts), axis=1)
    amount_model, amount_meta = fit(combined, labels, columns + metadata["amount_columns"], ranges["train"],
                                    ranges["validation"], args.run / "target_amount.txt")
    enriched_scores = predict(amount_model, combined[validation.start:])
    del combined
    print(f"Target amount model selected {amount_meta['best_iteration']} trees", flush=True)

    cutoff = original_lock["methods"]["lightgbm"]["threshold"]
    score_sets = dict(zip(METHODS, (original_scores, original_scores, graph_scores,
                                   rule_scores[validation.start:], enriched_scores)))
    valid_n = validation.stop - validation.start
    threshold_info = protocol["threshold"]
    frozen, seals = {}, {}
    for method, scores in score_sets.items():
        if method == "ibm_frozen":
            selection = {"status": "locked_ibm_threshold", "threshold": cutoff}
        else:
            selection = select_threshold(
                scores[:valid_n], labels[validation], rows["timestamp"][validation], CAP,
                threshold_info["minimum_validation_alerts"], threshold_info["prefer_precision"],
                1 if method == "graph_rules" else 0,
            )
        threshold = selection["threshold"]
        frozen[method] = selection
        comparison_scores = scores[valid_n:]
        decisions = causal_admissions(comparison_scores, rows["timestamp"][comparison], threshold, CAP)
        queues = review_cases(rows["timestamp"][comparison], endpoints[comparison], comparison_scores, decisions,
                              reason[comparison], protocol["case_review_items_per_day"])
        score_path, decisions_path, queues_path = (args.run / f"{method}_{suffix}" for suffix in
                                                   ("scores.npy", "admissions.npy", "cases.json"))
        np.save(score_path, comparison_scores, allow_pickle=False)
        np.save(decisions_path, decisions, allow_pickle=False)
        write_json_new(queues_path, queues)
        seals[method] = {"scores": artifact(score_path), "admissions": artifact(decisions_path),
                         "cases": artifact(queues_path)}
        print(f"{method} cutoff={threshold} comparison alerts={int(decisions.sum()):,}", flush=True)
    lock = {
        "protocol_sha256": sha256(HERE / "protocol.json"), "code_sha256": checksums, "prior_release_sha256": releases,
        "prior_evidence_sha256": {filename: sha256(PRIOR / filename) for filename in (
            "phase1_data_audit.json", "phase2_verification.json", "phase3_protocol.json",
            "phase3_model_lock.json", "phase4_score_seal.json", "phase4_evaluation.json")},
        "source_manifest_sha256": sha256(args.bundle / "manifest.json"), "shared_schema_sha256": SCHEMA_HASH,
        "source_hashes": manifest["source"], "amount_metadata": metadata,
        "amount_sidecar_sha256": {name: sha256(args.run / "features" / name)
                                  for name in ("amount.f32", "endpoints.bin", "metadata.json")},
        "ranges": ranges, "strata_metadata_remains_outside_predictors": True,
        "scored_ranges_have_at_least_24h_history": True, "cap": CAP,
        "case_budget": protocol["case_review_items_per_day"],
        "models": {"ibm": original_lock["methods"]["lightgbm"]["model_sha256"],
                   "target_graph": graph_meta, "target_amount": amount_meta},
        "thresholds": frozen,
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "lightgbm": lgb.__version__},
        "warmup_train_validation_positive_counts": {
            name: int(labels[slice(*ranges[name])].sum()) for name in ("warmup", "train", "validation")},
        "comparison_labels_opened_in_this_run": False,
        "prior_use": protocol["interpretation"],
    }
    require(checksums == code_hashes() and releases == release_hashes(), "Code or release changed during training")
    lock_path = args.run / "lock.json"
    write_json_new(lock_path, lock)
    write_json_new(args.run / "seal.json", {"lock_sha256": sha256(lock_path), "methods": seals,
                                           "comparison": ranges["comparison"]})
    print(f"Sealed comparison at {sha256(args.run / 'seal.json')}", flush=True)


def load_verified_run(args, ranges):
    lock_path, seal_path = args.run / "lock.json", args.run / "seal.json"
    lock, seal = read_json(lock_path), read_json(seal_path)
    require(lock["ranges"] == ranges and seal["comparison"] == ranges["comparison"] and
            lock["cap"] == CAP and seal["lock_sha256"] == sha256(lock_path), "Frozen split, cap or lock differs")
    require(lock["code_sha256"] == code_hashes() and lock["prior_release_sha256"] == release_hashes(),
            "Code or release differs from freeze")
    require(lock["source_manifest_sha256"] == sha256(args.bundle / "manifest.json") and
            lock["models"]["ibm"] == sha256(args.ibm_model), "Frozen source or IBM model differs")
    for name, digest in lock["prior_evidence_sha256"].items():
        require(sha256(PRIOR / name) == digest, f"Prior evidence changed: {name}")
    for name, digest in lock["amount_sidecar_sha256"].items():
        require(sha256(args.run / "features" / name) == digest, f"Sidecar changed: {name}")
    for name in ("target_graph", "target_amount"):
        require(sha256(args.run / f"{name}.txt") == lock["models"][name]["sha256"], f"Model changed: {name}")
    require(set(seal["methods"]) == set(METHODS), "Frozen method names differ")
    return lock, seal


def error_counts(labels, admitted, reasons, details):
    subsets = {"true_positive": labels & admitted, "false_positive": ~labels & admitted,
               "false_negative": labels & ~admitted}
    breakdown = {}
    for outcome, mask in subsets.items():
        breakdown[outcome] = {
            name: int(np.count_nonzero(mask & ((reasons & (1 << bit)) != 0)))
            for bit, name in enumerate(REASONS)
        }
        breakdown[outcome]["no_graph_reason"] = int(np.count_nonzero(mask & (reasons == 0)))
    by_typology = {}
    for position, (_, typology) in details.items():
        counts = by_typology.setdefault(typology, {"positives": 0, "admitted": 0})
        counts["positives"] += 1
        counts["admitted"] += int(admitted[position])
    return breakdown, dict(sorted(by_typology.items()))


def evaluate(args, manifest, schema, features, rows, ranges):
    require(args.out is not None and not args.out.exists(), "Select a fresh aggregate output path")
    lock, seal = load_verified_run(args, ranges)
    comparison = slice(*ranges["comparison"])
    selected_rows = rows[comparison]
    timestamps = selected_rows["timestamp"]
    _, _, endpoints_all = extra_inputs(args.run / "features", len(rows))
    endpoints = endpoints_all[comparison]
    reasons = reason_mask(features[comparison], schema["feature_columns"], endpoints)
    loaded, decisions = {}, {}
    for method in METHODS:
        paths = {}
        for name, part in seal["methods"][method].items():
            path = args.run / part["filename"]
            require(path.parent == args.run and sha256(path) == part["sha256"], f"Seal differs: {method} {name}")
            paths[name] = path
        scores, admitted = (np.load(paths[name], mmap_mode="r", allow_pickle=False)
                            for name in ("scores", "admissions"))
        require(scores.shape == admitted.shape == timestamps.shape and scores.dtype == np.float64 and
                admitted.dtype == np.bool_, "Scored shape or dtype differs")
        threshold = lock["thresholds"][method]["threshold"]
        eligible = scores >= threshold if threshold is not None else np.zeros(len(scores), dtype=np.bool_)
        require(np.array_equal(causal_admissions(scores, timestamps, threshold, CAP), admitted),
                f"Queue does not reproduce: {method}")
        queues = read_json(paths["cases"])
        require(queues == review_cases(timestamps, endpoints, scores, admitted, reasons, lock["case_budget"]),
                f"Case decisions do not reproduce: {method}")
        loaded[method] = scores, queues
        decisions[method] = eligible, admitted

    print("Reproduced every sealed transaction and case decision. Joining comparison labels.", flush=True)
    labels, details, earlier = read_verified_labels(args.archive, rows, schema["payment_format_codes"],
                                                    manifest["source"], comparison.start)
    require(earlier == sum(lock["warmup_train_validation_positive_counts"].values()) and
            earlier + int(labels.sum()) == 9_873, "Label totals disagree with confirmed archive audit")
    summary, daily = daily_results(timestamps, labels, decisions, CAP)
    results = {}
    for method, (scores, queues) in loaded.items():
        eligible, admitted = decisions[method]
        result = strata_metrics(scores, labels, eligible, admitted, selected_rows["payment_format"],
                                schema["payment_format_codes"])
        breakdown, typology = error_counts(labels, admitted, reasons, details)
        require(result["all"]["causal_daily_cap"]["alerts"] == sum(day[method]["alerts"] for day in daily)
                and all(day[method]["alerts"] == min(CAP, day[method]["eligible"]) for day in daily),
                "Daily counts do not reconcile")
        results[method] = {
            "transaction_metrics": result, "case_comparison": case_metrics(queues, labels, timestamps),
            "errors_by_observed_reason": breakdown, "positive_typology_recall": typology,
            "positive_rows_below_cutoff": int(np.count_nonzero(labels & ~eligible)),
            "positive_rows_excluded_by_daily_cap": int(np.count_nonzero(labels & eligible & ~admitted)),
        }
    require(lock["prior_release_sha256"] == release_hashes(), "Release status changed during evaluation")
    write_json_new(args.out, {
        "scope": "Exploratory retrospective development, all comparison outcomes previously examined in Phase 4",
        "ranges": ranges, "comparison_days": len(daily), "compared_rows": len(labels),
        "positives": int(labels.sum()), "prevalence": float(labels.mean()),
        "lock_sha256": seal["lock_sha256"], "seal_sha256": sha256(args.run / "seal.json"),
        "daily_summary": summary, "daily": daily, "methods": results, "release_verified": True,
    })
    print(f"Evaluated {len(labels):,} comparison rows and {int(labels.sum()):,} positives on {len(daily)} UTC dates.",
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "evaluate"))
    for name in ("bundle", "archive", "ibm-model", "run"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    args.run = args.run.resolve()
    protocol = read_json(HERE / "protocol.json")
    manifest, schema, features, rows = load_bundle(args.bundle)
    require(manifest["source"]["dataset"] == "saml-d-v2" and len(rows) == SAML_STOP and
            protocol["daily_transaction_cap"] == CAP, "Dataset or cap differs")
    ranges = split_ranges(rows, protocol)
    if args.stage == "freeze":
        freeze(args, manifest, schema, features, rows, protocol, ranges)
    else:
        evaluate(args, manifest, schema, features, rows, ranges)


if __name__ == "__main__":
    main()
