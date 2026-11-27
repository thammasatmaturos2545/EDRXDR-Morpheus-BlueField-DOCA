"""STEP120 durable intake. No GPU, training, source writes or network."""
import hashlib
import json
import math
import re
import sqlite3
from datetime import datetime

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)

def classify(row, plan, boundary):
    rowid, uid, timestamp, rule, agent, raw = row
    if type(rowid) is not int or rowid < 1:
        raise ValueError("invalid rowid")
    if not isinstance(uid, str) or not re.fullmatch(r"[0-9a-f]{64}", uid):
        raise ValueError("invalid UID; checkpoint blocked")
    if not isinstance(raw, str) or len(raw.encode()) > 1024*1024:
        raise ValueError("invalid payload size; checkpoint blocked")

    result = {
        "uid": uid, "status": "not_eligible",
        "reason": None, "event": None,
    }
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError()
        seconds = dt.timestamp()
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError()
    except (ValueError, TypeError, AttributeError, OverflowError):
        result.update(status="error", reason="invalid_timestamp")
        return result

    if seconds < boundary:
        result["reason"] = "before_activation_window"
        return result
    if str(rule) not in plan["feature_rules"]:
        result["reason"] = "unsupported_rule"
        return result
    binding = plan["binding"]
    if str(agent) != binding["agent_id"]:
        result["reason"] = "endpoint_outside_binding"
        return result
    try:
        payload = json.loads(raw)
        data = payload.get("data")
        if not isinstance(data, dict):
            raise ValueError()
        if str(rule) == "5710" and "dstuser" not in data:
            src = data.get("srcuser")
            decoder = payload.get("decoder")
            log = payload.get("full_log")

            if (
                isinstance(src, str)
                and bool(src.strip())
                and src != binding["subject"]
                and isinstance(decoder, dict)
                and decoder.get("name") == "sshd"
                and isinstance(log, str)
            ):
                match = re.search(
                    r"(?:Invalid user|Failed password for invalid user)\s+"
                    r"(\S+)\s+from\s+",
                    log,
                    flags=re.I
                )

                if match and match.group(1) == src:
                    result.update(
                        status="not_eligible",
                        reason="ssh_invalid_user_outside_binding"
                    )
                    return result

        subject = data.get("dstuser")
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        result.update(status="error", reason="invalid_subject_payload")
        return result
    if subject != binding["subject"]:
        result["reason"] = "subject_outside_binding"
        return result
    if str(rule) == "5501" and data.get("srcuser") not in (None, subject):
        result.update(status="error", reason="pam_subject_conflict")
        return result

    result.update(status="pending", reason="window_validation_pending", event={
        "uid": uid,
        "subject_ref": binding["subject_ref"],
        "endpoint_ref": binding["endpoint_ref"],
        "timestamp": int(seconds),
        "kind": plan["feature_rules"][str(rule)],
    })
    return result

