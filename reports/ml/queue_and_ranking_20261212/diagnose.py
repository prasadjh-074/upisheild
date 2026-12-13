"""Compare review scheduling policies using frozen scores on previously examined populations."""

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ML = HERE.parent
APPROACH = ML / "approach_comparison_20261212"
SYNTHETIC = ML / "independent_confirmation_20261212/synthetic_run_01"
SHARED = REPO / "experimental/samldtransfer"
sys.path.insert(0, str(SHARED))

from eval import average_precision, read_verified_labels, strata_metrics  # noqa: E402
from transfer_protocol import CAP, ROW_DTYPE, causal_admissions, load_bundle, sha256, write_json_new  # noqa: E402

sys.path.insert(0, str(SYNTHETIC))
from generate import CRYPTO, LABEL_HEADER  # noqa: E402


DAY = 86400
HOUR = 3600
MODELS = ("target_graph", "target_amount")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_bytes())


def verify_file(path, expected):
    require(sha256(path) == expected, f"Checksum mismatch for {path.name}")


def ranking_decisions(scores, times, cutoff, hours_per_window):
    """Rank at a known UTC checkpoint, with unused quota carried within the day."""
    window = hours_per_window * HOUR
    buckets = times // window
    ends = np.r_[0, np.flatnonzero(buckets[1:] != buckets[:-1]) + 1, len(times)]
    admitted = np.zeros(len(times), dtype=bool)
    delays = np.zeros(len(times), dtype=np.uint32)
    last_day, used = -1, 0
    for start, stop in zip(ends[:-1], ends[1:]):
        release = int(buckets[start]+1) * window
        day = (release-1)//DAY
        if day != last_day:
            last_day, used = day, 0
        capacity = CAP * (release-day*DAY)//DAY - used
        if capacity == 0:
            continue
        candidates = np.arange(start, stop) if cutoff is None else (
            start + np.flatnonzero(scores[start:stop] >= cutoff)
        )
        # Stable sorting breaks equal scores by original source row.
        picked = candidates[np.argsort(-scores[candidates], kind="stable")[:capacity]]
        admitted[picked] = True
        delays[picked] = release - times[picked]
        used += len(picked)
    return admitted, delays


def rank_policies(scores, times, cutoff, frozen):
    first = causal_admissions(scores, times, cutoff, CAP)
    require(np.array_equal(first, frozen), "Existing frozen queue does not reproduce")
    return {
        "first_eligible": (first, np.zeros(len(times), dtype=np.uint32)),
        "hourly_cutoff": ranking_decisions(scores, times, cutoff, 1),
        "hourly_all_scores": ranking_decisions(scores, times, None, 1),
        "daily_cutoff": ranking_decisions(scores, times, cutoff, 24),
        "daily_all_scores": ranking_decisions(scores, times, None, 24),
    }


def stats(values):
    return {"median": float(np.median(values)), "p90": float(np.percentile(values, 90)),
            "max": float(np.max(values))} if len(values) else None


