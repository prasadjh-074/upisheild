"""Create the fixed scoring ledger and a separately sealed outcome file."""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import secrets
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile


HERE = Path(__file__).resolve().parent
DAY = 86400
HEADER = ("Time", "Date", "Sender_account", "Receiver_account", "Amount", "Payment_currency",
          "Received_currency", "Sender_bank_location", "Receiver_bank_location", "Payment_type",
          "Is_laundering", "Laundering_type")
LABEL_HEADER = ("source_row", "utc_second", "payment_format", "label", "episode_id", "scenario_family")
FORMATS = ("ACH", "Cheque", "Credit Card", "Debit Card", "Cash Deposit", "Cash Withdrawal", "Cross-border")
CURRENCIES = ("US Dollar", "Euro", "British Pound", "Canadian Dollar")
CRYPTO = ["openssl", "enc", "-aes-256-ctr", "-pbkdf2", "-iter", "200000", "-md", "sha256", "-salt"]
SHAPES = {
    "relay": [(0, 1), (1, 2), (2, 3), (3, 4)],
    "loop": [(0, 1), (1, 2), (2, 3), (3, 0)],
    "converge_then_distribute": [(0, 3), (1, 3), (2, 3), (3, 4), (3, 5)],
    "distribute_then_converge": [(0, 1), (0, 2), (0, 3), (1, 4), (2, 4), (3, 4)],
}


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def save(path, record):
    with path.open("x") as file:
        json.dump(record, file, indent=2, allow_nan=False)
        file.write("\n")


def simulate(config):
    rng = random.Random(config["seed"])
    accounts = [f"run01-{index:05d}" for index in range(config["accounts"])]
    start = int(datetime.fromisoformat(config["clock_start_utc"]).timestamp())
    warmup_days = config["warmup_days"]
    days = warmup_days + config["evaluation_days"]
    activity = [math.exp(rng.gauss(0, 1.2)) for _ in accounts]
    preferred_currency = dict(zip(accounts, rng.choices(CURRENCIES, weights=(55, 25, 13, 7), k=len(accounts))))
    formats = config["positive_formats_per_day"]
    families = config["scenario_families"]

    def row(t, sender, receiver, amount, fmt, positive=0, episode="", family=""):
        paid = preferred_currency[sender]
        received = paid
        if fmt == "Cross-border" and rng.random() < 0.65:
            received = rng.choice([c for c in CURRENCIES if c != paid])
        return t, sender, receiver, round(max(0.01, amount), 2), fmt, paid, received, positive, episode, family

    def episode(hour_start, fmt, family, ident, positive):
        shape = SHAPES[family]
        members = rng.sample(accounts, max(max(pair) for pair in shape)+1)
        amount = rng.lognormvariate(5.8, 1.15)
        tick = hour_start + rng.randrange(0, 1800)
        for left, right in shape:
            tick += rng.randint(40, 540)
            yield row(tick, members[left], members[right], amount * rng.uniform(0.65, 1.35),
                      fmt, positive, ident, family)

    for offset in range(days):
        midnight = start + offset * DAY
        count = config["background_transactions_per_day"]
        senders = rng.choices(accounts, weights=activity, k=count)
        receivers = rng.choices(accounts, weights=activity, k=count)
        methods = rng.choices(FORMATS, weights=(22, 17, 24, 20, 5, 5, 7), k=count)
        events = []
        if offset == 0:
            events.append(row(midnight, accounts[0], accounts[1], rng.lognormvariate(5.7, 1.3), "ACH"))
        for sender, receiver, fmt in zip(senders, receivers, methods):
            if sender == receiver:
                receiver = rng.choice(accounts)
            hour = rng.randrange(24) if rng.random() < 0.35 else rng.randrange(8, 21)
            tick = midnight + hour*3600 + rng.randrange(3600)
            amount = rng.lognormvariate(5.7, 1.3)
            events.append(row(tick, sender, receiver, amount, fmt))
        for index in range(config["benign_episodes_per_day"]):
            events.extend(episode(midnight+rng.randrange(1, 21)*3600, rng.choice(FORMATS),
                                  rng.choice(families), f"ordinary-{offset}-{index}", 0))
        if offset >= warmup_days:
            for index, fmt in enumerate(formats):
                family = families[(offset-warmup_days+index) % len(families)]
                events.extend(episode(midnight+rng.randrange(1, 21)*3600, fmt, family, f"tagged-{offset}-{index}", 1))
        yield from sorted(events, key=lambda event: event[0])


