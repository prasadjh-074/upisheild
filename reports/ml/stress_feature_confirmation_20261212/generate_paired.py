"""Generate paired synthetic detector benchmarks with separate random streams."""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import csv
import hashlib
import io
from itertools import accumulate
import json
import os
from pathlib import Path
import random
import secrets
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED


DAY = 86400
HEADER = ("Time", "Date", "Sender_account", "Receiver_account", "Amount", "Payment_currency",
          "Received_currency", "Sender_bank_location", "Receiver_bank_location", "Payment_type",
          "Is_laundering", "Laundering_type")
OUTCOME_HEADER = ("source_row", "utc_second", "payment_format", "label", "episode_id", "scenario_family")
FORMATS = ("ACH", "Cheque", "Credit Card", "Debit Card", "Cash Deposit", "Cash Withdrawal", "Cross-border")
POSITIVE_FORMATS = ("Cheque", "Credit Card", "Cross-border")
CURRENCIES = ("US Dollar", "Euro", "British Pound", "Canadian Dollar")
CRYPTO = ["openssl", "enc", "-aes-256-ctr", "-pbkdf2", "-iter", "200000", "-md", "sha256", "-salt"]
SHAPES = {
    "relay": [(0, 1), (1, 2), (2, 3), (3, 4)],
    "loop": [(0, 1), (1, 2), (2, 3), (3, 0)],
    "converge_then_distribute": [(0, 3), (1, 3), (2, 3), (3, 4), (3, 5)],
    "distribute_then_converge": [(0, 1), (0, 2), (0, 3), (1, 4), (2, 4), (3, 4)],
}
HELD_SHAPES = {
    "relay": [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5)],
    "loop": [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)],
    "converge_then_distribute": [(0, 4), (1, 4), (2, 4), (3, 4), (4, 5), (4, 6), (4, 7)],
    "distribute_then_converge": [(0, 1), (0, 2), (1, 3), (2, 4), (3, 5), (4, 5)],
}


def sha(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def save(path, data):
    with Path(path).open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2, allow_nan=False)
        file.write("\n")


def rng(seed, *key):
    return random.Random(":".join(map(str, (seed, *key))))


def population(config):
    seed = config["seed"]
    accounts = [f"pair-{seed}-{index:05d}" for index in range(config["accounts"])]
    weights_rng, currency_rng = rng(seed,"weights"),rng(seed,"currency")
    weights = list(accumulate(weights_rng.lognormvariate(0,1.2) for _ in accounts))
    paid = dict(zip(accounts, currency_rng.choices(CURRENCIES,weights=(55,25,13,7),k=len(accounts))))
    return accounts, weights, paid


def event(t, sender, receiver, amount, fmt, paid, fx, label, episode, shape):
    denomination = paid[sender]
    alternatives = [currency for currency in CURRENCIES if currency != denomination]
    incoming = alternatives[int(fx/0.65*len(alternatives))] if fmt=="Cross-border" and fx<0.65 else denomination
    return t,sender,receiver,round(max(amount,0.01),2),fmt,denomination,incoming,label,episode,shape


def generate_day(config, accounts, weights, paid, day):
    seed = config["seed"]
    midnight = config["start"] + day*DAY
    count = config["daily_background"]
    sender_rng, receiver_rng = rng(seed,day,"sender"),rng(seed,day,"receiver")
    senders = sender_rng.choices(accounts,cum_weights=weights,k=count)
    receivers = receiver_rng.choices(accounts,cum_weights=weights,k=count)
    format_rng,clock_rng = rng(seed,day,"format"),rng(seed,day,"clock")
    methods = format_rng.choices(FORMATS,weights=(22,17,24,20,5,5,7),k=count)
    amount_rng,fx_rng = rng(seed,day,"amount"),rng(seed,day,"fx")
    background = []
    for sender,receiver,fmt in zip(senders,receivers,methods):
        if sender == receiver:
            receiver = accounts[(int(sender.rsplit("-",1)[-1])+1)%len(accounts)]
        hour = clock_rng.randrange(24) if clock_rng.random()<0.35 else clock_rng.randrange(8,21)
        time = midnight+hour*3600+clock_rng.randrange(3600)
        background.append(event(time,sender,receiver,amount_rng.lognormvariate(5.7,1.3),
                                fmt,paid,fx_rng.random(),0,"",""))

    # Matched benign and tagged scenario families always draw from the common 10,000-account pool.
    common = accounts[:10000]
    families = tuple(SHAPES)

    def episode(indicator,index):
        stream = rng(seed,day,"tagged" if indicator else "benign",index)
        fmt = POSITIVE_FORMATS[index] if indicator else stream.choice(FORMATS)
        family = families[(day-1+index)%len(families)] if indicator else stream.choice(families)
        novel = indicator and config["held_shapes"] and day>config["evaluation_days"]//2
        motif = (HELD_SHAPES if novel else SHAPES)[family]
        members = stream.sample(common,max(max(pair) for pair in motif)+1)
        amount = stream.lognormvariate(5.8,1.15)
        time = midnight + stream.randrange(1,21)*3600 + stream.randrange(1800)
        id_ = f"{'tagged' if indicator else 'benign'}-{day}-{index}"
        for a,b in motif:
            time += stream.randint(40,540)
            yield event(time,members[a],members[b],amount*stream.uniform(0.65,1.35),
                        fmt,paid,stream.random(),indicator,id_,("held_" if novel else "")+family)

    controls = [list(episode(0,i)) for i in range(config["daily_benign"])]
    positives = [item for idx in range(3) for item in episode(1,idx)] if day else []
    return background,controls,positives