def summarized(rows, formats, labels, scores, cutoff, policies, amount_features):
    timestamps, codes = rows["timestamp"], rows["payment_format"]
    eligible = scores >= cutoff
    row_days = timestamps//DAY
    last_day = np.unique(row_days)
    day_ends = np.r_[0, np.flatnonzero(row_days[1:] != row_days[:-1])+1, len(rows)]
    report = {}
    for name,(admitted,delay) in policies.items():
        by_day = [
            {"utc_day": int(day), "alerts": int(admitted[left:right].sum()),
             "true_positives": int(np.count_nonzero(admitted[left:right] & labels[left:right]))}
            for day,left,right in zip(last_day,day_ends[:-1],day_ends[1:])
        ]
        require(all(day["alerts"] <= CAP for day in by_day), "A policy exceeded the daily limit")
        if name.startswith("hourly"):
            require(not admitted.any() or int(np.max(delay[admitted])) <= HOUR, "Hourly delay exceeded a window")
        # Threshold-only evidence stays meaningful even when a ranking policy admits below the cutoff.
        results = strata_metrics(scores, labels, eligible, admitted, codes, formats)
        report[name] = {
            "metrics": results, "max_alerts_per_day": max(day["alerts"] for day in by_day),
            "days_with_true_positive": sum(day["true_positives"] > 0 for day in by_day),
            "delay_seconds_all_alerts": stats(delay[admitted]),
            "delay_seconds_true_positives": stats(delay[admitted & labels]),
            "below_cutoff_alerts": int(np.count_nonzero(admitted & ~eligible)),
            "daily_counts": by_day,
        }
    availability = np.isfinite(amount_features)
    amount_subgroups = {}
    for name, mask in (
        ("available_any_amount_feature", np.any(availability, axis=1)),
        ("no_amount_features_available", ~np.any(availability, axis=1)),
        ("available_prior_inflow_ratio", availability[:, 4]),
        ("missing_prior_inflow_ratio", ~availability[:, 4]),
    ):
        support = int(labels[mask].sum())
        amount_subgroups[name] = {
            "transactions": int(mask.sum()), "positives": support,
            "average_precision": average_precision(scores[mask], labels[mask]),
            "prevalence": support / int(mask.sum()) if mask.any() else None,
        }
    return {"policies": report, "amount_observability_strata": amount_subgroups}


def synthesised_labels(run, rows, formats, key):
    manifest = load(run/"dataset.json")
    seal = load(run/"seal.json")
    receipt = load(run/"outcome_join_receipt.json")
    require(sha256(run/"seal.json") == receipt["score_seal_sha256"], "No verified prior outcome join receipt")
    verify_file(run/"outcomes.enc", seal["sealed_outcomes_sha256"])
    outcome_bytes = subprocess.check_output(CRYPTO+["-d", "-pass", f"file:{key}", "-in", str(run/"outcomes.enc")])
    require(hashlib.sha256(outcome_bytes).hexdigest() == manifest["outcome_commitment_sha256"], "Outcome commitment differs")
    reader = csv.reader(io.StringIO(outcome_bytes.decode(), newline=""))
    require(tuple(next(reader)) == LABEL_HEADER, "Outcome schema differs")
    labels = np.zeros(len(rows), dtype=bool)
    start = manifest["warmup_rows"]
    count = 0
    for position, (key_row, stamp, fmt, label, _, _) in enumerate(reader):
        count += 1
        require(int(key_row) == position and label in ("0", "1"), "Invalid outcome row")
        if position >= start:
            index = position - start
            require(position == rows["source_row"][index] and int(stamp) == rows["timestamp"][index] and
                    fmt == formats[rows["payment_format"][index]], "Synthetic row alignment differs")
            labels[index] = label == "1"
    require(count == manifest["rows"] and int(labels.sum()) == sum(manifest["evaluation_positives_by_format"].values()),
            "Synthetic outcome totals differ")
    return labels


