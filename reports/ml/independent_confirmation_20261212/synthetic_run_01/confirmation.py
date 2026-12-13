"""Register, score feature-only transactions, and evaluate a fresh synthetic source."""

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import os
import subprocess
import sys

import lightgbm as lgb
import numpy as np

from generate import CRYPTO, LABEL_HEADER, DAY, save, sha

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SHARED = REPO / "experimental/samldtransfer"
APPROACH = REPO / "reports/ml/approach_comparison_20261212"
VERIFICATION = HERE.parent / "model_verification.json"
ADAPTER = APPROACH / "derive.go"
METHODS = ("target_graph", "target_amount")
SUBGROUPS = ("Cheque", "Credit Card", "Cross-border")
sys.path.insert(0, str(SHARED))

from eval import average_precision, date_string, operating_metrics, strata_metrics  # noqa: E402
from transfer_protocol import CAP, ROW_DTYPE, causal_admissions  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def protected(verification):
    for name, digest in verification["release_sha256_verified"].items():
        path = REPO / name
        release = read(path)
        require(sha(path) == digest and release["release_status"] == "manual_review_only" and
                release["automated_actions_allowed"] is False, f"Release changed: {name}")


def inputs(model_dir):
    verify = read(VERIFICATION)
    protected(verify)
    prior = read(APPROACH / "model_lock.json")
    require(sha(APPROACH / "model_lock.json") == verify["retrospective_lock_sha256"], "Saved model lock changed")
    models = {}
    for method in METHODS:
        recorded = verify["verified_models"][method]
        model_path = model_dir / f"{method}.txt"
        require(sha(model_path) == recorded["sha256"] == prior["models"][method]["sha256"], f"Model hash differs: {method}")
        require(recorded["threshold"] == prior["thresholds"][method]["threshold"], f"Cutoff differs: {method}")
        models[method] = {k: recorded[k] for k in ("sha256", "threshold", "feature_columns_in_order", "trees")}
    return verify, models


def code_hashes(verify):
    hashes = {str(path.relative_to(REPO)): sha(path)
              for path in (HERE/"confirmation.py", HERE/"generate.py", HERE/"design.json",
                           HERE.parent/"protocol.md", VERIFICATION)}
    for name, digest in verify["retrospective_code_sha256_verified"].items():
        require(sha(REPO/name) == digest, f"Frozen dependency differs: {name}")
        hashes[name] = digest
    for path in (SHARED/"features.go", SHARED/"inputs.go", SHARED/"output.go", SHARED/"cmd/sharedgraph/main.go"):
        hashes[str(path.relative_to(REPO))] = sha(path)
    return hashes


def register(run, model_dir):
    verify, models = inputs(model_dir)
    design = read(HERE/"design.json")
    require(design["daily_cap"] == CAP == verify["daily_transaction_cap"], "Unexpected daily cap")
    require(design["warmup_days"] >= 1, "Warmup must be at least 24 hours")
    save(run/"registration.json", {
        "design_sha256": sha(HERE/"design.json"), "generator_sha256": sha(HERE/"generate.py"),
        "code_sha256": code_hashes(verify), "models": models,
        "schema_sha256": verify["retrospective_shared_schema_sha256"], "daily_transaction_cap": CAP,
        "evaluation_start_utc": "2025-01-02T00:00:00+00:00", "evaluation_stop_utc": "2025-02-01T00:00:00+00:00",
        "evidence_scope": "One synthetic cross-generator confirmation with a fixed new seed. Scenario families may overlap with earlier benchmark concepts.",
        "label_custody": "Outcome encryption and key in a separate private directory. Scorer receives no key or labeled rows.",
    })


def check_registration(run, model_dir):
    verify, models = inputs(model_dir)
    registration = read(run/"registration.json")
    require(registration["code_sha256"] == code_hashes(verify) and registration["models"] == models, "Registration differs")
    data = read(run/"dataset.json")
    require(data["registration_sha256"] == sha(run/"registration.json"), "Dataset registration differs")
    require(data["features_archive_sha256"] != verify["retrospective_source_archive_sha256"], "Source archive reused")
    require(sha(run/"features.zip") == data["features_archive_sha256"] and
            sha(run/"outcomes.enc") == data["sealed_outcomes_sha256"], "Source or encrypted outcome hash changed")
    return registration, data


