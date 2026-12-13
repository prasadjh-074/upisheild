"""Score SAML-D from Phase 2 features and seal decisions before joining labels."""

import argparse
from pathlib import Path
import time

import lightgbm as lgb
import numpy as np

from transfer_protocol import (
    CAP, PROTOCOL_HASH, SAML_START, SAML_STOP, SCHEMA_HASH, assert_lock,
    causal_admissions, load_bundle, rule_scores, sha256, write_json_new,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("bundle", "protocol", "lock", "model", "out-dir"):
        parser.add_argument(f"--{arg}", required=True, type=Path)
    args = parser.parse_args()
    if sha256(args.protocol) != PROTOCOL_HASH:
        raise ValueError("Registration differs from the pre-training experiment")
    model_lock = assert_lock(args.lock, args.model, SCHEMA_HASH)
    manifest, schema, features, rows = load_bundle(args.bundle)
    if manifest["source"]["dataset"] != "saml-d-v2" or len(rows) != SAML_STOP:
        raise ValueError("Expected the pinned SAML-D v2 feature population")
    model = lgb.Booster(model_file=str(args.model))
    columns = schema["feature_columns"]
    if model.feature_name() != columns:
        raise ValueError("Serving feature order differs from training")
    start = time.monotonic()
    args.out_dir.mkdir(mode=0o700)
    evaluation = slice(SAML_START, SAML_STOP)
    matrix, timestamps = features[evaluation], rows["timestamp"][evaluation]
    methods = {}
    for name, dtype in (("rules", "float32"), ("lightgbm", "float64")):
        score_path = args.out_dir / f"{name}_scores.npy"
        scores = np.lib.format.open_memmap(score_path, mode="w+", dtype=dtype, shape=(len(matrix),))
        for left in range(0, len(matrix), 200_000):
            right = min(left + 200_000, len(matrix))
            batch = matrix[left:right]
            if name == "rules":
                scores[left:right] = rule_scores(batch, columns)
            else:
                scores[left:right] = model.predict(batch, num_threads=4)
        scores.flush()
        admitted = causal_admissions(scores, timestamps, model_lock["methods"][name]["threshold"], CAP)
        admitted_path = args.out_dir / f"{name}_admitted.npy"
        np.save(admitted_path, admitted, allow_pickle=False)
        methods[name] = {
            "scores": {"file": score_path.name, "sha256": sha256(score_path)},
            "admitted": {"file": admitted_path.name, "sha256": sha256(admitted_path)},
        }
        print(f"{name}: {len(scores):,} rows scored, {np.count_nonzero(admitted):,} admitted", flush=True)
    write_json_new(args.out_dir / "seal.json", {
        "lock_sha256": sha256(args.lock), "protocol_sha256": PROTOCOL_HASH,
        "bundle_manifest_sha256": sha256(args.bundle / "manifest.json"),
        "eval_start": SAML_START, "eval_stop": SAML_STOP, "cap": CAP, "methods": methods,
    })
    print(f"Sealed both methods in {time.monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    main()
