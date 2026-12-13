"""Fit amount availability and relative amount controls for retrospective diagnosis."""

import argparse
import os
from pathlib import Path
import sys

import numpy as np

from diagnose import APPROACH, CAP, MODELS, SYNTHETIC, load, ranking_decisions, require, strata_metrics
from diagnose import sha256, synthesised_labels, verify_file, write_json_new
from transfer_protocol import ROW_DTYPE, causal_admissions, load_bundle
from eval import read_verified_labels

sys.path.insert(0, str(APPROACH))
from compare import development_labels, fit, predict, release_hashes  # noqa: E402
from train import select_threshold  # noqa: E402


CONTROLS = ("graph_with_availability", "graph_with_relative_amounts")


def control_columns(data, monetary, graph_names, amount_names, variant):
    if variant == "graph_with_availability":
        return np.column_stack((data, np.isfinite(monetary))), graph_names + ["available_" + name for name in amount_names]
    columns = [2, 4, 5]
    return np.column_stack((data, monetary[:, columns])), graph_names + [amount_names[i] for i in columns]


def scoring_inputs(args, previous):
    source, schema, x, rows = load_bundle(args.bundle)
    verify_file(args.earlier_run/"lock.json", sha256(APPROACH/"model_lock.json"))
    source_digest = previous["amount_sidecar_sha256"]["amount.f32"]
    amount_path = args.earlier_run/"features/amount.f32"
    verify_file(amount_path, source_digest)
    money = np.memmap(amount_path, mode="r", dtype="<f4", shape=(len(rows), 6))

    synth_manifest = load(args.synthetic/"dataset.json")
    verify_file(args.synthetic/"seal.json", sha256(SYNTHETIC/"score_seal.json"))
    seal = load(args.synthetic/"seal.json")
    verify_file(args.synthetic/"dataset.json", seal["dataset_sha256"])
    for name in ("graph/rows.bin", "graph/schema.json", "graph/features.f32", "amount/amount.f32", "amount/metadata.json"):
        verify_file(args.synthetic/name, seal["verified_input_sha256"][name])
    withhold = synth_manifest["warmup_rows"]
    shape = (synth_manifest["rows"], 33)
    synth_x = np.memmap(args.synthetic/"graph/features.f32", mode="r", dtype="<f4", shape=shape)[withhold:]
    synth_money = np.memmap(args.synthetic/"amount/amount.f32", mode="r", dtype="<f4", shape=(shape[0], 6))[withhold:]
    synth_rows = np.memmap(args.synthetic/"graph/rows.bin", mode="r", dtype=ROW_DTYPE, shape=(shape[0],))[withhold:]
    synth_schema = load(args.synthetic/"graph/schema.json")
    require(schema == synth_schema, "Schema differs between benchmark populations")
    require(load(args.synthetic/"amount/metadata.json")["amount_columns"] ==
            previous["amount_metadata"]["amount_columns"], "Monetary features differ between populations")
    return source, schema, (x, money, rows), (synth_x, synth_money, synth_rows)


def policy_evaluation(scores, labels, rows, formats, cutoff):
    time, codes = rows["timestamp"], rows["payment_format"]
    eligible = scores >= cutoff if cutoff is not None else np.zeros(len(rows), dtype=bool)
    policies = {
        "first_eligible": causal_admissions(scores, time, cutoff, CAP),
        "hourly_all_scores": ranking_decisions(scores, time, None, 1)[0],
        "daily_all_scores": ranking_decisions(scores, time, None, 24)[0],
    }
    return {name: strata_metrics(scores, labels, eligible, flags, codes, formats)
            for name, flags in policies.items()}


def run(args):
    previous = load(APPROACH/"model_lock.json")
    require(release_hashes() == previous["prior_release_sha256"], "Release values differ")
    source, schema, (graph, money, rows), (synth_graph, synth_money, synth_rows) = scoring_inputs(args, previous)
    train_range, validation_range, comparison_range = (previous["ranges"][name] for name in ("train", "validation", "comparison"))
    validation = slice(*validation_range)
    formats, graph_names = schema["payment_format_codes"], schema["feature_columns"]
    amount_names = previous["amount_metadata"]["amount_columns"]
    outcome = development_labels(args.archive, source["source"], rows, formats, validation.stop)
    require(int(outcome[validation].sum()) == previous["warmup_train_validation_positive_counts"]["validation"],
            "Validation outcomes do not reconcile")

    registration = {
        "scope": "Retrospective diagnosis only",
        "control_features": {
            CONTROLS[0]: "Existing graph features and six indicators of amount feature availability",
            CONTROLS[1]: "Existing graph features, two relative amount features, and prior inflow lag",
        },
        "code_sha256": sha256(Path(__file__)), "prior_lock_sha256": sha256(APPROACH/"model_lock.json"),
        "train_rows": train_range, "validation_rows": validation_range, "comparison_rows": comparison_range,
        "cutoff_policy": "Original Phase 3 search, minimum 50 alerts, prefer 50 percent precision, otherwise validation F1",
    }
    write_json_new(args.run/"registration.json", registration)
    lock, scores = {}, {}
    for variant in CONTROLS:
        data, names = control_columns(graph, money, graph_names, amount_names, variant)
        model_path = args.run/f"{variant}.txt"
        model, complete = fit(data, outcome, names, train_range, validation_range, model_path)
        validation_scores = predict(model, data[validation])
        selection = select_threshold(validation_scores, outcome[validation], rows["timestamp"][validation], CAP, 50, 0.5, 0)
        samld_scores = predict(model, data[slice(*comparison_range)])
        del data
        synthetic_data, _ = control_columns(synth_graph, synth_money, graph_names, amount_names, variant)
        synthetic_scores = predict(model, synthetic_data)
        for dataset, vector in (("samld_retrospective", samld_scores), ("synthetic", synthetic_scores)):
            score_path = args.run/f"{variant}_{dataset}_scores.npy"
            np.save(score_path, vector, allow_pickle=False)
            complete[f"{dataset}_score_sha256"] = sha256(score_path)
        lock[variant] = {**complete, "cutoff_selection": selection}
        scores[variant] = samld_scores, synthetic_scores
        print(f"{variant}: {complete['best_iteration']} trees; validation AP {complete['validation_average_precision']:.6f}", flush=True)
    write_json_new(args.run/"control_lock.json", lock)

    samld, _, _ = read_verified_labels(args.archive, rows, formats, source["source"], comparison_range[0])
    synth = synthesised_labels(args.synthetic, synth_rows, formats, args.key)
    results = {}
    for name, (samld_scores, synth_scores) in scores.items():
        cutoff = lock[name]["cutoff_selection"]["threshold"]
        results[name] = {
            "samld_retrospective": policy_evaluation(samld_scores, samld, rows[slice(*comparison_range)], formats, cutoff),
            "synthetic": policy_evaluation(synth_scores, synth, synth_rows, formats, cutoff),
        }
    require(release_hashes() == previous["prior_release_sha256"], "Release values changed")
    write_json_new(args.output, {
        **registration, "locks": lock, "comparison": results,
        "populations": {"samld_retrospective": {"rows": len(samld), "positives": int(samld.sum())},
                        "synthetic": {"rows": len(synth), "positives": int(synth.sum())}},
    })


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    for item in ("bundle", "archive", "earlier-run", "synthetic", "key", "run", "output"):
        cli.add_argument("--"+item, required=True, type=Path)
    run(cli.parse_args())
