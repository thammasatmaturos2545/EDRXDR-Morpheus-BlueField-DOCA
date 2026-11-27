"""Frozen-model inference only. No training or publication."""
from pathlib import Path
import hashlib, json, pickle
import numpy as np
import pandas as pd
import torch

MODEL = "b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e"
FEATURES = [
    "ssh_auth_success", "ssh_auth_failure", "pam_session_open",
    "pam_session_close", "pam_auth_failure", "sudo_invocation",
]

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def read(path, pin):
    raw = Path(path).read_bytes()
    assert sha(raw) == pin, "Input hash mismatch"
    return raw

def rows(path, pin):
    return [json.loads(x) for x in read(path, pin).splitlines() if x.strip()]

model_raw = read("/model.pkl", MODEL)
canary = rows("/canary.jsonl",
    "013ebcdadc0c118e9dd6cc042a72745c236e1303ca02a32d61db5c55d144d149")
expected = rows("/expected.jsonl",
    "4da8bff1a402d614debd1dc6606ce1fab0914725455e2ee58495ddcce8a1882d")
candidate = rows("/candidate.jsonl",
    "07b8d61ca3a20263069fa94624849c57d2a0a6a495a866e5d9681c949d8487b1")
assert len(canary) == len(expected) == 4 and len(candidate) == 1
assert torch.cuda.is_available() and torch.cuda.device_count() == 1
assert "H100" in torch.cuda.get_device_name(0)
torch.set_num_threads(2)

# Only this exact, previously trusted model hash is deserialized.
model = pickle.loads(model_raw)
assert str(model.device).startswith("cuda"), "CPU fallback forbidden"
assert set(model.numeric_fts) == set(FEATURES), "Feature contract mismatch"
scaler_before = sha(pickle.dumps(model.numeric_fts, protocol=4))

def key(row):
    return (row["subject_ref"], row["endpoint_ref"],
            row["window_start_utc"])

def score(batch):
    values = []
    for row in batch:
        assert set(row["features"]) == set(FEATURES)
        assert len(row["membership_refs"]) == len(set(row["membership_refs"]))
        counts = [row["features"][name] for name in FEATURES]
        assert all(type(n) is int and n >= 0 for n in counts)
        assert sum(counts) == len(row["membership_refs"])
        values.append(counts)
    frame = pd.DataFrame(values, columns=FEATURES)
    with torch.no_grad():
        result = np.asarray(
            model.get_anomaly_score(frame.copy()), dtype=np.float64)
    assert result.shape == (len(batch),)
    assert np.isfinite(result).all() and (result >= 0).all()
    return result

expected_map = {key(r): r for r in expected}
assert len(expected_map) == 4
assert set(expected_map) == {key(r) for r in canary}
for row in canary:
    old = expected_map[key(row)]
    assert old["model_sha256"] == MODEL
    assert set(old["membership_refs"]) == set(row["membership_refs"])

canary_scores = score(canary)
reference = np.asarray(
    [expected_map[key(r)]["raw_anomaly_score"] for r in canary],
    dtype=np.float64)
assert np.isfinite(reference).all()
difference = float(np.max(np.abs(canary_scores-reference)))
assert difference == 0.0, "Canary parity failed; new inference blocked"

values = score(candidate)
assert sha(pickle.dumps(model.numeric_fts, protocol=4)) == scaler_before, \
    "Scaler metadata changed"
assert sha(Path("/model.pkl").read_bytes()) == MODEL

output = []
for row, value in zip(candidate, values):
    output.append({
        **row,
        "schema_version": "step120-experimental-gpu-snapshot-v1",
        "raw_anomaly_score": float(value),
        "model_sha256": MODEL,
        "gpu_backend": "native_morpheus_dfp",
        "model_inference_executed": True,
        "score_scope": "subject_5min_window",
        "ai_status": "experimental_gpu_scored_uncalibrated",
        "ai_severity": None,
        "source_coverage_accepted": False,
        "source_sync_completeness_validated": False,
        "eligibility_policy_approved": False,
        "detection_quality_accepted": False,
        "ai_severity_calibrated": False,
        "production_ready": False,
        "automated_response_allowed": False,
    })

raw = "".join(json.dumps(r, sort_keys=True, allow_nan=False)+"\n"
              for r in output).encode()
with Path("/out/window-scores.jsonl").open("xb") as f:
    f.write(raw)
summary = {
    "status": "STEP120_NEW_WINDOW_H100_SNAPSHOT_PASS",
    "canary_windows": 4,
    "canary_max_absolute_difference": difference,
    "new_scored_windows": len(output),
    "event_associations": sum(len(r["membership_refs"]) for r in output),
    "result_sha256": sha(raw),
    "gpu_name": torch.cuda.get_device_name(0),
    "scaler_metadata_unchanged": True,
    "training_performed": False,
    "continuous_scoring_implemented": False,
    "window_closure_approved": False,
    "production_changed": False,
}
with Path("/out/summary.json").open("x") as f:
    json.dump(summary, f, indent=2)
print(json.dumps(summary), flush=True)
