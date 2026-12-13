"""Check learnability on later days of the already examined synthetic generator."""

import argparse
from pathlib import Path
import os
import subprocess

import numpy as np

from amount_controls import fit, policy_evaluation, predict, release_hashes, select_threshold
from compare import EDGE_DTYPE, reason_mask, REASONS
from diagnose import CAP, DAY, ROW_DTYPE, SYNTHETIC, load, require, sha256
from diagnose import synthesised_labels, verify_file, write_json_new
from eval import date_string, wilson


FROZEN = ("target_graph", "target_amount")
LOCAL = ("local_graph", "local_amount", "local_amount_and_patterns")
START_DAYS = (10, 15, 20, 25)
VAL_DAYS = 2
EVAL_DAYS = 5


def verify_features(source, destination):
    catalog = load(source/"dataset.json")
    verify_file(source/"seal.json", sha256(SYNTHETIC/"score_seal.json"))
    seal = load(source/"seal.json")
    verify_file(source/"dataset.json", seal["dataset_sha256"])
    verify_file(source/"features.zip", catalog["features_archive_sha256"])
    for name,digest in seal["verified_input_sha256"].items():
        verify_file(source/name, digest)

    reproduced = destination/"amount_replay"
    subprocess.run([str(source/"amount_replay"), "-archive", str(source/"features.zip"),
                    "-bundle", str(source/"graph"), "-out", str(reproduced)], check=True)
    for name in ("amount.f32", "endpoints.bin", "metadata.json"):
        verify_file(reproduced/name, sha256(source/"amount"/name))

    start, size = catalog["warmup_rows"], catalog["rows"]
    rows = np.memmap(source/"graph/rows.bin", dtype=ROW_DTYPE, mode="r", shape=(size,))[start:]
    graph = np.memmap(source/"graph/features.f32", dtype="<f4", mode="r", shape=(size,33))[start:]
    amount = np.memmap(reproduced/"amount.f32", dtype="<f4", mode="r", shape=(size,6))[start:]
    schema = load(source/"graph/schema.json")
    edges = np.memmap(reproduced/"endpoints.bin", dtype=EDGE_DTYPE, mode="r", shape=(size,))[start:]
    mask = reason_mask(graph, schema["feature_columns"], edges)
    signals = np.column_stack([(mask & (1 << i)) != 0 for i in range(len(REASONS))])
    frozen = {}
    lock = load(source/"registration.json")["models"]
    for name in FROZEN:
        p = source/f"{name}_scores.npy"
        verify_file(p, seal["methods"][name]["scores_sha256"])
        frozen[name] = (np.load(p, mmap_mode="r", allow_pickle=False), lock[name]["threshold"])
    return catalog, schema, rows, graph, amount, signals, frozen


def bounds(rows, catalog):
    start = catalog["evaluation_start_inclusive"]
    require(catalog["evaluation_stop_exclusive"] == start + 30*DAY, "Unexpected source clock")
    indices = np.searchsorted(rows["timestamp"], start + np.arange(31)*DAY)
    require(indices[0] == 0 and indices[-1] == len(rows) and np.all(np.diff(indices) > 0), "Day boundaries differ")
    return indices


def aggregate(folds):
    output = {}
    for method in (*FROZEN, *LOCAL):
        output[method] = {}
        for policy in ("first_eligible", "hourly_all_scores", "daily_all_scores"):
            groups = output[method][policy] = {}
            for label in ("all", "Cheque", "Credit Card", "Cross-border"):
                values = [fold["methods"][method][policy][label] for fold in folds]
                operating = [value["causal_daily_cap"] for value in values]
                sums = {name: sum(item[name] for item in operating) for name in (
                    "transactions", "positives", "alerts", "true_positives", "false_positives", "false_negatives"
                )}
                alerts, positives, tp = (sums[key] for key in ("alerts", "positives", "true_positives"))
                groups[label] = {
                    **sums,
                    "precision": tp / alerts if alerts else None,
                    "recall": tp / positives if positives else None,
                    "precision_wilson_95": wilson(tp, alerts),
                    "recall_wilson_95": wilson(tp, positives),
                    "positive_weighted_average_of_fold_average_precision": (
                        sum(item["positives"] * value["average_precision"] for item,value in zip(operating, values)
                            if value["average_precision"] is not None) / positives if positives else None
                    ),
                }
    return output


