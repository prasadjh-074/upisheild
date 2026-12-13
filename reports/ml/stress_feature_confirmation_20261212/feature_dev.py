"""Fit causal activity and familiarity controls on the registered development cohorts."""

import argparse
import heapq
import os
from pathlib import Path
import sys

import lightgbm as lgb
import numpy as np

from stress_study import (CAP, DAY, HERE, ML, REPO, bundle, freeze_original, name_for, read,
                          require, save, sha, verify_file, verify_releases)
from eval import average_precision, operating_metrics, strata_metrics
from transfer_protocol import causal_admissions

sys.path.insert(0,str(ML/"approach_comparison_20261212"))
from compare import fit, predict  # noqa: E402


ORIGINAL = "frozen"
BASE = "refit"
ACTIVITY = "activity_deviation"
FAMILIARITY = "counterparty_familiarity"
BOTH = "activity_and_familiarity"
MIN_EARLIER_TRANSFERS = 8
MIN_VALIDATION_ALERTS = 50


def extend(features, columns, variant):
    if variant in (ORIGINAL,BASE):
        return features,columns
    index = {name:i for i,name in enumerate(columns)}
    additions,names = [],[]
    if variant in (ACTIVITY,BOTH):
        for side in ("sender","receiver"):
            for direction in ("in","out"):
                stem = f"{side}_{direction}_transfers"
                recent = features[:,index[f"{stem}_3600s"]]
                preceding = features[:,index[f"{stem}_86400s"]]-recent
                mean = preceding/23
                value = np.full(len(features),np.nan,dtype=np.float32)
                supported = preceding>=MIN_EARLIER_TRANSFERS
                value[supported] = (recent[supported]-mean[supported])/np.sqrt(1+mean[supported])
                additions.append(value)
                names.append(f"{side}_{direction}_recent_activity_deviation")
    if variant in (FAMILIARITY,BOTH):
        recent_pair = features[:,index["pair_prior_transfers_3600s"]]
        pair_before_hour = features[:,index["pair_prior_transfers_86400s"]]-recent_pair
        for stem in ("sender_out_transfers","receiver_in_transfers"):
            total_before_hour = features[:,index[f"{stem}_86400s"]]-features[:,index[f"{stem}_3600s"]]
            share = np.full(len(features),np.nan,dtype=np.float32)
            np.divide(pair_before_hour,total_before_hour,out=share,where=total_before_hour>0)
            additions.append(share)
            names.append(f"{stem}_familiar_pair_share_before_hour")
        additions.append(np.log1p(pair_before_hour))
        names.append("log_pair_transfers_before_recent_hour")
    require(bool(additions),f"Unregistered feature variant: {variant}")
    return np.column_stack((features,*additions)),columns+names


