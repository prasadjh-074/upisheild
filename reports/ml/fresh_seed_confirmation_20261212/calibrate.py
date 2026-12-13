"""Select one stricter cutoff using the two completed synthetic runs as development."""

import argparse
from pathlib import Path

import numpy as np

from seed_check import CAP, HERE, LOCAL, CRITERIA, read, require, save, sha
from seed_check import synthesised_labels, verified_rows, verify_file


def load_development(run, key, name):
    record_path = HERE/name/"evaluation.json"
    record = read(record_path)
    registration, data, seal = (read(run/f"{filename}.json") for filename in ("registration", "dataset", "seal"))
    verify_file(run/"seal.json",record["score_seal_sha256"])
    verify_file(run/"registration.json",seal["registration_sha256"])
    verify_file(run/"dataset.json",seal["dataset_sha256"])
    rows,schema,_ = verified_rows(run,registration,data)
    path = run/f"{LOCAL}_scores.npy"
    verify_file(path,seal["methods"][LOCAL]["scores_sha256"])
    scores = np.load(path,mmap_mode="r",allow_pickle=False)
    require(scores.shape == rows.shape and np.all(np.isfinite(scores)), "Score order differs")
    labels = synthesised_labels(run,rows,schema["payment_format_codes"],key)
    cutoff = registration["models"][LOCAL]["threshold"]
    require(all(day[LOCAL]["threshold_only"]["alerts"] <= CAP for day in record["days"]),
            "Cannot use uncapped counts to choose a stricter cutoff")
    return scores,labels,cutoff,registration["models"][LOCAL]["sha256"],sha(record_path)


def evaluate_thresholds(scores,labels,thresholds):
    order = np.argsort(scores,kind="stable")
    ranked = scores[order]
    cumulative = np.r_[0,np.cumsum(labels[order],dtype=np.int64)]
    offset = np.searchsorted(ranked,thresholds,side="left")
    alerts = len(scores)-offset
    true_positives = cumulative[-1]-cumulative[offset]
    precision = np.divide(true_positives,alerts,out=np.zeros(len(alerts)),where=alerts>0)
    recall = true_positives / cumulative[-1]
    return alerts,true_positives,precision,recall


def main(args):
    original = load_development(args.fresh,args.fresh_key,"fresh_seed")
    stress = load_development(args.stress,args.stress_key,"higher_traffic")
    old = original[2]
    require(original[2:4]==stress[2:4],"Development models differ")
    candidates = np.unique(np.concatenate(([old],original[0][original[0]>=old],stress[0][stress[0]>=old])))
    baseline, busy = (evaluate_thresholds(scores,labels,candidates) for scores,labels,*_ in (original,stress))
    worst_precision = np.minimum(baseline[2],busy[2])
    worst_recall = np.minimum(baseline[3],busy[3])
    bounds = CRITERIA["offline_research_targets"]
    valid = np.flatnonzero((worst_precision>=bounds["precision"]) & (worst_recall>=bounds["recall"]))
    selected = (max(valid,key=lambda i:(worst_recall[i],worst_precision[i],-(baseline[0][i]+busy[0][i]),candidates[i]))
                if len(valid) else None)
    def evidence(values,index):
        return {"alerts":int(values[0][index]),"tp":int(values[1][index]),
                "precision":float(values[2][index]),"recall":float(values[3][index])}
    result = {
        "code_sha256":sha(Path(__file__)), "model_sha256":original[3],"previous_cutoff":old,
        "development_sources_sha256":{"fresh_seed":original[-1],"higher_traffic":stress[-1]},
        "scope":"Calibration using outcomes from completed runs. Requires fresh-seed verification.",
        "selection_rule":"At or above original cutoff. Require precision and recall floors in both cohorts. Maximize the smaller recall, then smaller precision, then minimize combined review count, then prefer higher cutoff.",
        "targets":bounds, "thresholds_checked":len(candidates),"thresholds_eligible":len(valid),
        "cutoff":float(candidates[selected]) if selected is not None else None,
        "selected_development_metrics":{
            name:evidence(values,selected) for name,values in (("fresh_seed",baseline),("higher_traffic",busy))
        } if selected is not None else {},
    }
    save(args.output,result)
    print(result)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("fresh","fresh-key","stress","stress-key","output"):
        parser.add_argument("--"+key,required=True,type=Path)
    main(parser.parse_args())
