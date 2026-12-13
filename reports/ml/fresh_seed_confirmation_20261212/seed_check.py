"""Confirm a fixed target-trained model on two fresh synthetic cohorts."""

import argparse
from datetime import datetime, timedelta
import os
from pathlib import Path
import sys

import lightgbm as lgb
import numpy as np

HERE = Path(__file__).resolve().parent
ML = HERE.parent
REPO = ML.parents[1]
PRIOR = ML/"independent_confirmation_20261212"
COMMON = PRIOR/"synthetic_run_01"
DIAGNOSTICS = ML/"queue_and_ranking_20261212"
sys.path.insert(0, str(COMMON))
sys.path.insert(0, str(DIAGNOSTICS))

from confirmation import build_features, daily_metrics, protected, verified_rows  # noqa: E402
from diagnose import synthesised_labels, verify_file  # noqa: E402
from eval import strata_metrics  # noqa: E402
from generate import save, sha  # noqa: E402
from transfer_protocol import CAP, causal_admissions  # noqa: E402
from confirmation import read, require  # noqa: E402


LOCAL = "local_graph"
REFERENCES = ("target_graph", "target_amount")
METHODS = (LOCAL, *REFERENCES)
CRITERIA = {
    "offline_research_targets": {"precision": 0.10, "recall": 0.20},
    "comparison": "Compare the capped local graph model with both frozen transfer references on the same rows.",
    "support": "At least 50 positives across multiple scenario instances, days, and scenario families for both cheque and credit card.",
    "scope": "Synthetic target-generator performance. Research targets do not alter release policy.",
}


def frozen_models(args):
    models = {}
    models_paths = {LOCAL: args.local_model, **{method: args.reference_dir/f"{method}.txt" for method in REFERENCES}}
    target = read(DIAGNOSTICS/"generator_fit.json")["per_fold"][-1]["model_locks"][LOCAL]
    models[LOCAL] = {
        "sha256": target["sha256"], "threshold": target["threshold_selection"]["threshold"],
        "trees": target["best_iteration"], "feature_columns_in_order": target["feature_columns"],
        "prior_selection": "Final graph-only fold, trained on the first 23 days, validated on days 24 and 25",
    }
    for method in REFERENCES:
        models[method] = read(PRIOR/"model_verification.json")["verified_models"][method]
        models[method].pop("private_artifact", None)
    for method, path in models_paths.items():
        verify_file(path, models[method]["sha256"])
    return models, models_paths


def code_identities():
    earlier = read(COMMON/"registration.json")["code_sha256"]
    for name,digest in earlier.items():
        verify_file(REPO/name, digest)
    extra = [Path(__file__), HERE/"cohorts.json", DIAGNOSTICS/"diagnose.py",
             DIAGNOSTICS/"generator_fit.json", COMMON/"confirmation.py", COMMON/"design.json"]
    return {**earlier, **{str(path.relative_to(REPO)): sha(path) for path in extra}}


def prepare(args):
    release = read(PRIOR/"model_verification.json")
    protected(release)
    models, _ = frozen_models(args)
    original = (COMMON/"generate.py").read_text()
    old_line = '    accounts = [f"run01-{index:05d}" for index in range(config["accounts"])]'
    new_line = '    namespace = config["account_namespace"]\n    accounts = [f"{namespace}-{index:05d}" for index in range(config["accounts"])]'
    require(original.count(old_line)==1, "Generator namespace source differs")
    (args.run/"generate.py").write_text(original.replace(old_line,new_line))
    design = {**read(COMMON/"design.json"), **read(HERE/"cohorts.json")[args.cohort]}
    save(args.run/"design.json", design)

    warmup_start = datetime.fromisoformat(design["clock_start_utc"])
    start = warmup_start + timedelta(days=design["warmup_days"])
    stop = start + timedelta(days=design["evaluation_days"])
    save(args.run/"registration.json", {
        "cohort": args.cohort, "registered_before_generation": True,
        "models": models, "design": design, "criteria": CRITERIA,
        "design_sha256": sha(args.run/"design.json"),
        "generator_sha256": sha(args.run/"generate.py"),
        "code_sha256": code_identities(), "daily_transaction_cap": CAP,
        "schema_sha256": release["retrospective_shared_schema_sha256"],
        "evaluation_start_utc": start.isoformat(), "evaluation_stop_utc": stop.isoformat(),
    })


def verify(args):
    protected(read(PRIOR/"model_verification.json"))
    registration = read(args.run/"registration.json")
    data = read(args.run/"dataset.json")
    models, paths = frozen_models(args)
    require(registration["models"] == models and registration["code_sha256"] == code_identities()
            and registration["cohort"] == args.cohort and registration["daily_transaction_cap"] == CAP,
            "Registration differs")
    verify_file(args.run/"registration.json", data["registration_sha256"])
    verify_file(args.run/"features.zip", data["features_archive_sha256"])
    verify_file(args.run/"outcomes.enc", data["sealed_outcomes_sha256"])
    verify_file(args.run/"design.json", registration["design_sha256"])
    verify_file(args.run/"generate.py", registration["generator_sha256"])
    earlier = read(COMMON/"dataset_manifest.json")
    require(data["features_archive_sha256"] != earlier["features_archive_sha256"], "Data archive overlaps")
    for method in ("Cheque", "Credit Card"):
        support = data["positive_support"][method]
        require(support["positives"] >= 50 and support["positive_utc_days"] > 1 and
                support["scenario_instances"] > 1 and len(support["positives_by_scenario_family"]) > 1,
                f"{method} aggregate positive support is insufficient")
    return registration, data, paths


