"""Audit transaction context with aggregate, read-only checks of local inputs."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
from datetime import date, timedelta
import gzip
import hashlib
import io
import json
from pathlib import Path
from statistics import median
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CARD_STUDY = HERE.parent / "card_false_alert_study_20261212"
sys.path.insert(0, str(CARD_STUDY))
import study as card_study


CONTEXT = {
    "authorization": ("authorization", "authorisation", "authcode", "authstatus", "authorizedat"),
    "settlement": ("settlement", "settledat", "settledamount", "capturetime", "capturestatus"),
    "reversal": ("reversal", "reversedat", "chargeback", "refund"),
    "merchant": ("merchant", "mcc"),
    "stable_transaction_id": ("transactionid", "tranid", "txnid", "eventid"),
    "information_availability_time": ("availableat", "observedat", "ingestedat", "receivedat", "recordedat"),
}
FORMATS = ("credit card", "cheque")


def load(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as raw:
        return hashlib.file_digest(raw, "sha256").hexdigest()


def field_matches(header):
    fields = {name: "".join(ch for ch in name.lower() if ch.isalnum()) for name in header}
    return {
        family: [name for name, normalized in fields.items()
                 if (normalized in aliases if family == "stable_transaction_id" else
                     any(alias in normalized for alias in aliases))]
        for family, aliases in CONTEXT.items()
    }


@contextmanager
def source_rows(path, member=None):
    if member is None:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield csv.reader(stream)
        return
    with ZipFile(path) as archive, archive.open(member) as raw:
        if member.endswith(".gz"):
            with gzip.GzipFile(fileobj=raw) as packed, io.TextIOWrapper(packed, encoding="utf-8-sig", newline="") as text:
                yield csv.reader(text)
        else:
            with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
                yield csv.reader(text)


def census(path, member=None, *, fmt, label, timestamps, check_card_fingerprint=False):
    with source_rows(path, member) as source:
        header = next(source)
        matches = field_matches(header)
        fmt_i, label_i = header.index(fmt), header.index(label)
        time_i = [header.index(field) for field in timestamps]
        populations = defaultdict(Counter)
        present = defaultdict(Counter)
        nonempty = {field: header.index(field) for family in matches.values() for field in family}
        previous = earliest = latest = None
        by_endpoints, exact = set(), set()
        duplicate_pairs = duplicate_fingerprints = card_rows = 0
        if check_card_fingerprint:
            endpoints_i = [header.index(x) for x in ("Sender_account", "Receiver_account")]
            fingerprint_i = [i for i, name in enumerate(header) if name not in (label, "Laundering_type")]
        for line, row in enumerate(source, start=2):
            if len(row) != len(header):
                raise ValueError(f"{path.name} width differs on line {line}")
            stamp = tuple(row[i] for i in time_i)
            earliest = stamp if earliest is None else min(earliest, stamp)
            latest = stamp if latest is None else max(latest, stamp)
            fmt_value = row[fmt_i].strip().casefold()
            raw = row[label_i].strip().lower()
            label_value = {"0": "negative", "1": "positive", "false": "negative", "true": "positive"}.get(raw, "unavailable")
            populations[fmt_value][label_value] += 1
            if fmt_value in FORMATS:
                for field, index in nonempty.items():
                    if row[index].strip():
                        present[f"{fmt_value}/{label_value}"][field] += 1
            if check_card_fingerprint and fmt_value == "credit card":
                if previous is not None and stamp < previous:
                    raise ValueError("Card fingerprint check requires chronological input")
                if previous != stamp:
                    exact.clear()
                    by_endpoints.clear()
                    previous = stamp
                pair = tuple(row[i] for i in endpoints_i)
                fingerprint = tuple(row[i] for i in fingerprint_i)
                duplicate_pairs += pair in by_endpoints
                duplicate_fingerprints += fingerprint in exact
                by_endpoints.add(pair)
                exact.add(fingerprint)
                card_rows += 1
    result = {
        "file_sha256": sha(path), "archive_member": member, "header": header, "context_header_matches": matches,
        "rows": sum(sum(group.values()) for group in populations.values()),
        "by_payment_format": {name: {label: counts[label] for label in ("positive", "negative", "unavailable")}
                              for name, counts in sorted(populations.items())},
        "time_range": {"columns": timestamps, "first": earliest, "last": latest},
        "nonempty_context_columns_in_card_and_cheque": {name: dict(counts) for name, counts in sorted(present.items())},
    }
    if check_card_fingerprint:
        result["in_file_credit_card_duplicate_check"] = {
            "rows_checked": card_rows,
            "extra_rows_with_same_time_and_directed_accounts": duplicate_pairs,
            "extra_rows_with_same_full_nonoutcome_fingerprint": duplicate_fingerprints,
        }
    return result


def schema_only(path, member):
    with source_rows(path, member) as reader:
        header = next(reader)
    return {"archive_member": member, "header": header, "context_header_matches": field_matches(header)}


def identity_inventory(path):
    result = schema_only(path, "train_identity.csv")
    keys = set()
    extra = missing = total = 0
    with source_rows(path, result["archive_member"]) as rows:
        index = next(rows).index("TransactionID")
        for row in rows:
            total += 1
            key = row[index].strip()
            if not key:
                missing += 1
                continue
            extra += key in keys
            keys.add(key)
    return {**result, "file_sha256": sha(path), "rows": total, "duplicate_id_extra_rows": extra,
            "missing_ids": missing, "join_status": "companion_ledger_unavailable"}


def matched_amount(work, prior_stress, model):
    args = SimpleNamespace(work=work, prior_work=prior_stress, model=model)
    registration = card_study.inputs(args)
    cohorts, _ = card_study.development(args, registration, include_profile=False)
    by_seed, pooled_pairs, pooled_near_pairs = [], [], []
    for cohort in cohorts:
        seed = cohort["seed"]
        ident = f"{seed}_{registration['design']['development_condition']}"
        archive = prior_stress / "cohorts" / ident / "features.zip"
        data = load(archive.parent / "dataset.json")
        if sha(archive) != data["features_archive_sha256"]:
            raise ValueError("Development scoring archive hash differs")
        rows, labels = cohort["rows"], cohort["labels"]
        scores, _, admitted = cohort["decisions"][card_study.BASE]
        card_code = cohort["schema"]["payment_format_codes"].index("Credit Card")
        indices = np.flatnonzero(admitted & (rows["payment_format"] == card_code))
        positions = {int(rows["source_row"][i]): i for i in indices}
        controls, positives = defaultdict(list), defaultdict(list)
        same_currency = Counter()
        with source_rows(archive, "SAML-D.csv") as records:
            header = next(records)
            form, paid, received, amount, clock, day = (
                header.index(k) for k in ("Payment_type", "Payment_currency", "Received_currency", "Amount", "Time", "Date")
            )
            for position, row in enumerate(records):
                if position not in positions:
                    continue
                i = positions.pop(position)
                stamp = int(rows["timestamp"][i])
                iso_day = (date(1970, 1, 1) + timedelta(days=stamp // 86400)).isoformat()
                if row[form] != "Credit Card" or row[day] != iso_day or row[clock] != (
                    f"{stamp // 3600 % 24:02d}:{stamp // 60 % 60:02d}:{stamp % 60:02d}"
                ):
                    raise ValueError("Matched source row differs from scoring index")
                group = "true_positive" if labels[i] else "false_alert"
                if row[paid] != row[received] or not row[paid]:
                    continue
                same_currency[group] += 1
                key = (iso_day, row[paid])
                (positives if labels[i] else controls)[key].append((float(scores[i]), float(row[amount])))
        if positions:
            raise ValueError("Matched-control source rows missing")
        pairs, near_pairs = match_amounts(positives, controls)
        pooled_pairs.extend(pairs)
        pooled_near_pairs.extend(near_pairs)
        by_seed.append({
            "seed": seed,
            "known_true_positives": int(np.count_nonzero(labels[indices])),
            "known_false_alerts": int(np.count_nonzero(~labels[indices])),
            "same_currency_nonempty": dict(same_currency), "exact_score": pair_summary(pairs),
            "within_0_01_score_including_exact": pair_summary(near_pairs),
        })
    return {
        "context": "Recorded current native amount, an existing field, used only as an overlap control.",
        "matching": ("Within each seed, UTC day and recorded currency, prioritize exact frozen-score pairs. "
                     "Then match in source order to the closest unused false-alert score within 0.01."),
        "historical_outcomes_previously_opened": True, "seeds": by_seed,
        "pooled_exact_score": pair_summary(pooled_pairs),
        "pooled_within_0_01_score_including_exact": pair_summary(pooled_near_pairs),
    }


def match_amounts(positives, controls):
    exact, nearby = [], []
    for group, positive_rows in positives.items():
        remaining = positive_rows.copy()
        available = controls.get(group, []).copy()
        for tolerance, matches in ((0.0, exact), (0.01, nearby)):
            unmatched = []
            for score, positive_amount in remaining:
                if available:
                    index = min(range(len(available)), key=lambda i: abs(available[i][0] - score))
                    if abs(available[index][0] - score) <= tolerance:
                        _, negative_amount = available.pop(index)
                        matches.append((positive_amount, negative_amount))
                        continue
                unmatched.append((score, positive_amount))
            remaining = unmatched
    return exact, exact + nearby


def pair_summary(pairs):
    return {"pairs": len(pairs),
            "positive_amount_higher": sum(tp > fp for tp, fp in pairs),
            "positive_amount_lower": sum(tp < fp for tp, fp in pairs),
            "same_amount": sum(tp == fp for tp, fp in pairs),
            "median_positive_to_false_alert_amount_ratio": median(tp / fp for tp, fp in pairs) if pairs else None}


def run(args):
    published = load(HERE / "evidence.json")
    sources = {
        "saml_d_v2": args.samld,
        "ibm_hi_small": args.ibm,
        "amlsim_bank_mixed": args.amlsim,
        "ibm_li_small_prepared": args.ibm_li,
    }
    for name, path in sources.items():
        card_study.verify_file(path, published["history_sources"][name]["file_sha256"])
    if args.identity.is_file():
        card_study.verify_file(args.identity, published["identity_sidecar"]["file_sha256"])
    for name, digest in published["reference_locks"].items():
        card_study.verify_file(CARD_STUDY / name, digest)
    lock = load(CARD_STUDY / "confirmation_lock.json")
    original = lock["models"]["frozen"]
    baseline = load(CARD_STUDY / "confirmation_results.json")
    registration = load(CARD_STUDY / "registration.json")
    card_study.verify_releases(registration["releases"])
    if sha(args.model) != original["sha256"] or original != registration["incumbent"]:
        raise ValueError("Frozen reference differs")
    prior_audit = load(HERE.parent / "saml_d_transfer_20261211" / "phase1_data_audit.json")
    samld = census(args.samld, "SAML-D.csv", fmt="Payment_type", label="Is_laundering", timestamps=("Date", "Time"),
                   check_card_fingerprint=True)
    if samld["rows"] != prior_audit["rows"] or samld["file_sha256"] != prior_audit["archive_sha256"]:
        raise ValueError("SAML-D source differs from earlier audit")
    print("Scanned SAML-D", samld["rows"], flush=True)
    ibm = census(args.ibm, fmt="Payment Format", label="Is Laundering", timestamps=("Timestamp",))
    print("Scanned IBM HI-Small", ibm["rows"], flush=True)
    amlsim_file = args.amlsim
    amlsim = census(amlsim_file, "data/bank_mixed/transactions.csv.gz", fmt="tx_type", label="is_sar",
                    timestamps=("tran_timestamp",))
    amlsim["historical_alert_sidecar"] = schema_only(amlsim_file, "data/bank_mixed/alert_transactions.csv.gz")
    print("Scanned AMLSim", amlsim["rows"], flush=True)
    generated = {}
    for config in lock["configurations"]:
        seed = config["seed"]
        folder = args.card_work / "cohorts" / f"{seed}_{config['condition']}"
        data = load(folder / "dataset.json")
        archive = folder / "features.zip"
        if sha(archive) != data["features_archive_sha256"]:
            raise ValueError("Card study archive hash differs")
        metrics = next(entry for entry in baseline["per_seed"] if entry["seed"] == seed)
        generated[str(seed)] = {
            **schema_only(archive, "SAML-D.csv"), "file_sha256": data["features_archive_sha256"],
            "total_rows_with_history": data["rows"], "card_and_cheque_support": {
                fmt: {k: metrics["per_format"]["frozen"][fmt]["causal_daily_cap"][k]
                      for k in ("transactions", "positives")} for fmt in ("Credit Card", "Cheque")},
            "dates": [data["evaluation_start"], data["evaluation_stop"]], "outcomes_previously_opened": True,
        }
    info = matched_amount(args.card_work, args.prior_stress, args.model)
    transxion = load(HERE.parent / "transxion_eda_20261116" / "summary.json")
    profiles = transxion["profiles"]
    li = args.ibm_li
    with source_rows(li) as reader:
        li_header = next(reader)
    card_study.verify_releases(registration["releases"])
    result = {
        "status": "stopped_missing_context_and_fresh_holdout",
        "training_runs": 0,
        "frozen_model": original,
        "reference_locks": {name: sha(CARD_STUDY / name) for name in (
            "registration.json", "confirmation_lock.json", "confirmation_results.json", "score_seals.json")},
        "history_sources": {"saml_d_v2": samld, "ibm_hi_small": ibm, "amlsim_bank_mixed": amlsim,
                            "ibm_li_small_prepared": {"header": li_header, "file_sha256": sha(li),
                                "context_header_matches": field_matches(li_header)}},
        "identity_sidecar": identity_inventory(args.identity) if args.identity.is_file() else None,
        "transxion_historical_merchant_profile": profiles["merchant.csv"],
        "transxion_deletion_record_sha256": sha(HERE.parent / "transxion_eda_20261116" / "dataset_deletion_record.json"),
        "opened_synthetic_cohorts": generated,
        "development_matched_amount": info,
        "manual_review_only_release_hashes": registration["releases"],
    }
    with args.out.open("x") as output:
        json.dump(result, output, indent=2, allow_nan=False)
        output.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("samld", "identity", "card-work", "prior-stress", "model", "out"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    parser.add_argument("--ibm", type=Path, default=REPO / "HI-Small_Trans.csv")
    parser.add_argument("--amlsim", type=Path, default=REPO /
                        "event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/input/amlsim_banks_v2.1.zip")
    parser.add_argument("--ibm-li", type=Path, default=REPO /
                        "event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/graph/LI-Small_Clean.csv")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Select a fresh audit output path")
    run(args)