def generate(run, custody):
    registration = json.loads((run / "registration.json").read_bytes())
    config_path = HERE / "design.json"
    if sha(config_path) != registration["design_sha256"] or sha(Path(__file__)) != registration["generator_sha256"]:
        raise ValueError("Generator or design differs from registration")
    config = json.loads(config_path.read_bytes())
    archive, sealed = run / "features.zip", run / "outcomes.enc"
    if any(path.exists() for path in (archive, sealed, run/"dataset.json")):
        raise FileExistsError("A generated experiment already exists in this directory")

    os.umask(0o077)
    custody.mkdir(mode=0o700)
    secret = custody / "label.key"
    secret.write_text(secrets.token_hex(32)+"\n")
    plaintext = io.StringIO(newline="")
    labels = csv.writer(plaintext, lineterminator="\n")
    labels.writerow(LABEL_HEADER)
    warmup_end = int(datetime.fromisoformat(config["clock_start_utc"]).timestamp()) + DAY*config["warmup_days"]
    positive_counts, format_counts = Counter(), Counter()
    scenarios = {fmt: Counter() for fmt in config["positive_formats_per_day"]}
    positive_days = {fmt: set() for fmt in scenarios}
    positive_episodes = {fmt: set() for fmt in scenarios}
    history = total = ties = 0
    previous = first = None
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as zipped:
        with zipped.open("SAML-D.csv", "w") as binary:
            with io.TextIOWrapper(binary, encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(HEADER)
                for position, (tick, sender, receiver, amount, fmt, paid, received, flag, ident, family) in enumerate(simulate(config)):
                    timestamp = datetime.fromtimestamp(tick, timezone.utc)
                    writer.writerow((timestamp.strftime("%H:%M:%S"), timestamp.strftime("%Y-%m-%d"), sender,
                                     receiver, f"{amount:.2f}", paid, received, "", "", fmt, "", ""))
                    labels.writerow((position, tick, fmt, flag, ident if flag else "", family if flag else ""))
                    ties += previous == tick
                    previous = tick
                    first = tick if first is None else first
                    total += 1
                    if tick < warmup_end:
                        history += 1
                    else:
                        format_counts[fmt] += 1
                        if flag:
                            positive_counts[fmt] += 1
                            scenarios[fmt][family] += 1
                            positive_days[fmt].add(tick//DAY)
                            positive_episodes[fmt].add(ident)

    content = plaintext.getvalue().encode()
    with sealed.open("xb") as blob:
        subprocess.run(CRYPTO + ["-pass", f"file:{secret}"], input=content, stdout=blob, check=True)
    with ZipFile(archive) as zipped, zipped.open("SAML-D.csv") as source:
        csv_digest = hashlib.file_digest(source, "sha256").hexdigest()
    report = {
        "registration_sha256": sha(run/"registration.json"),
        "features_archive_sha256": sha(archive), "features_csv_sha256": csv_digest,
        "sealed_outcomes_sha256": sha(sealed), "outcome_commitment_sha256": hashlib.sha256(content).hexdigest(),
        "rows": total, "warmup_rows": history, "warmup_start_inclusive": warmup_end-DAY*config["warmup_days"],
        "evaluation_start_inclusive": warmup_end, "evaluation_stop_exclusive": warmup_end+DAY*config["evaluation_days"],
        "first_observed_timestamp": first, "last_observed_timestamp": previous,
        "adjacent_timestamp_ties": ties,
        "evaluation_transactions_by_format": dict(format_counts),
        "evaluation_positives_by_format": dict(positive_counts),
        "positive_support": {
            fmt: {"positives": positive_counts[fmt], "positive_utc_days": len(positive_days[fmt]),
                  "scenario_instances": len(positive_episodes[fmt]), "positives_by_scenario_family": dict(scenarios[fmt])}
            for fmt in scenarios
        },
    }
    save(run/"dataset.json", report)
    print(json.dumps(report["positive_support"], indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run", type=Path, required=True)
    cli.add_argument("--custody", type=Path, required=True)
    args = cli.parse_args()
    generate(args.run, args.custody)