def generate(config, folder, custody):
    folder.mkdir(mode=0o700)
    custody.mkdir(mode=0o700)
    registration_path = folder/"configuration.json"
    save(registration_path,config)
    key = custody/"outcome.key"
    key.write_text(secrets.token_hex(32)+"\n")
    key.chmod(0o600)
    accounts, weights, paid = population(config)
    archive = folder/"features.zip"
    plain = io.StringIO(newline="")
    outcomes = csv.writer(plain,lineterminator="\n")
    outcomes.writerow(OUTCOME_HEADER)
    support, format_counts = Counter(),Counter()
    positive_days = {fmt:set() for fmt in POSITIVE_FORMATS}
    positive_instances = {fmt:set() for fmt in POSITIVE_FORMATS}
    positive_families = {fmt:set() for fmt in POSITIVE_FORMATS}
    paired = {k:hashlib.sha256() for k in ("common_background","common_benign","tagged")}
    clock = [f"{s//3600:02d}:{s//60%60:02d}:{s%60:02d}" for s in range(DAY)]
    history = position = 0
    initial_day = datetime.fromtimestamp(config["start"],timezone.utc).date()
    with ZipFile(archive,"x",compression=ZIP_DEFLATED) as payload,payload.open("SAML-D.csv","w") as member:
        with io.TextIOWrapper(member,encoding="utf-8",newline="") as sink:
            writer = csv.writer(sink,lineterminator="\n")
            writer.writerow(HEADER)
            for day in range(config["evaluation_days"]+1):
                date = (initial_day+timedelta(days=day)).isoformat()
                background,controls,positives = generate_day(config,accounts,weights,paid,day)
                common_controls = [e for episode in controls[:8] for e in episode]
                for key_name, records in (("common_background",background[:12000]),
                                          ("common_benign",common_controls),("tagged",positives)):
                    paired[key_name].update(repr(records).encode())
                events = background+[e for episode in controls for e in episode]+positives
                if day==0:  # Mark a full 24 hours of observed prior history.
                    events.append(event(config["start"],accounts[0],accounts[1],25,"ACH",paid,0.9,0,"",""))
                for stamp,sender,receiver,amount,fmt,currency,received,label,episode,family in sorted(events,key=lambda e:e[0]):
                    writer.writerow((clock[stamp%DAY],date,sender,receiver,f"{amount:.2f}",currency,received,"","",fmt,"",""))
                    outcomes.writerow((position,stamp,fmt,label,episode,family))
                    position += 1
                    if day==0:
                        history += 1
                    else:
                        format_counts[fmt] += 1
                        if label:
                            support[fmt] += 1
                            positive_days[fmt].add(day)
                            positive_instances[fmt].add(episode)
                            positive_families[fmt].add(family)
    payload = plain.getvalue().encode()
    sealed = folder/"outcomes.enc"
    with sealed.open("xb") as output:
        subprocess.run(CRYPTO+["-pass",f"file:{key}"],input=payload,stdout=output,check=True)
    with ZipFile(archive) as compressed,compressed.open("SAML-D.csv") as source:
        csv_hash = hashlib.file_digest(source,"sha256").hexdigest()
    save(folder/"dataset.json",{
        "configuration_sha256":sha(registration_path),
        "rows":position,"warmup_rows":history,"start":config["start"],
        "evaluation_start":config["start"]+DAY,
        "evaluation_stop":config["start"]+DAY*(config["evaluation_days"]+1),
        "features_archive_sha256":sha(archive),"features_csv_sha256":csv_hash,
        "outcomes_cipher_sha256":sha(sealed),"outcomes_plain_sha256":hashlib.sha256(payload).hexdigest(),
        "paired_stream_sha256":{k:v.hexdigest() for k,v in paired.items()},
        "evaluation_transactions_by_format":dict(format_counts),
        "evaluation_positives_by_format":dict(support),
        "positive_support":{fmt:{"positives":support[fmt],"days":len(positive_days[fmt]),
                                 "instances":len(positive_instances[fmt]),"families":sorted(positive_families[fmt])}
                            for fmt in POSITIVE_FORMATS},
    })

if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for item in ("configuration","folder","custody"):
        parser.add_argument("--"+item, type=Path, required=True)
    args = parser.parse_args()
    generate(json.loads(args.configuration.read_bytes()),args.folder,args.custody)
