"""STEP120 durable window store. Input must be validated by a separate adapter."""
import hashlib
import json
import math
import re
import sqlite3

FEATURES = (
    "ssh_auth_success", "ssh_auth_failure",
    "pam_session_open", "pam_session_close",
    "pam_auth_failure", "sudo_invocation",
)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            uid TEXT PRIMARY KEY, payload TEXT NOT NULL,
            window_key TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS windows (
            window_key TEXT PRIMARY KEY, revision INTEGER NOT NULL,
            status TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS scores (
            window_key TEXT NOT NULL, revision INTEGER NOT NULL,
            model_sha TEXT NOT NULL, raw_score REAL NOT NULL,
            PRIMARY KEY(window_key, revision, model_sha)
        );
        CREATE TABLE IF NOT EXISTS checkpoints (
            source TEXT PRIMARY KEY, last_rowid INTEGER NOT NULL
        );
        """)

    def close(self):
        self.db.close()

    def ingest(self, source, first_cursor, next_cursor, events):
        if (not isinstance(source, str) or not source or
            type(first_cursor) is not int or type(next_cursor) is not int or
            not 0 <= first_cursor <= next_cursor):
            raise ValueError("invalid checkpoint")

        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.db.execute(
                "SELECT last_rowid FROM checkpoints WHERE source=?",
                (source,)).fetchone()
            if (old[0] if old else 0) != first_cursor:
                raise ValueError("cursor conflict")

            for event in events:
                required = {"uid", "subject_ref", "endpoint_ref",
                            "timestamp", "kind"}
                if set(event) != required:
                    raise ValueError("invalid event fields")
                for field in ("uid", "subject_ref", "endpoint_ref"):
                    if (not isinstance(event[field], str) or
                        not re.fullmatch(r"[0-9a-f]{64}", event[field])):
                        raise ValueError("invalid reference")
                if (type(event["timestamp"]) is not int or
                    event["timestamp"] < 0 or event["kind"] not in FEATURES):
                    raise ValueError("invalid timestamp or feature")

                payload = canonical(event)
                previous = self.db.execute(
                    "SELECT payload FROM events WHERE uid=?",
                    (event["uid"],)).fetchone()
                if previous:
                    if previous[0] != payload:
                        raise ValueError("UID content conflict")
                    continue

                start = event["timestamp"] // 300 * 300
                key = hashlib.sha256(canonical([
                    event["subject_ref"], event["endpoint_ref"], start
                ]).encode()).hexdigest()

                self.db.execute("INSERT INTO events VALUES (?,?,?)",
                                (event["uid"], payload, key))
                self.db.execute("""
                    INSERT INTO windows VALUES (?,1,'pending')
                    ON CONFLICT(window_key) DO UPDATE SET
                      revision=revision+1, status='pending'
                """, (key,))

            self.db.execute("""
                INSERT INTO checkpoints VALUES (?,?)
                ON CONFLICT(source) DO UPDATE SET last_rowid=excluded.last_rowid
            """, (source, next_cursor))

    def snapshot(self, key):
        row = self.db.execute(
            "SELECT revision,status FROM windows WHERE window_key=?",
            (key,)).fetchone()
        if not row:
            raise ValueError("unknown window")
        events = [json.loads(r[0]) for r in self.db.execute(
            "SELECT payload FROM events WHERE window_key=? ORDER BY uid",
            (key,))]
        counts = {kind: 0 for kind in FEATURES}
        for event in events:
            counts[event["kind"]] += 1
        return {
            "revision": row[0], "status": row[1], "features": counts,
            "membership_refs": [e["uid"] for e in events],
        }

    def save_score(self, key, revision, model_sha, score):
        # Caller must verify model, input hash, eligibility and window closure.
        if (type(revision) is not int or revision < 1 or
            not isinstance(model_sha, str) or
            not re.fullmatch(r"[0-9a-f]{64}", model_sha) or
            type(score) not in (int, float) or
            not math.isfinite(score) or score < 0):
            raise ValueError("invalid score")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.db.execute(
                "SELECT revision FROM windows WHERE window_key=?",
                (key,)).fetchone()
            if not current or current[0] != revision:
                raise ValueError("stale inference result")
            old = self.db.execute("""
                SELECT raw_score FROM scores
                WHERE window_key=? AND revision=? AND model_sha=?
            """, (key, revision, model_sha)).fetchone()
            if old and old[0] != score:
                raise ValueError("score conflict")
            self.db.execute(
                "INSERT OR IGNORE INTO scores VALUES (?,?,?,?)",
                (key, revision, model_sha, score))
            self.db.execute(
                "UPDATE windows SET status='scored' WHERE window_key=?",
                (key,))
