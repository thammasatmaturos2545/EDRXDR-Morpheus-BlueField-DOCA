
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, math, os
os.umask(0o077)


def eligible_agent(raw):
    """Accept structurally valid Wazuh agent IDs, without an Agent 003 binding."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid Wazuh event")
    agent = raw.get("agent")
    if not isinstance(agent, dict):
        raise ValueError("Missing Wazuh agent")
    value = agent.get("id")
    if (not isinstance(value, str) or not value.isascii()
            or not value.isdigit() or not 1 <= len(value) <= 8):
        raise ValueError("Invalid Wazuh agent ID")
    return True


import live_inference as live
live.REPORT = Path("/evidence/parity_report.json")
live.require_run_permission()
hashes = live.verify_artifacts()

input_path = Path("/work/input-private.json")
records = json.loads(input_path.read_text())
assert isinstance(records, list) and 1 <= len(records) <= 8
assert len({row["event_uid"] for row in records}) == len(records)
for row in records:
    assert live.canonical_wazuh_uid(row["raw_event"]) == row["event_uid"]
    assert eligible_agent(row["raw_event"])
    assert row["source_topic"] == "wazuh-alerts"
    assert row["input_topic"] == "morpheus-input"
    for field in (
        "source_partition", "source_offset",
        "input_partition", "input_offset"
    ):
        assert type(row[field]) is int and row[field] >= 0

from raw_event_contract import event_text
from warm_protocol import request_scores as score_texts

texts = [event_text(row["raw_event"]) for row in records]
assert all(isinstance(text, str) and text.strip() for text in texts)
scores = score_texts(texts, live.CHECKPOINT, live.VOCAB)
assert len(scores) == len(records)
assert live.verify_artifacts() == hashes

output = []
for row, text, value in zip(records, texts, scores):
    score = float(value)
    assert math.isfinite(score) and 0 <= score <= 1
    projected = {key: value for key, value in row.items()
                 if key != "raw_event"}
    projected.update({
        "high_severity_score": score,
        "predicted_label": (
            "high_severity" if score >= live.THRESHOLD else "low_severity"
        ),
        "threshold": live.THRESHOLD,
        "model_name": live.CHECKPOINT.name,
        "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "scored_at_utc": datetime.now(timezone.utc).isoformat(),
        "processing_mode": "new_event_shadow",
        "production_ready": False,
        "automated_response_allowed": False,
    })
    output.append(projected)

with Path("/work/results-private.json").open("x") as f:
    f.write(json.dumps({
        "source": "verified_new_event_severity_shadow",
        "processing_mode": "new_event_shadow",
        "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "artifact_hashes": hashes,
        "scores": output,
    }, indent=2)+"\n")
print("PENDING_EVENT_INFERENCE_PASS", flush=True)