def study(args, kind):
    synthetic = kind == "synthetic"
    run = args.synthetic if synthetic else args.samld_run
    recorded = SYNTHETIC if synthetic else APPROACH
    verify_file(run/"seal.json", sha256(recorded/"score_seal.json"))
    seal = load(run/"seal.json")
    prior = load(recorded/"evaluation.json")
    if synthetic:
        source = load(run/"dataset.json")
        verify_file(run/"dataset.json", seal["dataset_sha256"])
        for name in ("graph/rows.bin", "graph/schema.json", "amount/amount.f32"):
            verify_file(run/name, seal["verified_input_sha256"][name])
        source_rows = np.memmap(run/"graph/rows.bin", dtype=ROW_DTYPE, mode="r", shape=(source["rows"],))
        schema = load(run/"graph/schema.json")
        start = source["warmup_rows"]
        cutoff_lock = load(recorded/"registration.json")["models"]
        amount_file = run/"amount/amount.f32"
    else:
        source, schema, matrix, source_rows = load_bundle(args.samld_bundle)
        del matrix
        verify_file(run/"lock.json", seal["lock_sha256"])
        prior_lock = load(run/"lock.json")
        start = seal["comparison"][0]
        require(seal["comparison"][1] == len(source_rows), "Comparison row end differs")
        cutoff_lock = prior_lock["thresholds"]
        amount_file = run/"features/amount.f32"
        verify_file(amount_file, prior_lock["amount_sidecar_sha256"]["amount.f32"])

    amount_features = np.memmap(amount_file, dtype="<f4", mode="r", shape=(len(source_rows), 6))[start:]
    rows = source_rows[start:]
    prepared = {}
    for method in MODELS:
        entries = seal["methods"][method]
        if synthetic:
            path, admission_path = run/f"{method}_scores.npy", run/f"{method}_admitted.npy"
            score_hash, admission_hash = entries["scores_sha256"], entries["admissions_sha256"]
        else:
            path, admission_path = run/entries["scores"]["filename"], run/entries["admissions"]["filename"]
            score_hash, admission_hash = entries["scores"]["sha256"], entries["admissions"]["sha256"]
        verify_file(path, score_hash)
        verify_file(admission_path, admission_hash)
        scores = np.load(path, mmap_mode="r", allow_pickle=False)
        frozen = np.load(admission_path, mmap_mode="r", allow_pickle=False)
        require(scores.shape == frozen.shape == rows.shape, "Frozen arrays are misaligned")
        cutoff = cutoff_lock[method]["threshold"]
        prepared[method] = (scores, cutoff, rank_policies(scores, rows["timestamp"], cutoff, frozen))
    print(f"{kind}: prepared all label-free decisions for {len(rows):,} rows", flush=True)
    formats = schema["payment_format_codes"]
    if synthetic:
        labels = synthesised_labels(run, rows, formats, args.synthetic_key)
    else:
        labels, _, _ = read_verified_labels(args.samld_archive, source_rows, formats, source["source"], start)
        require(int(labels.sum()) == prior["positives"], "SAML-D comparison outcome count differs")

    results = {}
    for method, (scores, cutoff, policies) in prepared.items():
        report = summarized(rows, formats, labels, scores, cutoff, policies, amount_features)
        if synthetic:
            expected = prior["evaluation"][method]["all"]["causal_daily_cap"]
        else:
            expected = prior["methods"][method]["transaction_metrics"]["all"]["causal_daily_cap"]
        require(report["policies"]["first_eligible"]["metrics"]["all"]["causal_daily_cap"] == expected,
                "Recomputed original metrics differ")
        results[method] = report
    return {
        "transactions": len(rows), "positives": int(labels.sum()),
        "prevalence": float(labels.mean()), "prior_score_seal_sha256": sha256(run/"seal.json"),
        "methods": results,
    }


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    for item in ("samld-run", "samld-bundle", "samld-archive", "synthetic", "synthetic-key", "out"):
        cli.add_argument(f"--{item}", required=True, type=Path)
    args = cli.parse_args()
    result = {
        "scope": "Retrospective queue comparison with exact frozen scores and previously examined outcomes",
        "daily_alert_cap": CAP,
        "policy_definitions": {
            "first_eligible": "Immediate chronological admissions at frozen cutoff",
            "hourly_cutoff": "Rank the finished UTC hour at its close above the frozen cutoff. Unused hourly slots accrue within the day.",
            "hourly_all_scores": "Rank the finished UTC hour at its close across all scores. Unused hourly slots accrue within the day.",
            "daily_cutoff": "Rank the finished UTC day at its close above the frozen cutoff.",
            "daily_all_scores": "Rank the finished UTC day at its close across all scores.",
        },
        "populations": {kind: study(args, kind) for kind in ("synthetic", "samld_retrospective")},
    }
    write_json_new(args.out,result)
