"""Prepare experimental reconciled batches; never starts GPU or changes cursors."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import time

from step120_intake import classify, canonical
from step120_window_store import FEATURES

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/".private/dfp"
WORK = BASE/"step120-live-check-qgvqbo_6"
PLAN = BASE/"step120-intake-plan-i6ikxe4y/plan-private.json"
PLAN_SHA = "0a0c3b5d8b6bdd3ef0d45195054f91101d8ad69d628aa7772c4838c924e5cd61"

def readonly(path):
    assert path.resolve() == path and path.is_file()
    assert not path.is_symlink()
    con = sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=5)
    con.execute("PRAGMA query_only=ON")
    con.execute("BEGIN")
    return con

def epoch(text):
    dt = datetime.fromisoformat(text.replace("Z","+00:00"))
    assert dt.tzinfo is not None
    return dt.timestamp()

def ready(start, now, grace=600):
    return start+300+grace <= now

def once():
    raw = PLAN.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PLAN_SHA
    plan = json.loads(raw)
    source_path = Path(plan["source"]["path"])
    info = source_path.stat()
    assert (info.st_dev,info.st_ino) == (
        plan["source"]["device"],plan["source"]["inode"])

    inbox = readonly(WORK/"inbox.sqlite")
    store = readonly(WORK/"windows.sqlite")
    source = readonly(source_path)
    try:
        config_raw, cursor = inbox.execute(
            "SELECT config,cursor FROM metadata WHERE id=1").fetchone()
        config = json.loads(config_raw)
        assert config["plan_sha256"] == PLAN_SHA
        high = source.execute(
            "SELECT COALESCE(MAX(rowid),0) FROM events").fetchone()[0]
        assert high >= cursor, "Source regression"
        errors = sum(
            json.loads(r[0])["status"] == "error"
            for r in inbox.execute("SELECT decision FROM inbox"))
        if high != cursor or errors:
            return {
                "status":"STEP121_QUEUE_WAITING",
                "reason":"intake_catchup_or_error_review_required",
                "source_max_rowid":high,
                "intake_cursor":cursor,
                "intake_error_records":errors,
                "gpu_started":False,
            }

        pending = store.execute(
            "SELECT window_key,revision FROM windows "
            "WHERE status='pending' ORDER BY window_key").fetchall()
        assert len(pending) <= 1000, "Pending bound exceeded"
        now = time.time()
        waiting = 0
        candidates = []
        blocked = []
        for key, revision in pending[:32]:
            events = [json.loads(r[0]) for r in store.execute(
                "SELECT payload FROM events WHERE window_key=? ORDER BY uid",
                (key,))]
            assert events
            starts = {e["timestamp"]//300*300 for e in events}
            assert len(starts) == 1
            start = next(iter(starts))
            if not ready(start,now):
                waiting += 1
                continue
            assert start >= config["first_window_epoch"]
            assert all(
                e["subject_ref"] == plan["binding"]["subject_ref"] and
                e["endpoint_ref"] == plan["binding"]["endpoint_ref"]
                for e in events)

            expected = {e["uid"] for e in events}
            assert len(expected) == len(events)
            actual = set()
            counts = dict.fromkeys(FEATURES,0)
            observed = Counter()
            rows = source.execute("""
                SELECT rowid,event_uid,timestamp_utc,rule_id,agent_id,raw_json
                FROM events WHERE rowid<=? AND CAST(agent_id AS TEXT)=?
                  AND CAST(rule_id AS TEXT) IN
                    ('5715','5710','5760','5501','5502','5503','5402')
                ORDER BY rowid LIMIT 100001
            """, (high,plan["binding"]["agent_id"]))
            for number,row in enumerate(rows,1):
                assert number <= 100000, "Source scan bound exceeded"
                if not start <= epoch(row[2]) < start+300:
                    continue
                decision = classify(row,plan,start)
                observed[decision["status"]] += 1
                if decision["status"] == "pending":
                    assert decision["uid"] not in actual
                    actual.add(decision["uid"])
                    counts[decision["event"]["kind"]] += 1
            stored_counts = dict.fromkeys(FEATURES,0)
            for e in events:
                stored_counts[e["kind"]] += 1
            if (actual != expected or counts != stored_counts or
                    observed["error"]):
                blocked.append({
                    "window_key":key,
                    "missing_in_store":len(actual-expected),
                    "extra_in_store":len(expected-actual),
                    "mapping_errors":observed["error"],
                })
                continue

            candidates.append({
                "schema_version":"step121-experimental-ready-window-v1",
                "window_key":key,
                "window_revision":revision,
                "window_start_utc":datetime.fromtimestamp(
                    start,timezone.utc).isoformat(),
                "subject_ref":plan["binding"]["subject_ref"],
                "endpoint_ref":plan["binding"]["endpoint_ref"],
                "feature_order":list(FEATURES),
                "features":counts,
                "membership_refs":sorted(actual),
                "source_snapshot_max_rowid":high,
                "experimental_grace_seconds":600,
                "snapshot_membership_reconciled":True,
                "window_closure_approved":False,
                "source_coverage_accepted":False,
                "source_sync_completeness_validated":False,
                "eligibility_policy_approved":False,
                "production_ready":False,
                "automated_response_allowed":False,
                "model_inference_executed":False,
                "raw_anomaly_score":None,
            })
    finally:
        inbox.close()
        store.close()
        source.close()

    report = {
        "status":"STEP121_READY_QUEUE_PREVIEW",
        "pending_windows":len(pending),
        "waiting_for_experimental_grace":waiting,
        "ready_windows":len(candidates),
        "blocked_windows":blocked,
        "gpu_started":False,
        "cursors_changed":False,
        "production_changed":False,
    }
    if candidates:
        content = "".join(canonical(c)+"\n" for c in candidates).encode()
        folder = Path(tempfile.mkdtemp(prefix="step121-ready-batch-",dir=BASE))
        with (folder/"candidate-windows.jsonl").open("xb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        report["batch_directory"] = str(folder)
        report["candidate_sha256"] = hashlib.sha256(content).hexdigest()
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    if args.self_test:
        assert not ready(0,299)
        assert not ready(0,899)
        assert ready(0,900)
        assert ready(300,1200)
        print("STEP121_GRACE_BOUNDARY_CHECKS_PASS")
    else:
        print(json.dumps(once(),indent=2))
