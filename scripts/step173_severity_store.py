"""Transactional import of explicitly pinned new-event shadow evidence."""
from pathlib import Path
import hashlib
import json
import math
import os
import re
import sqlite3

MODEL = "wazuh-severity-context-v2-balanced-20261008T190719Z-1398863"
MODE = "new_event_shadow"

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

def validate(row):
    uid = row.get("event_uid")
    if not isinstance(uid, str) or not re.fullmatch(r"[0-9a-f]{64}", uid):
        raise ValueError("Invalid UID")
    score = row.get("high_severity_score")
    if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError("Invalid score")
    if row.get("model_name") != MODEL or row.get("threshold") != 0.5:
        raise ValueError("Unexpected model contract")
    label = "high_severity" if score >= 0.5 else "low_severity"
    if row.get("predicted_label") != label:
        raise ValueError("Score/label mismatch")
    if row.get("processing_mode") != MODE:
        raise ValueError("Unexpected processing mode")
    if row.get("production_ready") is not False:
        raise ValueError("Unexpected readiness")
    if row.get("automated_response_allowed") is not False:
        raise ValueError("Unexpected response policy")
    if row.get("source_topic") != "wazuh-alerts":
        raise ValueError("Unexpected source topic")
    if row.get("input_topic") != "morpheus-input":
        raise ValueError("Unexpected input topic")
    for key in ("source_partition", "source_offset", "input_partition", "input_offset"):
        if type(row.get(key)) is not int or row[key] < 0:
            raise ValueError("Invalid transport coordinate")

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS sources(
            sha256 TEXT PRIMARY KEY,
            mode TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS scores(
            event_uid TEXT NOT NULL,
            model_name TEXT NOT NULL,
            mode TEXT NOT NULL,
            source_sha256 TEXT NOT NULL REFERENCES sources(sha256),
            payload TEXT NOT NULL,
            PRIMARY KEY(event_uid,model_name,mode)
        );
        CREATE TABLE IF NOT EXISTS evidence_files(
            sha256 TEXT PRIMARY KEY REFERENCES sources(sha256),
            path TEXT NOT NULL UNIQUE,
            record_count INTEGER NOT NULL
        );
        """)

    def close(self):
        self.db.close()

    def ingest_shadow(self, path, expected_sha256):
        path = Path(path)
        if path.resolve() != path or path.is_symlink() or not path.is_file():
            raise ValueError("Invalid evidence path")
        info = path.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Evidence ownership or permissions")
        if info.st_size > 4*1024*1024:
            raise ValueError("Evidence too large")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected_sha256:
            raise ValueError("Evidence hash mismatch")
        data = json.loads(raw)
        if data.get("source") != "verified_new_event_severity_shadow":
            raise ValueError("Unexpected evidence source")
        if data.get("processing_mode") != MODE:
            raise ValueError("Unexpected evidence mode")
        rows = data.get("scores")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
            raise ValueError("Invalid batch size")
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid score record")
            validate(row)
            if row["event_uid"] in seen:
                raise ValueError("Duplicate UID in batch")
            seen.add(row["event_uid"])

        inserted = 0
        with self.db:
            old_source = self.db.execute(
                "SELECT mode FROM sources WHERE sha256=?", (expected_sha256,)
            ).fetchone()
            if old_source and old_source[0] != MODE:
                raise ValueError("Source mode conflict")
            if not old_source:
                self.db.execute(
                    "INSERT INTO sources VALUES (?,?)", (expected_sha256, MODE)
                )

            old_file = self.db.execute(
                "SELECT path,record_count FROM evidence_files WHERE sha256=?",
                (expected_sha256,),
            ).fetchone()
            if old_file and old_file != (str(path), len(rows)):
                raise ValueError("Evidence registration conflict")
            if not old_file:
                self.db.execute(
                    "INSERT INTO evidence_files VALUES (?,?,?)",
                    (expected_sha256, str(path), len(rows)),
                )

            for row in rows:
                key = (row["event_uid"], MODEL, MODE)
                payload = canonical(row)
                previous = self.db.execute("""
                    SELECT payload FROM scores
                    WHERE event_uid=? AND model_name=? AND mode=?
                """, key).fetchone()
                if previous:
                    if previous[0] != payload:
                        raise ValueError("Existing UID score conflict")
                else:
                    self.db.execute(
                        "INSERT INTO scores VALUES (?,?,?,?,?)",
                        (*key, expected_sha256, payload),
                    )
                    inserted += 1
        return {"inserted": inserted, "batch_records": len(rows)}