def build_features(run, data):
    archive, bundle, amounts = run/"features.zip", run/"graph", run/"amount"
    subprocess.run([
        "go", "build", "-buildvcs=false", "-o", str(run/"graph_replay"),
        "./experimental/samldtransfer/cmd/sharedgraph",
    ], cwd=REPO, check=True)
    subprocess.run([
        str(run/"graph_replay"), "-dataset", "saml-d-v2", "-input", str(archive),
        "-archive-sha256", data["features_archive_sha256"], "-csv-sha256", data["features_csv_sha256"],
        "-rows", str(data["rows"]), "-out-dir", str(bundle),
    ], cwd=REPO, check=True)

    # Compile the existing extractor against the registered source pins.
    source = ADAPTER.read_text()
    replacements = {
        "7fff01cf6f8ed5f079489f4eb83e4cd6cbf0c12f4015363c1a978ccc7319406c": data["features_archive_sha256"],
        "5b71ce2ea7b47fe6f19da1aa151776b04ec74560a852c2c077df91d20b8b4ef9": data["features_csv_sha256"],
        "9504852": str(data["rows"]),
    }
    for before, after in replacements.items():
        require(source.count(before) == 1, "Pinned extractor source constants changed")
        source = source.replace(before, after)
    replacement = run/"derive_adapter.go"
    replacement.write_text(source)
    overlay = run/"go_overlay.json"
    save(overlay, {"Replace": {str(ADAPTER): str(replacement)}})
    subprocess.run([
        "go", "build", "-buildvcs=false", "-overlay", str(overlay), "-o", str(run/"amount_replay"),
        "./reports/ml/approach_comparison_20261212",
    ], cwd=REPO, check=True)
    subprocess.run([
        str(run/"amount_replay"), "-archive", str(archive), "-bundle", str(bundle), "-out", str(amounts),
    ], cwd=REPO, check=True)


def verified_rows(run, registration, data):
    graph_dir = run/"graph"
    manifest = read(graph_dir/"manifest.json")
    meta = read(run/"amount/metadata.json")
    require(manifest["source"]["source_csv_sha256"] == meta["source_csv_sha256"] == data["features_csv_sha256"]
            and manifest["source"]["source_archive_sha256"] == data["features_archive_sha256"], "Feature source lineage differs")
    require(manifest["feature_shape"] == [data["rows"], 33] and meta["rows"] == data["rows"], "Feature dimensions differ")
    for key, filename in (("features_f32", "features.f32"), ("rows_bin", "rows.bin"), ("schema_json", "schema.json")):
        artifact = graph_dir/filename
        require(artifact.stat().st_size == manifest[key]["bytes"] and sha(artifact) == manifest[key]["sha256"],
                f"Feature bundle hash differs: {filename}")
    require(manifest["schema_json"]["sha256"] == registration["schema_sha256"], "Graph schema differs")
    rows = np.memmap(graph_dir/"rows.bin", mode="r", dtype=ROW_DTYPE, shape=(data["rows"],))
    require(np.array_equal(rows["source_row"], np.arange(len(rows))) and
            np.all(rows["timestamp"][1:] >= rows["timestamp"][:-1]), "Event order differs")
    start = data["warmup_rows"]
    T = data["evaluation_start_inclusive"]
    require(T == int(np.datetime64(registration["evaluation_start_utc"].removesuffix("+00:00"), "s").astype(np.int64))
            and data["evaluation_stop_exclusive"] == int(np.datetime64(
                registration["evaluation_stop_utc"].removesuffix("+00:00"), "s").astype(np.int64)),
            "Observed window differs from the registered window")
    require(T - int(rows[0]["timestamp"]) >= DAY and rows[start-1]["timestamp"] < T <= rows[start]["timestamp"] and
            rows[-1]["timestamp"] < data["evaluation_stop_exclusive"], "Warmup or evaluation bounds differ")
    return rows[start:], read(graph_dir/"schema.json"), meta