def threshold_at_recall(scores,labels,timestamps,minimum_recall):
    require(scores.shape==labels.shape==timestamps.shape and np.all(timestamps[1:]>=timestamps[:-1]) and
            np.isfinite(scores).all(),"Invalid validation arrays")
    positives = int(labels.sum())
    require(positives>0,"Validation outcome support is insufficient")
    _, day = np.unique(timestamps//DAY,return_inverse=True)
    available = [[] for _ in range(int(day.max())+1)]
    ordered = np.argsort(-scores,kind="stable")
    ranks = scores[ordered]
    groups = np.flatnonzero(np.r_[ranks[:-1]!=ranks[1:],True])+1
    chosen = fallback = None
    alerts = tp = start = 0
    for stop in groups:
        for raw in ordered[start:stop]:
            index = int(raw)
            heap = available[day[index]]
            if len(heap)<CAP:
                heapq.heappush(heap,-index)
                alerts += 1
                tp += int(labels[index])
            elif index < -heap[0]:
                removed = -heapq.heapreplace(heap,-index)
                tp += int(labels[index])-int(labels[removed])
        start = stop
        if alerts < MIN_VALIDATION_ALERTS:
            continue
        precision,recall,cutoff = tp/alerts,tp/positives,float(ranks[stop-1])
        record = {"threshold":cutoff,"alerts":alerts,"tp":tp,"precision":precision,"recall":recall}
        order = precision,recall,cutoff
        fallback_order = recall,precision,cutoff
        if recall>=minimum_recall and (chosen is None or order>chosen[0]):
            chosen = order,record
        if fallback is None or fallback_order>fallback[0]:
            fallback = fallback_order,record
    if chosen is not None:
        return {**chosen[1],"status":"target_recall_reached"}
    if fallback is not None:
        return {**fallback[1],"status":"benchmark_only_target_recall_unreachable"}
    return {"threshold":None,"status":"disabled_low_alert_support"}


def combined_rows(work, phase1, design, condition):
    x_train,y_train,x_valid,y_valid,all_valid = [],[],[],[],[]
    offsets = []
    schema = None
    for i,seed in enumerate(design["development_seeds"]):
        name = name_for(seed,condition)
        folder = work/"cohorts"/name
        record = phase1["cohorts"][name]
        verify_file(folder/"seal.json",record["seal_sha256"])
        y_path = folder/"development_labels.npy"
        verify_file(y_path,record["development_label_array_sha256"])
        label = np.load(y_path,mmap_mode="r",allow_pickle=False)
        _,source,rows,x,schema = bundle(folder)
        require(rows.shape==label.shape,"Development labels are misaligned")
        split = source["evaluation_start"]+design["training_days"]*DAY
        stop = int(np.searchsorted(rows["timestamp"],split))
        require(rows[stop-1]["timestamp"]<split<=rows[stop]["timestamp"],"Training boundary leaked")
        x_train.append(x[:stop])
        y_train.append(label[:stop])
        x_valid.append(x[stop:])
        y_valid.append(label[stop:])
        offsets.append({"seed":seed,"validation_start_unix":split,"training_rows":stop,
                        "validation_rows":len(rows)-stop,"training_positives":int(label[:stop].sum()),
                        "validation_positives":int(label[stop:].sum())})
        review = rows[stop:].copy()
        review["timestamp"] += i*100*DAY  # Each independent stream has its own UTC-day quota.
        all_valid.append(review)
    return (np.concatenate(x_train),np.concatenate(y_train),np.concatenate(x_valid),np.concatenate(y_valid),
            np.concatenate(all_valid),schema,offsets)


def improvement(candidate,reference):
    c,r = (item["all"]["causal_daily_cap"] for item in (candidate,reference))
    if c["precision"] is None or r["precision"] is None or c["recall"]<0.20:
        return False
    return ((c["recall"]>=max(0.20,r["recall"]-0.02) and c["false_positives"]<r["false_positives"])
            or (c["recall"]>=r["recall"]+0.02 and c["precision"]>=r["precision"]))


def phase2(work,model):
    prereg = read(work/"registration.json")
    phase1 = read(work/"phase1.json")
    verify_file(work/"registration.json",phase1["registration_sha256"])
    original,releases = freeze_original(model)
    require(original==prereg["model"] and releases==prereg["release_hashes"],"Original candidate differs")
    design = prereg["design"]
    condition = phase1["main_factor_by_false_positive_rate"]
    evidence = [phase1["cohorts"][name_for(seed,condition)]["error_profile"] for seed in design["development_seeds"]]
    train_x,train_y,val_x,val_y,val_rows,schema,offsets = combined_rows(work,phase1,design,condition)
    columns,formats = schema["feature_columns"],schema["payment_format_codes"]
    original_model = lgb.Booster(model_file=str(model))
    require(original_model.feature_name()==columns,"Frozen predictor names differ")
    original_scores = predict(original_model,val_x)
    original_eligible = original_scores>=original["threshold"]
    original_capped = causal_admissions(original_scores,val_rows["timestamp"],original["threshold"],CAP)
    original_result = strata_metrics(original_scores,val_y,original_eligible,original_capped,val_rows["payment_format"],formats)
    requested_recall = max(0.20,original_result["all"]["causal_daily_cap"]["recall"]-0.02)
    lock = {
        "phase1_evidence_sha256":sha(work/"phase1.json"),"feature_code_sha256":sha(Path(__file__)),
        "condition":condition,"chronological_splits":offsets,"development_error_profiles":evidence,
        "validation_minimum_alerts":MIN_VALIDATION_ALERTS,"validation_minimum_recall":requested_recall,
        "threshold_selection":"Among validation thresholds that meet target recall, maximize precision, recall, cutoff. Otherwise maximize recall among supported thresholds and mark benchmark only.",
        "feature_definitions":{
            ACTIVITY:"Recent one hour count against account's own preceding 23-hour rate, by direction and role. Require 8 events in the preceding interval.",
            FAMILIARITY:"Prior directed pair count and pair shares of sender outgoing and receiver incoming totals over the preceding 23 hours, with missing ratios when the relevant endpoint has no history."
        },
        "confirmation_seeds":design["confirmation_seeds"],"original":original,
    }
    save(work/"feature_registration.json",lock)
    outcomes,model_artifacts = {ORIGINAL:original_result},{ORIGINAL:{"file":str(model),**original}}
    for variant in (BASE,ACTIVITY,FAMILIARITY,BOTH):
        if variant==BOTH and not all(outcomes[m]["all"]["average_precision"]>outcomes[BASE]["all"]["average_precision"]
                                    and improvement(outcomes[m],outcomes[BASE]) for m in (ACTIVITY,FAMILIARITY)):
            break
        train,names = extend(train_x,columns,variant)
        validation,valid_names = extend(val_x,columns,variant)
        require(names==valid_names,"Train and validation feature order differs")
        matrix = np.concatenate((train,validation))
        labels = np.concatenate((train_y,val_y))
        path = work/f"{variant}.txt"
        lgb_model,params = fit(matrix,labels,names,[0,len(train_y)],[len(train_y),len(labels)],path)
        scores = predict(lgb_model,validation)
        del matrix,train,validation
        selected = threshold_at_recall(scores,val_y,val_rows["timestamp"],requested_recall)
        cutoff = selected["threshold"]
        eligible = scores>=cutoff if cutoff is not None else np.zeros(len(scores),dtype=bool)
        admitted = causal_admissions(scores,val_rows["timestamp"],cutoff,CAP)
        if "alerts" in selected:
            require(int(admitted.sum())==selected["alerts"] and
                    int(np.count_nonzero(admitted & val_y))==selected["tp"],"Cutoff exact search differs")
        outcomes[variant] = strata_metrics(scores,val_y,eligible,admitted,val_rows["payment_format"],formats)
        model_artifacts[variant] = {
            "file":str(path),"sha256":params["sha256"],"feature_columns_in_order":names,"trees":params["best_iteration"],
            "threshold":cutoff,"selection":selected,"parameters":params["parameters"],
        }
        print(f"{variant}: validation AP {outcomes[variant]['all']['average_precision']:.6f}, "
              f"{outcomes[variant]['all']['causal_daily_cap']['true_positives']} positives",flush=True)

    eligible = []
    for name,value in outcomes.items():
        if name==ORIGINAL or model_artifacts[name]["selection"]["status"]!="target_recall_reached":
            continue
        if improvement(value,outcomes[ORIGINAL]) and (name==BASE or
            (improvement(value,outcomes[BASE]) and value["all"]["average_precision"]>outcomes[BASE]["all"]["average_precision"])):
            eligible.append(name)
    chosen = max(eligible,key=lambda name:outcomes[name]["all"]["average_precision"]) if eligible else ORIGINAL
    verify_releases(releases)
    save(work/"phase2.json",{
        "feature_registration_sha256":sha(work/"feature_registration.json"),
        "model_artifacts":model_artifacts,"validation":outcomes,"selected":chosen,
        "eligible_candidates":eligible,
        "selection_status":"candidate_qualified_on_development" if eligible else "retained_original",
    })
    print(f"Selected for fresh confirmation: {chosen}",flush=True)


if __name__=="__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("work","model"):
        parser.add_argument("--"+key,type=Path,required=True)
    args = parser.parse_args()
    phase2(args.work.resolve(),args.model)
