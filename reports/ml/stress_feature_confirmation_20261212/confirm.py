"""Score and evaluate the chosen feature policy on fresh, registered stress seeds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path

import numpy as np

from feature_dev import ORIGINAL, extend, improvement
from stress_study import (HERE, REPO, bundle, config, group_metrics, name_for, outcome_join, paired_uncertainty,
                          read, replay, require, save, score, sha, verify_file, verify_releases)
from eval import strata_metrics


def freeze(work):
    initial = read(work/"registration.json")
    development = read(work/"phase2.json")
    verify_file(work/"feature_registration.json",development["feature_registration_sha256"])
    feature_lock = read(work/"feature_registration.json")
    verify_file(work/"phase1.json",feature_lock["phase1_evidence_sha256"])
    verify_file(HERE/"feature_dev.py",feature_lock["feature_code_sha256"])
    verify_releases(initial["release_hashes"])
    chosen = development["selected"]
    models = {name:development["model_artifacts"][name] for name in dict.fromkeys((ORIGINAL,chosen))}
    for entry in models.values():
        verify_file(entry["file"],entry["sha256"])
    design = initial["design"]
    return {
        "original_registration_sha256":sha(work/"registration.json"),
        "phase2_evidence_sha256":sha(work/"phase2.json"),
        "feature_registration_sha256":sha(work/"feature_registration.json"),
        "confirmation_code_sha256":sha(Path(__file__)),
        "code_sha256":initial["code_sha256"],"design":design,
        "release_hashes":initial["release_hashes"],"selected":chosen,"models":models,
        "selection_status":development["selection_status"],
        "condition":"confirmation","held_back_shapes":True,
    }


def confirm_score(work,workers):
    lock = freeze(work)
    path = work/"confirmation_registration.json"
    save(path,lock)
    digest = sha(path)
    verify_file(work/"sharedgraph",read(work/"build.json")["sharedgraph_sha256"])
    for name,value in lock["code_sha256"].items():
        verify_file(REPO/name,value)

    def run(seed):
        folder = replay(work,config(lock["design"],seed,"confirmation"))
        manifest = read(folder/"dataset.json")
        for name in ("Cheque","Credit Card"):
            m = manifest["positive_support"][name]
            require(m["positives"]>=50 and m["days"]>1 and m["instances"]>1 and
                    any(family.startswith("held_") for family in m["families"]), f"Insufficient held-out support for {name}")

        def models(features,schema):
            entries = {}
            for name,info in lock["models"].items():
                matrix,columns = extend(features,schema["feature_columns"],name)
                entries[name] = (Path(info["file"]),info,matrix,columns)
            return entries
        score(folder,models,digest)
        print(f"Sealed confirmation seed {seed}",flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(run,lock["design"]["confirmation_seeds"]))


def confirm_evaluate(work,workers):
    lock_path = work/"confirmation_registration.json"
    lock = read(lock_path)
    require(lock==freeze(work),"Confirmation registration differs")
    for name,value in lock["code_sha256"].items():
        verify_file(REPO/name,value)
    digest = sha(lock_path)

    def evaluate(seed):
        job = name_for(seed,"confirmation")
        folder = work/"cohorts"/job
        cfg,source,rows,_,schema,decisions,labels,benign,scenarios = outcome_join(
            folder,work/"custody"/job/"outcome.key",digest)
        result = group_metrics(rows,schema,decisions,labels,benign)
        profiles = {}
        for name,(_,_,admitted) in decisions.items():
            held = np.array([index for index,(_,family) in scenarios.items() if family.startswith("held_")],dtype=int)
            profiles[name] = {"held_shape_positives":len(held),"held_shape_positives_detected":int(admitted[held].sum())}
        per_seed = {
            "seed":cfg["seed"],"data":source,"score_seal_sha256":sha(folder/"seal.json"),
            "metrics":result,"scenario_shape_results":profiles,
        }
        save(folder/"evaluation.json",per_seed)
        return per_seed,schema,rows["payment_format"],decisions,labels

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(evaluate,lock["design"]["confirmation_seeds"]))
    formats = results[0][1]["payment_format_codes"]
    codes = np.concatenate([result[2] for result in results])
    labels = np.concatenate([result[4] for result in results])
    pooled = {}
    for name in lock["models"]:
        scores,eligible,admitted = (np.concatenate([result[3][name][index] for result in results]) for index in range(3))
        pooled[name] = strata_metrics(scores,labels,eligible,admitted,codes,formats)
    selected = lock["selected"]
    current = pooled[selected]["all"]["causal_daily_cap"]
    targets = lock["design"]["confirmation_targets"]
    comparison = {
        "precision_lower_bound_above_target":current["precision_wilson_95"] is not None and
                                              current["precision_wilson_95"][0]>targets["minimum_precision_wilson_lower"],
        "recall_meets_target":current["recall"]>=targets["minimum_recall"],
        "workload_or_recall_improvement":selected!=ORIGINAL and improvement(pooled[selected],pooled[ORIGINAL]),
        "ranking_improvement":pooled[selected]["all"]["average_precision"]>pooled[ORIGINAL]["all"]["average_precision"],
    }
    by_seed = [result[0] for result in results]
    uncertainty = None
    if selected!=ORIGINAL:
        original = [{"metrics":{"frozen":entry["metrics"][ORIGINAL]}} for entry in by_seed]
        candidate = [{"metrics":{"frozen":entry["metrics"][selected]}} for entry in by_seed]
        uncertainty = paired_uncertainty(original,candidate)
    verify_releases(lock["release_hashes"])
    save(work/"confirmation_evaluation.json",{
        "confirmation_registration_sha256":digest,"selected":selected,
        "models":lock["models"],"n_rows":len(labels),"n_positives":int(labels.sum()),
        "per_seed":by_seed,"pooled":pooled,"target_checks":comparison,
        "paired_block_comparison":uncertainty,
        "cleared_confirmation":all(comparison[name] for name in (
            "precision_lower_bound_above_target","recall_meets_target","workload_or_recall_improvement")),
        "release_status":"manual_review_only","automated_actions_allowed":False,
    })


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("score","evaluate"))
    parser.add_argument("--work",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=3)
    args = parser.parse_args()
    {"score":confirm_score,"evaluate":confirm_evaluate}[args.stage](args.work.resolve(),args.workers)