def score(run, model_dir):
    require(not (run/"seal.json").exists(), "Scores already sealed")
    registration, data = check_registration(run, model_dir)
    min_pos = read(HERE/"design.json")["minimum_positive_support_each"]
    for fmt in SUBGROUPS[:2]:
        segment = data["positive_support"][fmt]
        require(segment["positives"] >= min_pos and segment["positive_utc_days"] > 1 and
                segment["scenario_instances"] > 1, f"Insufficient aggregate outcome support for {fmt}")
    build_features(run, data)
    rows, schema, amount_meta = verified_rows(run, registration, data)
    graph = np.memmap(run/"graph/features.f32", mode="r", dtype="<f4", shape=(data["rows"], 33))[data["warmup_rows"]:]
    extra_names = amount_meta["amount_columns"]
    extra_path = run/"amount/amount.f32"
    require(extra_path.stat().st_size == data["rows"] * len(extra_names) * 4, "Amount feature size differs")
    amounts = np.memmap(extra_path, mode="r", dtype="<f4", shape=(data["rows"], len(extra_names)))[data["warmup_rows"]:]
    require(np.all(np.isfinite(graph)) and not np.any(np.isinf(amounts)), "Nonfinite feature outside permitted missing values")

    results = {}
    for method in METHODS:
        info = registration["models"][method]
        booster = lgb.Booster(model_file=str(model_dir/f"{method}.txt"))
        names = schema["feature_columns"] + (extra_names if method == "target_amount" else [])
        require(names == info["feature_columns_in_order"] == booster.feature_name() and
                booster.num_trees() == info["trees"], f"Model predictor order differs: {method}")
        matrix = np.column_stack((graph, amounts)) if method == "target_amount" else graph
        scores = booster.predict(matrix, num_threads=4)
        admitted = causal_admissions(scores, rows["timestamp"], info["threshold"], CAP)
        scores_path, decisions_path = run/f"{method}_scores.npy", run/f"{method}_admitted.npy"
        np.save(scores_path, scores, allow_pickle=False)
        np.save(decisions_path, admitted, allow_pickle=False)
        results[method] = {"scores_sha256": sha(scores_path), "admissions_sha256": sha(decisions_path)}
        print(f"{method}: {len(scores):,} rows scored, {int(admitted.sum()):,} alerts", flush=True)

    save(run/"seal.json", {
        "registration_sha256": sha(run/"registration.json"), "dataset_sha256": sha(run/"dataset.json"),
        "verified_input_sha256": {name: sha(run/name) for name in (
            "graph/manifest.json", "graph/rows.bin", "graph/features.f32", "graph/schema.json",
            "amount/amount.f32", "amount/metadata.json", "derive_adapter.go",
            "graph_replay", "amount_replay",
        )},
        "score_count": len(rows), "methods": results,
        "sealed_outcomes_sha256": data["sealed_outcomes_sha256"],
    })
    print(f"Score seal {sha(run/'seal.json')}", flush=True)


def daily_metrics(timestamps, labels, arrays):
    dates = timestamps//DAY
    endpoints = np.r_[0, np.flatnonzero(dates[1:] != dates[:-1])+1, len(dates)]
    result = []
    for start, stop in zip(endpoints[:-1], endpoints[1:]):
        part = slice(start, stop)
        target = labels[part]
        day = {"utc_day": date_string(dates[start]), "transactions": len(target), "positives": int(target.sum())}
        for method, (scores, eligible, admitted) in arrays.items():
            day[method] = {
                "average_precision": average_precision(scores[part], target),
                "threshold_only": operating_metrics(target, eligible[part]),
                "causal_daily_cap": operating_metrics(target, admitted[part]),
            }
        result.append(day)
    return result


def change(before, after):
    delta = {}
    for key in ("alerts", "true_positives", "false_positives", "precision", "recall"):
        a, b = before[key], after[key]
        delta[key] = None if a is None or b is None else b - a
    return delta


