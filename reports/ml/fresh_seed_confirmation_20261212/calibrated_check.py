"""Verify the one development-selected cutoff on two freshly generated cohorts."""

import argparse
import csv
from datetime import datetime, timedelta
import io
import os
from pathlib import Path
from zipfile import ZipFile

import numpy as np

import seed_check as base


DESIGNS = {
    "fresh_seed": {"seed": 410132831091, "clock_start_utc": "2025-06-01T00:00:00+00:00",
                   "account_namespace": "calibrated04"},
    "higher_traffic": {"seed": 616037135007, "clock_start_utc": "2025-08-01T00:00:00+00:00",
                       "account_namespace": "calibrated05"},
}


def policy():
    path = base.HERE/"calibration.json"
    chosen = base.read(path)
    base.verify_file(base.HERE/"calibrate.py", chosen["code_sha256"])
    for cohort,digest in chosen["development_sources_sha256"].items():
        base.verify_file(base.HERE/cohort/"evaluation.json",digest)
    base.require(chosen["cutoff"] is not None, "No cutoff cleared the development criteria")
    return {
        "calibration_sha256": base.sha(path), "generator_check_sha256": base.sha(Path(__file__)),
        "original_cutoff": chosen["previous_cutoff"], "calibrated_cutoff": chosen["cutoff"],
        "model_sha256": chosen["model_sha256"], "targets": chosen["targets"],
    }


def prepare(args):
    base.prepare(args)
    reg_path, design_path = args.run/"registration.json",args.run/"design.json"
    registration,design = base.read(reg_path),base.read(design_path)
    design.update(DESIGNS[args.cohort])
    design_path.unlink()
    base.save(design_path,design)
    warmup = datetime.fromisoformat(design["clock_start_utc"])
    start = warmup+timedelta(days=design["warmup_days"])
    stop = start+timedelta(days=design["evaluation_days"])
    registration.update({
        "validation_purpose": "New seed check of development-selected calibration",
        "calibrated_policy": policy(), "design": design, "design_sha256": base.sha(design_path),
        "evaluation_start_utc": start.isoformat(), "evaluation_stop_utc": stop.isoformat(),
    })
    reg_path.unlink()
    base.save(reg_path,registration)


def verify(args):
    registration,data,_ = base.verify(args)
    candidate = registration["calibrated_policy"]
    base.require(candidate == policy() and candidate["model_sha256"] == registration["models"][base.LOCAL]["sha256"]
                 and candidate["original_cutoff"] == registration["models"][base.LOCAL]["threshold"],
                 "Calibrated policy is not bound to the original model")
    rows,schema,_ = base.verified_rows(args.run,registration,data)
    seal = base.read(args.run/"seal.json")
    base.verify_file(args.run/"registration.json",seal["registration_sha256"])
    base.verify_file(args.run/"dataset.json",seal["dataset_sha256"])
    base.require(seal["rows_scored"]==len(rows),"Score count differs")
    for name,digest in seal["feature_hashes"].items():
        base.verify_file(args.run/name,digest)
    path = args.run/f"{base.LOCAL}_scores.npy"
    base.verify_file(path,seal["methods"][base.LOCAL]["scores_sha256"])
    scores = np.load(path,mmap_mode="r",allow_pickle=False)
    base.require(scores.shape==rows.shape,"Score rows differ")
    scores_by_name = {}
    for name,cutoff in (("original",candidate["original_cutoff"]),("calibrated",candidate["calibrated_cutoff"])):
        scores_by_name[name] = (scores,scores>=cutoff,base.causal_admissions(scores,rows["timestamp"],cutoff,base.CAP))
    base.verify_file(args.run/f"{base.LOCAL}_admitted.npy",seal["methods"][base.LOCAL]["admitted_sha256"])
    base.require(np.array_equal(np.load(args.run/f"{base.LOCAL}_admitted.npy",allow_pickle=False),scores_by_name["original"][2]),
                 "Original queue differs")
    return candidate,data,rows,schema,scores_by_name


def score(args):
    base.score(args)
    candidate,data,_,_,decisions = verify(args)
    path = args.run/"calibrated_admitted.npy"
    np.save(path,decisions["calibrated"][2],allow_pickle=False)
    base.save(args.run/"calibrated_seal.json",{
        "original_score_seal_sha256":base.sha(args.run/"seal.json"),"calibrated_policy":candidate,
        "calibrated_admitted_sha256":base.sha(path),"encrypted_outcomes_sha256":data["sealed_outcomes_sha256"],
    })


def evaluate(args):
    candidate,data,rows,schema,decisions = verify(args)
    seal = base.read(args.run/"calibrated_seal.json")
    base.verify_file(args.run/"seal.json",seal["original_score_seal_sha256"])
    path = args.run/"calibrated_admitted.npy"
    base.verify_file(path,seal["calibrated_admitted_sha256"])
    base.verify_file(args.run/"outcomes.enc",seal["encrypted_outcomes_sha256"])
    base.require(candidate==seal["calibrated_policy"] and
                 np.array_equal(np.load(path,allow_pickle=False),decisions["calibrated"][2]),
                 "Calibrated decisions or cutoff differ")

    with ZipFile(args.run/"features.zip") as archive,archive.open("SAML-D.csv") as raw:
        n=0
        for row in csv.DictReader(io.TextIOWrapper(raw,newline="")):
            base.require(row["Is_laundering"]==row["Laundering_type"]=="","Outcome in scoring archive")
            n+=1
    base.require(n==data["rows"],"Scoring archive row count differs")
    base.save(args.run/"outcome_join_receipt.json",{
        "score_seal_sha256":base.sha(args.run/"seal.json"),
        "calibrated_seal_sha256":base.sha(args.run/"calibrated_seal.json"),
        "sealed_outcomes_sha256":data["sealed_outcomes_sha256"],
    })
    formats = schema["payment_format_codes"]
    labels = base.synthesised_labels(args.run,rows,formats,args.key)
    metrics = {m:base.strata_metrics(scores,labels,eligible,admitted,rows["payment_format"],formats)
               for m,(scores,eligible,admitted) in decisions.items()}
    daily = base.daily_metrics(rows["timestamp"],labels,decisions)
    base.require(len(daily)==30 and all(day[m]["causal_daily_cap"]["alerts"]<=base.CAP
                                       for m in decisions for day in daily),"Daily count or cap differs")
    result = metrics["calibrated"]["all"]["causal_daily_cap"]
    base.save(args.run/"evaluation.json",{
        "cohort":args.cohort,"dataset":data,"calibration_policy":candidate,"metrics":metrics,"days":daily,
        "meets_offline_targets":all(result[k] is not None and result[k]>=v for k,v in candidate["targets"].items()),
        "original_score_seal_sha256":base.sha(args.run/"seal.json"),
        "calibrated_seal_sha256":base.sha(args.run/"calibrated_seal.json"),"release":"manual_review_only",
    })


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("prepare","score","evaluate"))
    parser.add_argument("--cohort",choices=tuple(DESIGNS),required=True)
    for name in ("run","local-model","reference-dir"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--key",type=Path)
    args=parser.parse_args()
    base.require((args.key is not None)==(args.stage=="evaluate"),"Only evaluation accepts the custody key")
    args.run=args.run.resolve()
    {"prepare":prepare,"score":score,"evaluate":evaluate}[args.stage](args)
