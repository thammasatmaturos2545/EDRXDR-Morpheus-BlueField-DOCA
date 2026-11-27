from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd
import torch

os.umask(0o077)
INPUT = Path("/input")
OUTPUT = Path("/output")

FEATURES = [
    "ssh_auth_success", "ssh_auth_failure",
    "pam_session_open", "pam_session_close",
    "pam_auth_failure", "sudo_invocation",
]
COUNTS = {"train": 759, "validation": 287, "test": 271}

def need(ok, reason):
    if not ok:
        raise RuntimeError("BLOCKED: " + reason)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

plan = json.loads((INPUT / "manifest.json").read_bytes())
need(plan["schema"] == "step114-dfp-pilot-v1", "PILOT_SCHEMA")
need(plan["status"] == "experimental_dataset_only", "PILOT_STATUS")
need(plan["feature_order"] == FEATURES, "FEATURE_ORDER")

for flag in (
    "source_coverage_accepted",
    "model_reuse_approved",
    "model_validation_approved",
    "production_ready",
    "automated_response_allowed",
    "ai_severity_calibrated",
):
    need(plan.get(flag) is False, "UNSAFE_PLAN_" + flag)

code_manifest = Path("/code/source-manifest.json")
need(code_manifest.is_file(), "CPU_SOURCE_MANIFEST_MISSING")
manifest = json.loads(code_manifest.read_bytes())
adapted = manifest.get("adapted_sha256")
need(isinstance(adapted, dict) and bool(adapted), "INVALID_CPU_MANIFEST")

for name, digest in adapted.items():
    path = Path("/code/dfencoder_cpu") / name
    need(path.is_file() and sha(path) == digest, "CPU_SOURCE_HASH_MISMATCH")

sys.path.insert(0, "/code")
from dfencoder_cpu import AutoEncoder

torch.set_num_threads(2)
torch.manual_seed(42)
np.random.seed(42)

rows = {}
frames = {}

for part, expected in COUNTS.items():
    path = INPUT / (part + ".jsonl")
    need(path.is_file(), "MISSING_" + part)
    need(
        sha(path) == plan["partition_sha256"][part],
        "PARTITION_HASH_" + part
    )

    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    need(len(records) == expected, "PARTITION_COUNT_" + part)

    timestamps = []
    values = []

    for row in records:
        need(row["subject_ref"] == plan["subject_ref"], "SUBJECT_MISMATCH")
        need(row["endpoint_ref"] == plan["endpoint_ref"], "ENDPOINT_MISMATCH")
        need(row["feature_contract"] == plan["feature_contract"], "CONTRACT_MISMATCH")
        need(row["feature_order"] == FEATURES, "FEATURE_ORDER_MISMATCH")
        need(set(row["features"]) == set(FEATURES), "FEATURE_SET_MISMATCH")
        need(row.get("ai_score") is None, "UNEXPECTED_EXISTING_SCORE")
        need(row.get("production_ready") is False, "PRODUCTION_FLAG")
        need(row.get("automated_response_allowed") is False, "RESPONSE_FLAG")

        numbers = [row["features"][name] for name in FEATURES]
        need(
            all(type(v) is int and v >= 0 for v in numbers),
            "INVALID_FEATURE_VALUE"
        )
        need(
            sum(numbers) == len(row["membership_refs"]),
            "EVENT_FEATURE_MISMATCH"
        )

        stamp = datetime.fromisoformat(
            row["window_start_utc"].replace("Z", "+00:00")
        )
        need(stamp.tzinfo is not None, "TIMEZONE_MISSING")
        stamp = stamp.astimezone(timezone.utc)
        timestamps.append(stamp)
        values.append(numbers)

    need(
        timestamps == sorted(set(timestamps)),
        "DUPLICATE_OR_UNSORTED_WINDOWS_" + part
    )
    rows[part] = records
    frames[part] = pd.DataFrame(
        values, columns=FEATURES, dtype=np.float64
    )
    need(
        np.isfinite(frames[part].to_numpy()).all(),
        "NONFINITE_INPUT"
    )