def evaluate(run, model_dir, key):
    registration, data = check_registration(run, model_dir)
    seal_path = run/"seal.json"
    seal = read(seal_path)
    require(seal["registration_sha256"] == sha(run/"registration.json") and
            seal["dataset_sha256"] == sha(run/"dataset.json") and
            seal["sealed_outcomes_sha256"] == data["sealed_outcomes_sha256"], "Seal registration or label hash differs")
    for name, digest in seal["verified_input_sha256"].items():
        require(sha(run/name) == digest, f"Sealed feature artifact differs: {name}")
    rows, schema, meta = verified_rows(run, registration, data)
    codes = rows["payment_format"]
    formats = schema["payment_format_codes"]
    require(len(rows) == seal["score_count"], "Sealed row count differs")
    arrays = {}
    for method in METHODS:
        scores_path, decisions_path = run/f"{method}_scores.npy", run/f"{method}_admitted.npy"
        identity = seal["methods"][method]
        require(sha(scores_path) == identity["scores_sha256"] and sha(decisions_path) == identity["admissions_sha256"],
                f"Score or decision digest differs: {method}")
        scores, admitted = (np.load(path, mmap_mode="r", allow_pickle=False) for path in (scores_path, decisions_path))
        cutoff = registration["models"][method]["threshold"]
        require(scores.shape == admitted.shape == rows.shape and scores.dtype == np.float64 and
                admitted.dtype == np.bool_, "Score or decision shape differs")
        require(np.array_equal(admitted, causal_admissions(scores, rows["timestamp"], cutoff, CAP)),
                f"Causal queue differs: {method}")
        arrays[method] = scores, scores >= cutoff, admitted

    # Create the one-time join receipt after all scorer artifacts have been verified.
    save(run/"outcome_join_receipt.json", {"score_seal_sha256": sha(seal_path), "sealed_outcomes_sha256": sha(run/"outcomes.enc")})
    payload = subprocess.check_output(CRYPTO + ["-d", "-pass", f"file:{key}", "-in", str(run/"outcomes.enc")])
    require(hashlib.sha256(payload).hexdigest() == data["outcome_commitment_sha256"], "Outcome commitment differs")
    reader = csv.reader(io.StringIO(payload.decode(), newline=""))
    require(tuple(next(reader)) == LABEL_HEADER, "Sealed outcome header differs")
    label_array = np.zeros(len(rows), dtype=np.bool_)
    positive_episodes = {}
    count = 0
    start = data["warmup_rows"]
    for position, record in enumerate(reader):
        row_key, stamp, fmt, label, episode, family = record
        require(position == int(row_key) and label in ("0", "1"), f"Invalid outcome row key at {position}")
        count += 1
        if position < start:
            require(label == "0" and int(stamp) < data["evaluation_start_inclusive"], "Warmup outcome is invalid")
            continue
        local = position-start
        require(local < len(rows) and position == rows["source_row"][local] and
                int(stamp) == rows["timestamp"][local] and fmt == formats[codes[local]],
                f"Outcome alignment differs at source row {position}")
        label_array[local] = label == "1"
        if label == "1":
            require(episode and family, "Positive transaction lacks scenario identity")
            positive_episodes[local] = (episode, family)
    require(count == data["rows"] and sum(data["evaluation_positives_by_format"].values()) == int(label_array.sum()),
            "Outcome totals disagree with preregistered source aggregates")
    for group in SUBGROUPS:
        expected = data["evaluation_positives_by_format"][group]
        require(int(np.count_nonzero(label_array & (codes == formats.index(group)))) == expected, "Format support differs")

    metrics = {method: strata_metrics(scores, label_array, eligible, admitted, codes, formats)
               for method, (scores, eligible, admitted) in arrays.items()}
    daily = daily_metrics(rows["timestamp"], label_array, arrays)
    require(len(daily) == read(HERE/"design.json")["evaluation_days"], "Unexpected number of days")
    for method in METHODS:
        cap = metrics[method]["all"]["causal_daily_cap"]
        for name in ("alerts", "true_positives", "false_positives"):
            require(sum(day[method]["causal_daily_cap"][name] for day in daily) == cap[name],
                    "Daily evaluation figures disagree")
    changes = {group: change(metrics["target_graph"][group]["causal_daily_cap"],
                             metrics["target_amount"][group]["causal_daily_cap"])
               for group in ("all", *SUBGROUPS)}
    overall = changes["all"]
    replicated = (overall["true_positives"] > 0 and overall["recall"] > 0 and overall["precision"] >= 0
                  if overall["precision"] is not None else None)

    def concentration(selected):
        positions = np.flatnonzero(selected & label_array)
        episodes = Counter(positive_episodes[pos][0] for pos in positions)
        return {
            "positive_transactions": len(positions), "scenario_instances": len(episodes),
            "largest_scenario_instance_count": max(episodes.values(), default=0),
            "by_scenario_family": dict(Counter(positive_episodes[pos][1] for pos in positions)),
            "by_utc_day": dict(Counter(date_string(rows["timestamp"][pos]//DAY) for pos in positions)),
            "by_format": dict(Counter(formats[codes[pos]] for pos in positions)),
        }

    graph_decisions, amount_decisions = (arrays[method][2] for method in METHODS)
    protected(read(VERIFICATION))
    save(run/"evaluation.json", {
        "registration_sha256": sha(run/"registration.json"), "seal_sha256": sha(seal_path),
        "encrypted_outcomes_verified": True, "outcome_rows_joined": len(rows),
        "positive_count": int(label_array.sum()), "metadata": data, "amount_metadata": meta,
        "evaluation": metrics, "by_utc_day": daily, "amount_minus_graph": changes,
        "gain_replicated_at_frozen_policy": replicated,
        "paired_detections": {
            "both": concentration(graph_decisions & amount_decisions),
            "amount_only": concentration(amount_decisions & ~graph_decisions),
            "graph_only": concentration(graph_decisions & ~amount_decisions),
        },
        "release_status": "manual_review_only", "automated_actions_allowed": False,
    })


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("register", "score", "evaluate"))
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--key", type=Path)
    args = parser.parse_args()
    if args.stage == "evaluate":
        require(args.key is not None, "Evaluation requires the label custody key")
        evaluate(args.run.resolve(), args.model_dir, args.key)
    else:
        require(args.key is None, "Register and score must have no label key")
        {"register": register, "score": score}[args.stage](args.run.resolve(), args.model_dir)
