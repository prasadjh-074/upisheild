"""Verify the Phase 2 feature contract and apply the locked chronological queue."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np


CAP = 100
IBM_TRAIN_STOP = 3_046_861
IBM_VAL_STOP = 4_062_781
SAML_START = 49_915
SAML_STOP = 9_504_852
SCHEMA_HASH = "d646b167d707f9d6a1c5573b5811f99690366951a3c55822ff5ba3f7219026c6"
PROTOCOL_HASH = "dd9fd545515905098cc87a3bcb0e8954a5b55f662622e0bad1ffab0333a7c9d7"
MANIFESTS = {
    "ibm-hi-small": "20af42c8957f50d087d5195d2bafe0dad845963efb5b49ea518342b058bb2751",
    "saml-d-v2": "a6d7614b3db86068185f5d1317efda29b79aa53350a78f897697802339ad4511",
}
ROW_DTYPE = np.dtype([("timestamp", "<i8"), ("source_row", "<u4"), ("payment_format", "u1")])


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json_new(path, data):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def load_bundle(path):
    path = Path(path)
    payload = (path / "manifest.json").read_bytes()
    manifest = json.loads(payload)
    if hashlib.sha256(payload).hexdigest() != MANIFESTS.get(manifest["source"]["dataset"]):
        raise ValueError("Feature bundle manifest differs from the verified Phase 2 run")
    length, width = manifest["feature_shape"]
    for name, field, size in (
        ("features.f32", "features_f32", length * width * 4),
        ("rows.bin", "rows_bin", length * ROW_DTYPE.itemsize),
        ("schema.json", "schema_json", manifest["schema_json"]["bytes"]),
    ):
        artifact = path / name
        if artifact.stat().st_size != size or sha256(artifact) != manifest[field]["sha256"]:
            raise ValueError(f"Feature bundle integrity check failed for {name}")
    if manifest["schema_json"]["sha256"] != SCHEMA_HASH or width != 33:
        raise ValueError("Feature schema differs from Phase 2")
    schema = json.loads((path / "schema.json").read_bytes())
    matrix = np.memmap(path / "features.f32", dtype="<f4", mode="r", shape=(length, width))
    rows = np.memmap(path / "rows.bin", dtype=ROW_DTYPE, mode="r", shape=(length,))
    return manifest, schema, matrix, rows


def causal_admissions(scores, timestamps, threshold, cap):
    scores, timestamps = np.asarray(scores), np.asarray(timestamps)
    if scores.ndim != 1 or scores.shape != timestamps.shape or cap <= 0:
        raise ValueError("Scores, timestamps, or daily cap are invalid")
    if np.any(timestamps[1:] < timestamps[:-1]) or not np.isfinite(scores).all():
        raise ValueError("Queue inputs must have finite scores and chronological order")
    admitted = np.zeros(scores.size, dtype=np.bool_)
    if threshold is None or scores.size == 0:
        return admitted
    utc_days = timestamps // 86400
    boundaries = np.r_[0, np.flatnonzero(utc_days[1:] != utc_days[:-1]) + 1, scores.size]
    for start, end in zip(boundaries[:-1], boundaries[1:]):
        eligible = np.flatnonzero(scores[start:end] >= threshold)
        admitted[start + eligible[:cap]] = True
    return admitted


def rule_scores(features, columns):
    names = {name: i for i, name in enumerate(columns)}
    points = np.zeros(len(features), dtype=np.float32)
    points += features[:, names["sender_in_peers_21600s"]] >= 3
    points += features[:, names["receiver_out_peers_21600s"]] >= 3
    points += ((features[:, names["sender_in_transfers_3600s"]] > 0) &
               (features[:, names["sender_out_transfers_3600s"]] > 0))
    points += features[:, names["pair_prior_transfers_86400s"]] >= 2
    return points


def assert_lock(lock_path, model_path, schema_sha256):
    lock = json.loads(Path(lock_path).read_bytes())
    if lock["protocol_sha256"] != PROTOCOL_HASH or lock["cap"] != CAP:
        raise ValueError("Training lock did not follow the registered protocol")
    if lock["schema_sha256"] != schema_sha256 or schema_sha256 != SCHEMA_HASH:
        raise ValueError("Training lock schema differs")
    if set(lock["methods"]) != {"rules", "lightgbm"}:
        raise ValueError("Expected exactly the registered two methods")
    for name, lower, upper in (("rules", 1, 4), ("lightgbm", 0, 1)):
        threshold = lock["methods"][name]["threshold"]
        if threshold is not None and (not math.isfinite(threshold) or not lower <= threshold <= upper):
            raise ValueError(f"Invalid frozen threshold for {name}")
    if sha256(model_path) != lock["methods"]["lightgbm"]["model_sha256"]:
        raise ValueError("Frozen LightGBM model hash differs")
    return lock
