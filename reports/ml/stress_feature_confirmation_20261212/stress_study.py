"""Run the paired stress cohorts with a frozen UPIShield model."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import lightgbm as lgb
import numpy as np

from generate_paired import CRYPTO, DAY, OUTCOME_HEADER, POSITIVE_FORMATS, save, sha


HERE = Path(__file__).resolve().parent
ML = HERE.parent
REPO = ML.parents[1]
SHARED = REPO/"experimental/samldtransfer"
PRIOR = ML/"fresh_seed_confirmation_20261212"
sys.path.insert(0,str(SHARED))
from eval import average_precision, operating_metrics, strata_metrics  # noqa: E402
from transfer_protocol import CAP, ROW_DTYPE, SCHEMA_HASH, causal_admissions  # noqa: E402

FACTORS = ("volume","accounts","benign")
DAYS_PER_BLOCK = 5


def read(path):
    return json.loads(path.read_bytes())


def require(test, message):
    if not test:
        raise ValueError(message)


def verify_file(path, expected):
    require(sha(path)==expected,f"Checksum differs: {path}")


def freeze_original(model):
    baseline = read(PRIOR/"fresh_seed/registration.json")["models"]["local_graph"]
    calibration = read(PRIOR/"calibration.json")
    verify_file(model,baseline["sha256"])
    require(calibration["model_sha256"]==baseline["sha256"],"Cutoff model differs")
    baseline["threshold"] = calibration["cutoff"]
    release = read(ML/"independent_confirmation_20261212/model_verification.json")["release_sha256_verified"]
    verify_releases(release)
    return baseline,release


def verify_releases(expected):
    for name,digest in expected.items():
        path = REPO/name
        verify_file(path,digest)
        record = read(path)
        require(record["release_status"]=="manual_review_only" and record["automated_actions_allowed"] is False,
                f"Changed release status: {name}")


def registration(model):
    original,releases = freeze_original(model)
    paths = (HERE/"stress_study.py", HERE/"generate_paired.py", HERE/"design.json",
             SHARED/"features.go", SHARED/"inputs.go", SHARED/"output.go", SHARED/"eval.py",
             SHARED/"transfer_protocol.py", SHARED/"cmd/sharedgraph/main.go")
    return {
        "design":read(HERE/"design.json"),"model":original,"release_hashes":releases,
        "calibration_sha256":sha(PRIOR/"calibration.json"),
        "code_sha256":{str(path.relative_to(REPO)):sha(path) for path in paths},
        "clock_convention":"UTC synthetic clock, one cohort per seed and treatment. Source order within timestamp groups.",
        "coupling":"Independent daily RNG streams for sender, receiver, time, format, amount, FX, each benign episode, and each tagged scenario. Tagged and common benign events use the same first 10000 accounts in every condition.",
        "account_treatment":"Volume variants retain identical first 12000 ordinary transactions per day. Account variants retain the same background attempt times, formats and amounts, with changed account assignment and possible associated currency changes.",
    }


def config(design,seed,condition):
    size,accounts,benign = design["conditions"][condition]
    clock = datetime(2026,4 if condition=="confirmation" else 1,1,tzinfo=timezone.utc)
    return {"seed":seed,"condition":condition,"start":int(clock.timestamp()),"evaluation_days":design["evaluation_days"],
            "daily_background":size,"accounts":accounts,"daily_benign":benign,"held_shapes":condition=="confirmation"}


def name_for(seed,condition):
    return f"{seed}_{condition}"


def replay(work,configuration):
    ident = name_for(configuration["seed"],configuration["condition"])
    folder = work/"cohorts"/ident
    custody = work/"custody"/ident
    spec = work/"specs"/f"{ident}.json"
    save(spec,configuration)
    subprocess.run([sys.executable,str(HERE/"generate_paired.py"),"--configuration",str(spec),
                    "--folder",str(folder),"--custody",str(custody)],check=True)
    data = read(folder/"dataset.json")
    verify_file(folder/"features.zip",data["features_archive_sha256"])
    subprocess.run([str(work/"sharedgraph"),"-dataset","saml-d-v2","-input",str(folder/"features.zip"),
                    "-archive-sha256",data["features_archive_sha256"],"-csv-sha256",data["features_csv_sha256"],
                    "-rows",str(data["rows"]),"-out-dir",str(folder/"graph")],
                   check=True,stdout=subprocess.DEVNULL)
    return folder


def bundle(folder):
    data = read(folder/"dataset.json")
    configuration = read(folder/"configuration.json")
    verify_file(folder/"configuration.json",data["configuration_sha256"])
    directory = folder/"graph"
    manifest = read(directory/"manifest.json")
    require(manifest["source"]["source_csv_sha256"]==data["features_csv_sha256"] and
            manifest["source"]["source_archive_sha256"]==data["features_archive_sha256"] and
            manifest["feature_shape"]==[data["rows"],33],"Graph source or shape differs")
    for name,key in (("schema.json","schema_json"),("rows.bin","rows_bin"),("features.f32","features_f32")):
        require((directory/name).stat().st_size==manifest[key]["bytes"],f"Size differs: {name}")
        verify_file(directory/name,manifest[key]["sha256"])
    require(manifest["schema_json"]["sha256"]==SCHEMA_HASH,"Shared predictor schema differs")
    rows = np.memmap(directory/"rows.bin",dtype=ROW_DTYPE,mode="r",shape=(data["rows"],))
    features = np.memmap(directory/"features.f32",dtype="<f4",mode="r",shape=(data["rows"],33))
    require(np.all(rows["timestamp"][1:]>=rows["timestamp"][:-1]) and
            np.array_equal(rows["source_row"],np.arange(len(rows))),"Event time order differs")
    start = data["warmup_rows"]
    require(int(rows[start]["timestamp"])-int(rows[0]["timestamp"])>=DAY and
            rows[start-1]["timestamp"]<data["evaluation_start"]<=rows[start]["timestamp"] and
            rows[-1]["timestamp"]<data["evaluation_stop"],"Warmup or scoring window differs")
    require(np.all(np.isfinite(features)),"Base graph features contain nonfinite entries")
    return configuration,data,rows[start:],features[start:],read(directory/"schema.json")


def score(folder,models,study_lock):
    _,data,rows,x,schema = bundle(folder)
    records = {}
    for name,(path,model_meta,matrix,columns) in models(x,schema).items():
        verify_file(path,model_meta["sha256"])
        model = lgb.Booster(model_file=str(path))
        require(model.feature_name()==columns==model_meta["feature_columns_in_order"],"Predictor order differs")
        values = np.concatenate([model.predict(matrix[start:start+150000],num_threads=1)
                                 for start in range(0,len(matrix),150000)])
        admitted = causal_admissions(values,rows["timestamp"],model_meta["threshold"],CAP)
        np.save(folder/f"{name}_scores.npy",values,allow_pickle=False)
        np.save(folder/f"{name}_admitted.npy",admitted,allow_pickle=False)
        records[name] = {
            "scores_sha256":sha(folder/f"{name}_scores.npy"),"admitted_sha256":sha(folder/f"{name}_admitted.npy"),
            "cutoff":model_meta["threshold"],"model_sha256":model_meta["sha256"],
            "predictors":columns,
        }
    save(folder/"seal.json",{
        "study_lock_sha256":study_lock,"configuration_sha256":sha(folder/"configuration.json"),
        "dataset_sha256":sha(folder/"dataset.json"),"graph_manifest_sha256":sha(folder/"graph/manifest.json"),
        "signed_rows":len(rows),"sealed_outcomes_sha256":data["outcomes_cipher_sha256"],"methods":records,
    })


def outcome_join(folder, key, study_lock):
    config,data,rows,features,schema = bundle(folder)
    seal = read(folder/"seal.json")
    require(seal["study_lock_sha256"]==study_lock,"Study lock differs")
    for name,field in (("dataset.json","dataset_sha256"),("configuration.json","configuration_sha256"),
                       ("graph/manifest.json","graph_manifest_sha256"),("outcomes.enc","sealed_outcomes_sha256")):
        verify_file(folder/name,seal[field])
    require(seal["signed_rows"]==len(rows),"Sealed rows differ")
    decisions = {}
    for name,record in seal["methods"].items():
        a,b = folder/f"{name}_scores.npy",folder/f"{name}_admitted.npy"
        verify_file(a,record["scores_sha256"])
        verify_file(b,record["admitted_sha256"])
        raw = np.load(a,mmap_mode="r",allow_pickle=False)
        admitted = np.load(b,mmap_mode="r",allow_pickle=False)
        require(raw.shape==rows.shape==admitted.shape and raw.dtype==np.float64 and admitted.dtype==np.bool_
                and np.array_equal(admitted,causal_admissions(raw,rows["timestamp"],record["cutoff"],CAP)),
                f"Causal queue does not reproduce: {name}")
        cutoff = record["cutoff"]
        eligible = raw>=cutoff if cutoff is not None else np.zeros(len(rows),dtype=bool)
        decisions[name] = (raw,eligible,admitted)

    save(folder/"outcome_join_receipt.json",{"seal_sha256":sha(folder/"seal.json")})
    raw = subprocess.check_output(CRYPTO+["-d","-pass",f"file:{key}","-in",str(folder/"outcomes.enc")])
    require(hashlib.sha256(raw).hexdigest()==data["outcomes_plain_sha256"],"Outcome commitment differs")
    reader = csv.reader(io.StringIO(raw.decode(),newline=""))
    require(tuple(next(reader))==OUTCOME_HEADER,"Outcome header differs")
    label = np.zeros(len(rows),dtype=bool)
    benign = np.zeros(len(rows),dtype=bool)
    shape = {}
    formats = schema["payment_format_codes"]
    count = 0
    for position,(source,stamp,fmt,value,episode,family) in enumerate(reader):
        require(position==int(source) and value in ("0","1"),"Invalid outcome record")
        count += 1
        if position < data["warmup_rows"]:
            require(value=="0" and int(stamp)<data["evaluation_start"],"Warmup outcome differs")
            continue
        index = position-data["warmup_rows"]
        require(position==rows["source_row"][index] and int(stamp)==rows["timestamp"][index] and
                fmt==formats[rows["payment_format"][index]],"Outcome row alignment differs")
        label[index] = value=="1"
        benign[index] = episode.startswith("benign-")
        if label[index]:
            shape[index]=(episode,family)
    require(count==data["rows"] and int(label.sum())==sum(data["evaluation_positives_by_format"].values()),
            "Missed or extra outcome rows")
    return config,data,rows,features,schema,decisions,label,benign,shape


def endpoints(rows):
    days = rows["timestamp"]//DAY
    breaks = np.r_[0,np.flatnonzero(days[1:]!=days[:-1])+1,len(days)]
    return zip(breaks[:-1],breaks[1:])


def group_metrics(rows,schema,decisions,label,benign=None):
    metrics = {}
    for name,(scores,eligible,admitted) in decisions.items():
        by_day = [operating_metrics(label[a:b],admitted[a:b]) for a,b in endpoints(rows)]
        require(all(day["alerts"]<=CAP for day in by_day),"Daily budget exceeded")
        metrics[name] = {
            "formats":strata_metrics(scores,label,eligible,admitted,rows["payment_format"],schema["payment_format_codes"]),
            "days":by_day, "days_at_cap":sum(day["alerts"]==CAP for day in by_day),
            "benign_episode_false_positives":int(np.count_nonzero(admitted & ~label & benign)) if benign is not None else None,
        }
    return metrics


def false_alert_profile(scores,features,columns,label,benign):
    false = np.flatnonzero(~label)
    high = false[np.argsort(-scores[false],kind="stable")[:500]]
    ordinary = false[np.linspace(0,len(false)-1,num=min(500,len(false)),dtype=int)]
    groups = {"high_scoring_false_rows":high,"sampled_negative_rows":ordinary,
              "positive_rows":np.flatnonzero(label)}
    out = {}
    for name,picks in groups.items():
        selected = {}
        for column in ("sender_out_transfers_3600s","sender_out_transfers_86400s",
                       "sender_in_transfers_3600s","sender_out_peers_86400s","pair_prior_transfers_86400s"):
            selected[column] = float(np.median(features[picks,columns.index(column)]))
        out[name] = {"rows":len(picks),"benign_episode_share":float(np.mean(benign[picks])),
                     "repeat_pair_share":float(np.mean(features[picks,columns.index("pair_prior_transfers_86400s")]>0)),
                     "median_base_features":selected}
    return out


def paired_checks(work, design, conditions):
    for seed in design["development_seeds"]:
        def stream(condition):
            return read(work/"cohorts"/name_for(seed,condition)/"dataset.json")["paired_stream_sha256"]
        reference = stream("baseline")
        for condition in conditions:
            current = stream(condition)
            for part in ("tagged","common_benign","common_background"):
                if part=="common_background" and condition=="accounts":
                    continue
                require(current[part]==reference[part],f"Paired {part} stream differs for {seed} and {condition}")


def paired_uncertainty(reference,treatment):
    # Paired five-day blocks preserve clusters of nearby transactions within each cohort.
    fields = ("alerts","true_positives","false_positives","transactions")
    pairs = []
    for a,b in zip(reference,treatment):
        matrix = []
        for m in (a,b):
            rows = [[day[f] for f in fields] for day in m["metrics"]["frozen"]["days"]]
            matrix.append(np.array(rows).reshape((-1,DAYS_PER_BLOCK,len(fields))).sum(axis=1))
        pairs.append(matrix)
    blocks = np.asarray(pairs).transpose(1,0,2,3).reshape(2,-1,len(fields))
    draws = np.random.default_rng(617).integers(blocks.shape[1],size=(5000,blocks.shape[1]))
    totals = blocks[:,draws,:].sum(axis=2)
    fp_rate = 1000 * totals[:,:,2]/totals[:,:,3]
    precision = totals[:,:,1]/totals[:,:,0]
    return {
        "five_day_blocks":blocks.shape[1],
        "false_positive_rate_delta_95":np.percentile(fp_rate[1]-fp_rate[0],[2.5,97.5]).tolist(),
        "precision_delta_95":np.percentile(precision[1]-precision[0],[2.5,97.5]).tolist(),
    }


def metric(pack):
    result = pack["metrics"]["frozen"]["formats"]["all"]
    return {**result["causal_daily_cap"],"average_precision":result["average_precision"]}


def pair_summary(records,design,conditions):
    baseline = [records[name_for(seed,"baseline")] for seed in design["development_seeds"]]
    output = {}
    for name in conditions:
        cohorts = [records[name_for(seed,name)] for seed in design["development_seeds"]]
        delta = []
        for a,b in zip(baseline,cohorts):
            left,right = metric(a),metric(b)
            delta.append({
                "seed":a["seed"],
                **{key:right[key]-left[key] if left[key] is not None and right[key] is not None else None for key in (
                    "prevalence","alerts","true_positives","false_positives","precision","recall",
                    "average_precision","false_positives_per_1000_transactions",
                )},
            })
        keys = tuple(key for key in delta[0] if key!="seed")
        output[name] = {"per_seed_deltas":delta,
                        "mean_deltas":{k:float(np.mean([m[k] for m in delta if m[k] is not None]))
                                       if any(m[k] is not None for m in delta) else None for k in keys},
                        "paired_block_uncertainty":paired_uncertainty(baseline,cohorts)}
    return output


def phase1(work,model,workers):
    lock = registration(model)
    design = lock["design"]
    save(work/"registration.json",lock)
    registered = sha(work/"registration.json")
    for name in ("specs","cohorts","custody"):
        (work/name).mkdir(mode=0o700)
    subprocess.run(["go","build","-buildvcs=false","-o",str(work/"sharedgraph"),
                    "./experimental/samldtransfer/cmd/sharedgraph"],cwd=REPO,check=True)
    save(work/"build.json",{"sharedgraph_sha256":sha(work/"sharedgraph")})

    def execute(configuration):
        folder = replay(work,configuration)
        def models(x,schema):
            return {"frozen":(model,lock["model"],x,schema["feature_columns"])}
        score(folder,models,registered)
        return folder

    def evaluate(folder):
        key = work/"custody"/folder.name/"outcome.key"
        configuration,data,rows,x,schema,decisions,label,benign,_ = outcome_join(folder,key,registered)
        result = group_metrics(rows,schema,decisions,label,benign)
        scores = decisions["frozen"][0]
        np.save(folder/"development_labels.npy",label,allow_pickle=False)
        np.save(folder/"development_benign.npy",benign,allow_pickle=False)
        record = {
            "seed":configuration["seed"],"condition":configuration["condition"],"data":data,
            "seal_sha256":sha(folder/"seal.json"),"metrics":result,
            "error_profile":false_alert_profile(scores,x,schema["feature_columns"],label,benign),
            "development_label_array_sha256":sha(folder/"development_labels.npy"),
            "development_benign_array_sha256":sha(folder/"development_benign.npy"),
        }
        save(folder/"evaluation.json",record)
        overall = metric(record)
        print(f"{folder.name}: {overall['true_positives']} TP / {overall['alerts']} alerts",flush=True)
        return folder.name,record

    conditions = list(FACTORS)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [config(design,seed,name) for seed in design["development_seeds"] for name in ("baseline",*conditions)]
        folders = list(pool.map(execute,jobs))
        paired_checks(work,design,conditions)
        print(f"Verified paired scenario streams and sealed {len(folders)} cohorts. Joining development labels.",flush=True)
        records = dict(pool.map(evaluate,folders))
        paired = pair_summary(records,design,conditions)
        drop = -sum(paired[k]["mean_deltas"]["precision"] for k in conditions)
        trigger = drop < 0.0321/2
        if trigger:
            conditions.append("volume_benign")
            folders = list(pool.map(execute,[config(design,seed,"volume_benign") for seed in design["development_seeds"]]))
            paired_checks(work,design,conditions)
            records.update(pool.map(evaluate,folders))
            paired = pair_summary(records,design,conditions)
    verify_releases(lock["release_hashes"])
    main = max(FACTORS,key=lambda n:paired[n]["mean_deltas"]["false_positives_per_1000_transactions"])
    save(work/"phase1.json",{
        "registration_sha256":registered,"main_factor_by_false_positive_rate":main,
        "interaction_used":trigger,"interaction_trigger_main_effect_precision_drop":drop,
        "paired":paired,"cohorts":records,
    })
    print(f"Leading factor by false-positive-rate increase: {main}",flush=True)


if __name__=="__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ("work","model"):
        cli.add_argument("--"+option,type=Path,required=True)
    cli.add_argument("--workers",type=int,default=4)
    args = cli.parse_args()
    phase1(args.work.resolve(),args.model,args.workers)