need(
    max(datetime.fromisoformat(r["window_start_utc"].replace("Z","+00:00"))
        for r in rows["train"])
    <
    min(datetime.fromisoformat(r["window_start_utc"].replace("Z","+00:00"))
        for r in rows["validation"]),
    "TRAIN_VALIDATION_OVERLAP"
)
need(
    max(datetime.fromisoformat(r["window_start_utc"].replace("Z","+00:00"))
        for r in rows["validation"])
    <
    min(datetime.fromisoformat(r["window_start_utc"].replace("Z","+00:00"))
        for r in rows["test"]),
    "VALIDATION_TEST_OVERLAP"
)

model = AutoEncoder(
    encoder_layers=[16, 8],
    decoder_layers=[16],
    device="cpu",
    batch_size=32,
    eval_batch_size=64,
    progress_bar=False,
    verbose=False,
)

model.fit(frames["train"].copy(), epochs=5)

def score(model, part):
    result = np.asarray(
        model.get_anomaly_score(frames[part].copy()),
        dtype=np.float64
    )
    need(result.shape == (COUNTS[part],), "SCORE_SHAPE_" + part)
    need(np.isfinite(result).all(), "NONFINITE_SCORE_" + part)
    need((result >= 0).all(), "NEGATIVE_SCORE_" + part)
    return result

validation = score(model, "validation")
test = score(model, "test")

model_path = OUTPUT / "pilot-model-private.pkl"
with model_path.open("xb") as f:
    pickle.dump(model, f, protocol=pickle.HIGHEST_PROTOCOL)
model_hash = sha(model_path)

# Reload only the model created by this isolated experiment.
with model_path.open("rb") as f:
    reloaded = pickle.load(f)

need(isinstance(reloaded, AutoEncoder), "RELOAD_MODEL_TYPE")
need(str(reloaded.device) == "cpu", "RELOAD_DEVICE")
need(set(reloaded.numeric_fts) == set(FEATURES), "RELOAD_FEATURES")
need(
    np.allclose(validation, score(reloaded, "validation"), rtol=1e-6, atol=1e-8),
    "VALIDATION_RELOAD_PARITY"
)
need(
    np.allclose(test, score(reloaded, "test"), rtol=1e-6, atol=1e-8),
    "TEST_RELOAD_PARITY"
)

for part, scores in (("validation", validation), ("test", test)):
    with (OUTPUT / (part + "-scores-private.jsonl")).open("x") as f:
        for row, value in zip(rows[part], scores):
            f.write(json.dumps({
                "schema_version": "dfp-step114-experimental-score-v1",
                "window_start_utc": row["window_start_utc"],
                "subject_ref": row["subject_ref"],
                "endpoint_ref": row["endpoint_ref"],
                "membership_refs": row["membership_refs"],
                "raw_anomaly_score": float(value),
                "score_scope": "subject_5min_window",
                "model_sha256": model_hash,
                "source_partition_sha256": plan["partition_sha256"][part],
                "evaluation_partition": part,
                "ai_severity": None,
                "source_coverage_accepted": False,
                "detection_quality_accepted": False,
                "production_ready": False,
                "automated_response_allowed": False,
            }, sort_keys=True, allow_nan=False) + "\n")

summary = {
    "status": "DFP_PILOT_EXPERIMENTAL_TRAIN_SCORE_PASS",
    "training_windows": 759,
    "validation_scored_windows": 287,
    "test_scored_windows": 271,
    "epochs": 5,
    "device": "cpu",
    "model_sha256": model_hash,
    "cpu_source_manifest_sha256": sha(code_manifest),
    "model_reload_score_parity": True,
    "feature_order": FEATURES,
    "validation_score_median": float(np.median(validation)),
    "test_score_median": float(np.median(test)),
    "source_coverage_accepted": False,
    "detection_quality_accepted": False,
    "ai_severity_calibrated": False,
    "production_ready": False,
    "automated_response_allowed": False,
}

with (OUTPUT / "summary.json").open("x") as f:
    json.dump(summary, f, indent=2, allow_nan=False)

print("DFP_PILOT_EXPERIMENTAL_TRAIN_SCORE_PASS")
print("TRAIN_WINDOWS: 759")
print("VALIDATION_SCORED_WINDOWS: 287")
print("TEST_SCORED_WINDOWS: 271")
print("MODEL_SHA256:", model_hash)
print("MODEL_RELOAD_PARITY: PASS")
print("SOURCE_COVERAGE_ACCEPTED: False")
print("AI_SEVERITY_CALIBRATED: False")
print("PRODUCTION_MODIFIED: False")