class Inbox:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS metadata (
            id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL,
            cursor INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS inbox (
            rowid INTEGER PRIMARY KEY, uid TEXT NOT NULL,
            digest TEXT NOT NULL, decision TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS inbox_uid ON inbox(uid);
        """)

    def initialize(self, config, cursor):
        if type(cursor) is not int or cursor < 0:
            raise ValueError("invalid baseline")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute("SELECT 1 FROM metadata").fetchone():
                raise ValueError("already initialized; preserve state")
            self.db.execute("INSERT INTO metadata VALUES (1,?,?)",
                            (canonical(config), cursor))

    def accept(self, config, expected_cursor, rows, plan, boundary):
        encoded = canonical(config)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self.db.execute(
                "SELECT config,cursor FROM metadata WHERE id=1").fetchone()
            if state != (encoded, expected_cursor):
                raise ValueError("source/config/cursor mismatch")
            cursor = expected_cursor
            for row in rows:
                if type(row[0]) is not int or row[0] <= cursor:
                    raise ValueError("unordered source rows")
                decision = classify(row, plan, boundary)
                # Full source row digest stays private; raw content is not saved.
                digest = hashlib.sha256(canonical(list(row[1:])).encode()).hexdigest()
                old = self.db.execute(
                    "SELECT digest FROM inbox WHERE uid=? LIMIT 1",
                    (decision["uid"],)).fetchone()
                if old and old[0] != digest:
                    raise ValueError("UID content conflict")
                if old:
                    decision = {
                        "uid": decision["uid"], "status": "duplicate",
                        "reason": "same_source_content", "event": None,
                    }
                self.db.execute("INSERT INTO inbox VALUES (?,?,?,?)",
                                (row[0], decision["uid"], digest,
                                 canonical(decision)))
                cursor = row[0]
            self.db.execute("UPDATE metadata SET cursor=? WHERE id=1",
                            (cursor,))
        return cursor

    def close(self):
        self.db.close()

if __name__ == "__main__":
    import tempfile
    import unittest
    from pathlib import Path

    PLAN = {
        "binding": {
            "agent_id": "003", "subject": "fixture-user",
            "subject_ref": "b"*64, "endpoint_ref": "c"*64,
        },
        "feature_rules": {"5715": "ssh_auth_success",
                          "5501": "pam_session_open"},
    }
    CONFIG = {"source": "fixture", "boundary": 300}

    def row(number=1, uid="a", subject="fixture-user", rule="5715"):
        return (number, uid*64, "2026-11-19T10:00:00+00:00",
                rule, "003", canonical({"data":{"dstuser":subject}}))

    class Tests(unittest.TestCase):
        def test_classification(self):
            self.assertEqual(classify(row(), PLAN, 300)["status"], "pending")
            self.assertEqual(classify(row(subject="other"), PLAN, 300)
                             ["reason"], "subject_outside_binding")
            self.assertEqual(classify(row(rule="60642"), PLAN, 300)
                             ["reason"], "unsupported_rule")
            bad = list(row())
            bad[2] = "bad-time"
            self.assertEqual(classify(bad, PLAN, 300)["status"], "error")
            self.assertEqual(classify(row(), PLAN, 9999999999)
                             ["reason"], "before_activation_window")
            pam = list(row(rule="5501"))
            pam[5] = canonical({"data":{
                "dstuser":"fixture-user", "srcuser":"different"}})
            self.assertEqual(classify(pam, PLAN, 300)
                             ["reason"], "pam_subject_conflict")

        def test_failure_rolls_back_inbox_and_cursor(self):
            with tempfile.TemporaryDirectory() as d:
                s = Inbox(Path(d)/"inbox.sqlite")
                try:
                    s.initialize(CONFIG, 0)
                    bad = list(row(2, "d"))
                    bad[1] = "invalid"
                    with self.assertRaises(ValueError):
                        s.accept(CONFIG, 0, [row(), bad], PLAN, 300)
                    self.assertEqual(s.db.execute(
                        "SELECT cursor FROM metadata").fetchone()[0], 0)
                    self.assertEqual(s.db.execute(
                        "SELECT COUNT(*) FROM inbox").fetchone()[0], 0)
                finally:
                    s.close()

        def test_reopen_duplicate_and_conflict(self):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d)/"inbox.sqlite"
                s = Inbox(path)
                s.initialize(CONFIG, 0)
                s.accept(CONFIG, 0, [row()], PLAN, 300)
                s.close()
                s = Inbox(path)
                try:
                    s.accept(CONFIG, 1, [row(2)], PLAN, 300)
                    decision = json.loads(s.db.execute(
                        "SELECT decision FROM inbox WHERE rowid=2").fetchone()[0])
                    self.assertEqual(decision["status"], "duplicate")
                    with self.assertRaises(ValueError):
                        s.accept(CONFIG, 2,
                                 [row(3, subject="changed")], PLAN, 300)
                    self.assertEqual(s.db.execute(
                        "SELECT cursor FROM metadata").fetchone()[0], 2)
                    with self.assertRaises(ValueError):
                        s.accept({"source":"changed"}, 2, [], PLAN, 300)
                    with self.assertRaises(ValueError):
                        s.initialize(CONFIG, 0)
                finally:
                    s.close()

    unittest.main(verbosity=2)