def score(args):
    run = args.run
    require(not (run/"seal.json").exists(), "Scores are already sealed")
    registration, data, paths = verify(args)
    build_features(run,data)
    rows, schema, meta = verified_rows(run, registration,data)
    start, size = data["warmup_rows"], data["rows"]
    graph = np.memmap(run/"graph/features.f32", mode="r", dtype="<f4", shape=(size,33))[start:]
    names = meta["amount_columns"]
    money = np.memmap(run/"amount/amount.f32", mode="r", dtype="<f4", shape=(size,len(names)))[start:]
    require(np.all(np.isfinite(graph)) and not np.any(np.isinf(money)), "Features do not match missing-value contract")
    artifacts = {}
    for method, path in paths.items():
        locked = registration["models"][method]
        model = lgb.Booster(model_file=str(path))
        uses_amount = method == "target_amount"
        columns = schema["feature_columns"] + (names if uses_amount else [])
        require(model.feature_name() == columns == locked["feature_columns_in_order"] and
                model.num_trees() == locked["trees"], f"Predictor order or tree count differs for {method}")
        scores = model.predict(np.column_stack((graph,money)) if uses_amount else graph, num_threads=4)
        queue = causal_admissions(scores,rows["timestamp"],locked["threshold"],CAP)
        score_path, queue_path = run/f"{method}_scores.npy", run/f"{method}_admitted.npy"
        np.save(score_path,scores,allow_pickle=False)
        np.save(queue_path,queue,allow_pickle=False)
        artifacts[method] = {"scores_sha256": sha(score_path), "admitted_sha256": sha(queue_path)}
        print(f"{args.cohort}: {method} admitted {int(queue.sum()):,} alerts", flush=True)
    save(run/"seal.json", {
        "registration_sha256": sha(run/"registration.json"), "dataset_sha256": sha(run/"dataset.json"),
        "sealed_outcomes_sha256": data["sealed_outcomes_sha256"], "rows_scored": len(rows),
        "methods": artifacts, "feature_hashes": {name: sha(run/name) for name in
                         ("graph/manifest.json", "graph/schema.json", "graph/rows.bin", "graph/features.f32",
                          "amount/amount.f32", "amount/metadata.json", "derive_adapter.go")},
    })


def evaluate(args):
    run = args.run
    registration, data, _ = verify(args)
    seal = read(run/"seal.json")
    verify_file(run/"registration.json",seal["registration_sha256"])
    verify_file(run/"dataset.json",seal["dataset_sha256"])
    for name,digest in seal["feature_hashes"].items():
        verify_file(run/name,digest)
    rows,schema,_ = verified_rows(run,registration,data)
    require(seal["rows_scored"]==len(rows),"Score population differs")
    arrays = {}
    for method in METHODS:
        score_path, queue_path = run/f"{method}_scores.npy", run/f"{method}_admitted.npy"
        verify_file(score_path,seal["methods"][method]["scores_sha256"])
        verify_file(queue_path,seal["methods"][method]["admitted_sha256"])
        scores = np.load(score_path,mmap_mode="r",allow_pickle=False)
        queue = np.load(queue_path,mmap_mode="r",allow_pickle=False)
        require(scores.shape == queue.shape == rows.shape and scores.dtype == np.float64 and
                queue.dtype == np.bool_,f"Score shape differs for {method}")
        cutoff = registration["models"][method]["threshold"]
        rebuilt = causal_admissions(scores,rows["timestamp"],cutoff,CAP)
        require(np.array_equal(rebuilt,queue),f"Queue does not reproduce: {method}")
        arrays[method] = scores,scores>=cutoff,queue

    save(run/"outcome_join_receipt.json",{"score_seal_sha256":sha(run/"seal.json"),
                                           "sealed_outcomes_sha256":data["sealed_outcomes_sha256"]})
    formats = schema["payment_format_codes"]
    labels = synthesised_labels(run,rows,formats,args.key)
    for fmt,support in data["evaluation_positives_by_format"].items():
        require(int(np.count_nonzero(labels & (rows["payment_format"]==formats.index(fmt)))) == support,
                f"Outcome support differs for {fmt}")
    metrics = {m: strata_metrics(scores,labels,eligible,admitted,rows["payment_format"],formats)
               for m,(scores,eligible,admitted) in arrays.items()}
    daily = daily_metrics(rows["timestamp"],labels,arrays)
    require(len(daily)==registration["design"]["evaluation_days"],"Evaluation date count differs")
    for method in METHODS:
        require(all(day[method]["causal_daily_cap"]["alerts"] <= CAP for day in daily), "Daily cap exceeded")
    local = metrics[LOCAL]["all"]["causal_daily_cap"]
    thresholds = CRITERIA["offline_research_targets"]
    save(run/"evaluation.json",{
        "cohort":args.cohort, "registration_sha256":sha(run/"registration.json"),
        "score_seal_sha256":sha(run/"seal.json"), "dataset":data, "evaluation":metrics, "days":daily,
        "local_model_meets_offline_targets": all(local[k] is not None and local[k]>=thresholds[k] for k in thresholds),
        "daily_transaction_cap":CAP, "release":"manual_review_only",
    })


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("prepare","score","evaluate"))
    parser.add_argument("--cohort",choices=tuple(read(HERE/"cohorts.json")),required=True)
    for item in ("run","local-model","reference-dir"):
        parser.add_argument("--"+item,type=Path,required=True)
    parser.add_argument("--key",type=Path)
    args=parser.parse_args()
    require((args.key is not None)==(args.stage=="evaluate"),"Only evaluation accepts the custody key")
    args.run=args.run.resolve()
    {"prepare":prepare,"score":score,"evaluate":evaluate}[args.stage](args)
