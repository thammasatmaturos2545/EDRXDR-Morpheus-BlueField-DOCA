#!/usr/bin/env python3
"""EDRXDR STEP 116: read-only Wazuh history shadow ingestion."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import time

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DB = Path(
    "/home/saiuser/nexus-history-preview-20261020/history.sqlite3"
)
OUT = ROOT / ".private/dfp/step116-live-shadow-v1"

FEATURE_HINTS = {
    "5715": "ssh_auth_success",
    "5710": "ssh_auth_failure",
    "5760": "ssh_auth_failure",
    "5501": "pam_session_open",
    "5502": "pam_session_close",
    "5503": "pam_auth_failure",
    "5402": "sudo_invocation",
}

def need(ok, reason):
    if not ok:
        raise RuntimeError("BLOCKED: " + reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def utc(value):
    need(isinstance(value, str), "BAD_TIMESTAMP_TYPE")
    try:
        dt = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError:
        raise RuntimeError("BLOCKED: BAD_TIMESTAMP") from None
    need(dt.tzinfo is not None, "TIMESTAMP_NO_TIMEZONE")
    return dt.astimezone(timezone.utc)

def source_identity():
    stat = DB.stat()
    return {
        "path": str(DB),
        "device": stat.st_dev,
        "inode": stat.st_ino,
    }

def atomic_json(path, value):
    content = (
        json.dumps(value, sort_keys=True) + "\n"
    ).encode()
    temp = path.parent / (
        "." + path.name + "." + str(os.getpid()) + ".tmp"
    )
    with temp.open("xb") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)

def run_once():
    need(DB.is_file() and not DB.is_symlink(), "SOURCE_DB")
    need(OUT.is_dir() and not OUT.is_symlink(), "OUTPUT_DIR")

    uri = (
        "file:" + quote(str(DB), safe="/") + "?mode=ro"
    )
    con = sqlite3.connect(uri, uri=True, timeout=5)
    con.execute("PRAGMA query_only=ON")

    try:
        latest = con.execute(
            "SELECT COALESCE(MAX(rowid), 0) FROM events"
        ).fetchone()[0]

        state_path = OUT / "cursor.json"
        source_id = source_identity()

        if state_path.exists():
            need(
                state_path.is_file()
                and not state_path.is_symlink(),
                "CURSOR_FILE_INVALID"
            )
            state = json.loads(state_path.read_bytes())
            need(
                state.get("schema") == "step116-cursor-v1",
                "CURSOR_SCHEMA"
            )
            need(
                state.get("source") == source_id,
                "SOURCE_DATABASE_CHANGED"
            )
            cursor = state["last_rowid"]
            need(
                type(cursor) is int
                and 0 <= cursor <= latest,
                "INVALID_CURSOR"
            )
        else:
            # First run: inspect the latest 500 rows.
            cursor = max(0, latest - 500)

        rows = con.execute(
            "SELECT rowid, event_uid, timestamp_utc, "
            "rule_id, agent_id "
            "FROM events WHERE rowid > ? "
            "ORDER BY rowid LIMIT 500",
            (cursor,),
        ).fetchall()

    finally:
        con.close()

    if not rows:
        print("NEW_SOURCE_ROWS: 0")
        print("SHADOW_STATUS: WAITING_FOR_SOURCE_SYNC")
        print("LIVE_MODEL_INFERENCE: False")
        return

    records = []
    status_counts = Counter()
    seen_uids = set()

    for rowid, uid, timestamp, rule, agent in rows:
        need(
            isinstance(uid, str)
            and re.fullmatch(r"[0-9a-fA-F]{64}", uid),
            "INVALID_EVENT_UID"
        )
        need(uid not in seen_uids, "DUPLICATE_UID_IN_BATCH")
        seen_uids.add(uid)

        dt = utc(timestamp)
        rule = str(rule)
        agent = str(agent) if agent is not None else ""

        aligned = int(dt.timestamp()) // 300 * 300
        window_start = datetime.fromtimestamp(
            aligned, timezone.utc
        ).isoformat()

        hint = FEATURE_HINTS.get(rule)

        if hint and agent:
            status = "pending_subject_eligibility_validation"
        else:
            status = "unsupported_or_missing_agent"

        status_counts[status] += 1

        records.append({
            "schema_version": "dfp-shadow-intake-v1",
            "source": "wazuh_history_sqlite",
            "source_rowid": rowid,
            "event_uid": uid,
            "timestamp_utc": dt.isoformat(),
            "window_start_utc": window_start,
            "rule_id": rule,
            "agent_id": agent,
            "feature_hint_only": hint,
            "ai_status": status,
            "raw_anomaly_score": None,
            "ai_severity": None,
            "source_coverage_accepted": False,
            "model_inference_executed": False,
            "production_ready": False,
            "automated_response_allowed": False,
        })

    first_id = rows[0][0]
    last_id = rows[-1][0]

    batches = OUT / "batches"
    batches.mkdir(mode=0o700, exist_ok=True)

    target = batches / (
        f"source_rows_{first_id}_{last_id}.jsonl"
    )

    content = "".join(
        json.dumps(r, sort_keys=True) + "\n"
        for r in records
    ).encode()

    if target.exists():
        need(
            target.is_file()
            and not target.is_symlink()
            and sha(target.read_bytes()) == sha(content),
            "EXISTING_BATCH_CONTENT_MISMATCH"
        )
    else:
        with target.open("xb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())

    atomic_json(OUT / "cursor.json", {
        "schema": "step116-cursor-v1",
        "source": source_id,
        "last_rowid": last_id,
        "last_batch_sha256": sha(content),
        "source_coverage_accepted": False,
        "production_ready": False,
    })

    print("===== STEP 116 SHADOW INTAKE =====")
    print("SOURCE_MAX_ROWID:", latest)
    print("ROWS_CAPTURED:", len(records))
    print("FEATURE_CANDIDATES:",
          status_counts["pending_subject_eligibility_validation"])
    print("UNSUPPORTED_OR_MISSING_AGENT:",
          status_counts["unsupported_or_missing_agent"])
    print("NEW_CURSOR:", last_id)
    print("BATCH_SHA256:", sha(content))
    print("BATCH_SAVED: True")
    print("DATASET_PRIVATE: True")
    print("SUBJECT_ELIGIBILITY_VALIDATED: False")
    print("LIVE_MODEL_INFERENCE: False")
    print("PRODUCTION_MODIFIED: False")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode", choices=("once", "follow"), default="once"
    )
    parser.add_argument("--interval", type=int, default=15)
    args = parser.parse_args()

    need(5 <= args.interval <= 300, "INVALID_INTERVAL")
    need(
        subprocess.check_output(
            ["git", "branch", "--show-current"],
            cwd=ROOT, text=True
        ).strip() == "handoff/nexus-dfp-shadow-20261119",
        "WRONG_BRANCH"
    )
    need(
        DB.is_file() and not DB.is_symlink(),
        "INVALID_SOURCE_DATABASE"
    )

    private = ROOT / ".private/dfp"
    need(
        private.is_dir() and not private.is_symlink(),
        "INVALID_PRIVATE_DIRECTORY"
    )

    ignored = subprocess.run(
        ["git", "check-ignore", "-q",
         ".private/dfp/step116-live-shadow-v1/cursor.json"],
        cwd=ROOT,
    )
    need(ignored.returncode == 0, "PRIVATE_OUTPUT_NOT_IGNORED")

    os.umask(0o077)
    OUT.mkdir(mode=0o700, exist_ok=True)
    need(not OUT.is_symlink(), "OUTPUT_SYMLINK")

    # Prevent simultaneous writers.
    with (OUT / ".lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

        if args.mode == "once":
            run_once()
        else:
            print("SHADOW_FOLLOW_STARTED", flush=True)
            try:
                while True:
                    run_once()
                    time.sleep(args.interval)
            except KeyboardInterrupt:
                print("SHADOW_FOLLOW_STOPPED")

if __name__ == "__main__":
    main()