def main(args):
    prior_release = load(SYNTHETIC.parent/"model_verification.json")["release_sha256_verified"]
    require(release_hashes() == prior_release, "Release policy or files changed")
    require(not args.output.exists(), "Aggregate report already exists")
    source, schema, rows, graph, amount, patterns, frozen = verify_features(args.synthetic, args.run)
    indices = bounds(rows, source)
    formats = schema["payment_format_codes"]
    graph_names = schema["feature_columns"]
    amount_names = load(args.synthetic/"amount/metadata.json")["amount_columns"]
    combinations = {
        "local_graph": (graph, graph_names),
        "local_amount": (np.column_stack((graph, amount)), graph_names + amount_names),
        "local_amount_and_patterns": (np.column_stack((graph, amount, patterns)),
                                      graph_names + amount_names + ["pattern_"+name.lower() for name in REASONS]),
    }
    protocols = []
    for test_day in START_DAYS:
        point = int(indices[test_day])
        valid_from = int(indices[test_day-VAL_DAYS])
        end = int(indices[test_day+EVAL_DAYS])
        protocols.append({
            "train": [0, valid_from], "validation": [valid_from, point], "evaluation": [point, end],
            "first_utc_day": date_string(rows["timestamp"][point]//DAY),
            "last_utc_day": date_string(rows["timestamp"][end-1]//DAY),
        })
    registration = {
        "earlier_score_seal_sha256": sha256(args.synthetic/"seal.json"),
        "code_sha256": sha256(Path(__file__)),
        "folds": protocols,
        "feature_sets": {m: names for m, (_, names) in combinations.items()},
        "scope": "Retrospective target-generator learnability diagnostic. Simulates complete outcomes available for earlier days.",
        "cutoff_selection": "Prior development policy with minimum 50 validation admissions and preferred minimum 50 percent point precision. Validation F1 fallback.",
    }
    write_json_new(args.run/"registration.json", registration)
    labels = synthesised_labels(args.synthetic, rows, formats, args.key)
    results = []
    for fold_number, fold in enumerate(protocols, 1):
        review = slice(*fold["evaluation"])
        validation = slice(*fold["validation"])
        contiguous_labels = labels[:validation.stop]
        fold_models, metrics = {}, {}
        for name,(scores, cutoff) in frozen.items():
            metrics[name] = policy_evaluation(scores[review], labels[review], rows[review], formats, cutoff)
        for name,(matrix, names) in combinations.items():
            model_path = args.run/f"fold_{fold_number}_{name}.txt"
            model, lock = fit(matrix, contiguous_labels, names, fold["train"], fold["validation"], model_path)
            val_scores = predict(model, matrix[validation])
            cutoff = select_threshold(val_scores, labels[validation], rows["timestamp"][validation], CAP, 50, 0.5, 0)
            scores = predict(model, matrix[review])
            score_path = args.run/f"fold_{fold_number}_{name}_scores.npy"
            np.save(score_path, scores, allow_pickle=False)
            fold_models[name] = {**lock, "threshold_selection": cutoff, "evaluation_scores_sha256": sha256(score_path)}
            metrics[name] = policy_evaluation(scores, labels[review], rows[review], formats, cutoff["threshold"])
        results.append({
            **fold, "model_locks": fold_models, "methods": metrics,
            "evaluation_positives": int(labels[review].sum()),
        })
        print(f"Fold {fold_number} {fold['first_utc_day']} to {fold['last_utc_day']}: "
              f"{int(labels[review].sum())} positives", flush=True)

    require(release_hashes() == prior_release, "Release policy or files changed")
    write_json_new(args.output, {
        "registration": registration, "per_fold": results, "aggregate": aggregate(results),
        "release_hashes": prior_release, "release": "manual_review_only",
    })


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    for item in ("synthetic", "key", "run", "output"):
        cli.add_argument("--"+item, required=True, type=Path)
    main(cli.parse_args())
