"""Durable queue. Caller must validate Kafka/event identity before enqueue."""
import hashlib
import json
import re
import sqlite3

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

class Inbox:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS attempts(
            id TEXT PRIMARY KEY,
            state TEXT NOT NULL CHECK(state IN ('dispatched','completed')),
            evidence_sha256 TEXT
        );
        CREATE TABLE IF NOT EXISTS inbox(
            uid TEXT PRIMARY KEY,
            topic TEXT NOT NULL,
            partition_id INTEGER NOT NULL,
            offset_id INTEGER NOT NULL,
            payload TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('pending','dispatched','completed')),
            attempt_id TEXT REFERENCES attempts(id),
            UNIQUE(topic,partition_id,offset_id)
        );
        """)

    def close(self):
        self.db.close()

    def enqueue(self, records):
        if not isinstance(records, list) or not 1 <= len(records) <= 100:
            raise ValueError("Invalid batch size")
        inserted = 0
        with self.db:
            for row in records:
                uid = row.get("uid")
                if not isinstance(uid, str) or not re.fullmatch(r"[0-9a-f]{64}", uid):
                    raise ValueError("Invalid UID")
                if row.get("topic") != "morpheus-input":
                    raise ValueError("Unexpected topic")
                for key in ("partition", "offset"):
                    if type(row.get(key)) is not int or row[key] < 0:
                        raise ValueError("Invalid coordinate")
                if not isinstance(row.get("payload"), dict):
                    raise ValueError("Invalid payload")
                payload = canonical(row["payload"])
                if len(payload.encode()) > 1024*1024:
                    raise ValueError("Payload too large")
                pin = hashlib.sha256(payload.encode()).hexdigest()
                identity = (
                    row["topic"], row["partition"], row["offset"], payload, pin
                )
                previous = self.db.execute("""
                    SELECT topic,partition_id,offset_id,payload,payload_sha256
                    FROM inbox WHERE uid=?
                """, (uid,)).fetchone()
                if previous:
                    if previous != identity:
                        raise ValueError("UID or transport conflict")
                    continue
                self.db.execute("""
                    INSERT INTO inbox VALUES (?,?,?,?,?,?,'pending',NULL)
                """, (uid, *identity))
                inserted += 1
        return inserted

    def claim(self, attempt_id, limit=8):
        if not isinstance(attempt_id, str) or not re.fullmatch(
            r"[0-9a-f]{32}", attempt_id
        ):
            raise ValueError("Invalid attempt ID")
        if type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("Invalid limit")

        # Serialize selection and state transition across worker processes.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            rows = self.db.execute("""
                SELECT uid,topic,partition_id,offset_id,payload
                FROM inbox WHERE state='pending'
                ORDER BY topic,partition_id,offset_id LIMIT ?
            """, (limit,)).fetchall()
            if not rows:
                self.db.commit()
                return []
            self.db.execute(
                "INSERT INTO attempts VALUES (?,'dispatched',NULL)",
                (attempt_id,),
            )
            for row in rows:
                self.db.execute("""
                    UPDATE inbox SET state='dispatched',attempt_id=?
                    WHERE uid=? AND state='pending'
                """, (attempt_id, row[0]))
            self.db.commit()
            return [
                {
                    "uid": uid, "topic": topic,
                    "partition": partition, "offset": offset,
                    "payload": json.loads(payload),
                }
                for uid, topic, partition, offset, payload in rows
            ]
        except BaseException:
            self.db.rollback()
            raise

    def complete(self, attempt_id, evidence_sha256):
        # Caller must verify durable score import before calling this method.
        if not isinstance(evidence_sha256, str) or not re.fullmatch(
            r"[0-9a-f]{64}", evidence_sha256
        ):
            raise ValueError("Invalid evidence hash")
        with self.db:
            previous = self.db.execute("""
                SELECT state,evidence_sha256 FROM attempts WHERE id=?
            """, (attempt_id,)).fetchone()
            if previous is None:
                raise ValueError("Unknown attempt")
            if previous[0] == "completed":
                if previous[1] != evidence_sha256:
                    raise ValueError("Completion evidence conflict")
                return
            self.db.execute("""
                UPDATE attempts SET state='completed',evidence_sha256=?
                WHERE id=?
            """, (evidence_sha256, attempt_id))
            self.db.execute("""
                UPDATE inbox SET state='completed'
                WHERE attempt_id=? AND state='dispatched'
            """, (attempt_id,))
