"""Verify published ML evidence and any explicitly supplied private artifacts."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ML = ROOT / "reports/ml"
TRANSFER = ML / "saml_d_transfer_20261211"
APPROACH = ML / "approach_comparison_20261212"
CARD = ML / "card_false_alert_study_20261212"
STRESS = ML / "stress_feature_confirmation_20261212"


def read(path):
    return json.loads(path.read_bytes())


def verify(path, expected):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}: expected {expected}, got {actual}")


def verify_files(directory, records):
    directory = directory.resolve()
    for name, digest in records.items():
        path = (directory / name).resolve()
        if not path.is_relative_to(directory):
            raise ValueError(f"Artifact path escapes {directory}: {name}")
        verify(path, digest)


def verify_published():
    card = read(CARD / "verification.json")
    verify_files(CARD, card["artifacts_sha256"])
    approach = read(APPROACH / "model_lock.json")
    verify_files(TRANSFER, approach["prior_evidence_sha256"])
    verify_files(ROOT, approach["code_sha256"])
    stress = read(STRESS / "confirmation_registration.json")
    verify_files(ROOT, stress["code_sha256"])
    confirm = read(STRESS / "confirmation_evaluation.json")
    verify(STRESS / "confirmation_registration.json", confirm["confirmation_registration_sha256"])
    results = read(APPROACH / "evaluation.json")
    verify(APPROACH / "score_seal.json", results["seal_sha256"])
    verify(APPROACH / "model_lock.json", results["lock_sha256"])
    releases = card["protected_release_hashes"]
    if releases != approach["prior_release_sha256"] or releases != stress["release_hashes"]:
        raise ValueError("Published release digests disagree")
    verify_files(ROOT, releases)
    for name in releases:
        release = read(ROOT / name)
        if release["release_status"] != "manual_review_only" or release["automated_actions_allowed"] is not False:
            raise ValueError(f"Unexpected release policy in {name}")


def verify_bundle(path, dataset):
    entry = read(TRANSFER / "phase2_verification.json")["bundles"][dataset]
    verify(path / "manifest.json", entry["manifest_sha256"])
    manifest = entry["manifest"]
    verify_files(path, {
        "schema.json": manifest["schema_json"]["sha256"],
        "features.f32": manifest["features_f32"]["sha256"],
        "rows.bin": manifest["rows_bin"]["sha256"],
    })


def verify_seals(directory, seal, filename_key):
    for method in seal["methods"].values():
        verify_files(directory, {part[filename_key]: part["sha256"] for part in method.values()})


def verify_approach_run(path):
    lock = read(APPROACH / "model_lock.json")
    verify(path / "lock.json", read(APPROACH / "evaluation.json")["lock_sha256"])
    verify(path / "seal.json", read(APPROACH / "evaluation.json")["seal_sha256"])
    verify_files(path / "features", lock["amount_sidecar_sha256"])
    verify_files(path, {f"{name}.txt": lock["models"][name]["sha256"]
                        for name in ("target_graph", "target_amount")})
    verify_seals(path, read(APPROACH / "score_seal.json"), "filename")


def verify_card_run(path):
    lock = read(CARD / "confirmation_lock.json")
    verify_files(path, {model["filename"]: model["sha256"]
                        for model in lock["models"].values() if "filename" in model})
    seals = read(CARD / "score_seals.json")["cohorts"]
    for name, seal in seals.items():
        cohort = path / "cohorts" / name
        verify(cohort / "seal.json", seal["sha256"])
        record = seal["record"]
        verify_files(cohort, {
            "configuration.json": record["configuration_sha256"],
            "dataset.json": record["dataset_sha256"],
            "outcomes.enc": record["sealed_outcomes_sha256"],
            "graph/manifest.json": record["graph_manifest_sha256"],
        })
        for method, data in record["methods"].items():
            verify_files(cohort, {
                f"{method}_scores.npy": data["scores_sha256"],
                f"{method}_admitted.npy": data["admitted_sha256"],
            })


def main():
    options = {
        "samld-archive": lambda p: verify(p, read(TRANSFER / "phase1_data_audit.json")["archive_sha256"]),
        "ibm-ledger": lambda p: verify(p, read(TRANSFER / "phase2_verification.json")
                                      ["bundles"]["ibm-hi-small"]["manifest"]["source"]["source_csv_sha256"]),
        "samld-bundle": lambda p: verify_bundle(p, "saml-d-v2"),
        "ibm-bundle": lambda p: verify_bundle(p, "ibm-hi-small"),
        "ibm-model": lambda p: verify(p, read(TRANSFER / "phase3_model_lock.json")
                                      ["methods"]["lightgbm"]["model_sha256"]),
        "transfer-scores": lambda p: verify_seals(p, read(TRANSFER / "phase4_score_seal.json"), "file"),
        "approach-run": verify_approach_run,
        "graph-model": lambda p: verify(p, read(CARD / "registration.json")["incumbent"]["sha256"]),
        "card-run": verify_card_run,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    for name in options:
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args()
    try:
        verify_published()
        print("Verified published code, locks, results and four manual-review-only release files.")
        for name, check in options.items():
            path = getattr(args, name.replace("-", "_"))
            if path is not None:
                check(path)
                print(f"Verified --{name}.")
        omitted = [f"--{name}" for name in options if getattr(args, name.replace("-", "_")) is None]
        if omitted:
            print("Private inputs not supplied: " + ", ".join(omitted))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Verification failed: {error}\n")


if __name__ == "__main__":
    main()
