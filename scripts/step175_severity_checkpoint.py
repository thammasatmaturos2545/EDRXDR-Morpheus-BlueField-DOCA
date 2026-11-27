"""Atomic inbox/checkpoint intake. Caller validates Kafka identity and scope."""
import hashlib
import re
from step174_severity_inbox import Inbox, canonical

class Intake(Inbox):
    def __init__(self, path):
        super().__init__(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS checkpoints(
            stream_id TEXT NOT NULL,
            partition_id INTEGER NOT NULL,
            next_offset INTEGER NOT NULL,
            PRIMARY KEY(stream_id,partition_id)
        );
        CREATE TABLE IF NOT EXISTS intake_receipts(
            stream_id TEXT NOT NULL,
            partition_id INTEGER NOT NULL,
            offset_id INTEGER NOT NULL,
            fingerprint TEXT NOT NULL,
            PRIMARY KEY(stream_id,partition_id,offset_id)
        );
        """)

    def initialize(self, stream, partition, start):
        if not isinstance(stream, str) or not re.fullmatch(r"[0-9a-f]{64}", stream):
            raise ValueError("Invalid verified stream identity")
        if any(type(v) is not int or v < 0 for v in (partition, start)):
            raise ValueError("Invalid boundary")
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO checkpoints VALUES (?,?,?)",
                (stream, partition, start),
            )
        return self.position(stream, partition)

    def position(self, stream, partition):
        row = self.db.execute("""
            SELECT next_offset FROM checkpoints
            WHERE stream_id=? AND partition_id=?
        """, (stream, partition)).fetchone()
        if row is None:
            raise ValueError("Uninitialized partition")
        return row[0]

    def resume(self, stream, partition, low, high):
        if any(type(v) is not int or v < 0 for v in (low, high)) or low > high:
            raise ValueError("Invalid broker boundaries")
        position = self.position(stream, partition)
        if not low <= position <= high:
            raise ValueError("Checkpoint outside retained broker range")
        return position

    def stage(self, stream, record, keep, reason):
        if type(keep) is not bool or not isinstance(reason, str) or not reason:
            raise ValueError("Explicit disposition required")
        uid = record.get("uid")
        if not isinstance(uid, str) or not re.fullmatch(r"[0-9a-f]{64}", uid):
            raise ValueError("Invalid validated UID")
        if record.get("topic") != "morpheus-input":
            raise ValueError("Unexpected topic")
        partition, offset = record.get("partition"), record.get("offset")
        if any(type(v) is not int or v < 0 for v in (partition, offset)):
            raise ValueError("Invalid coordinate")
        if not isinstance(record.get("payload"), dict):
            raise ValueError("Invalid payload")
        payload = canonical(record["payload"])
        if len(payload.encode()) > 1024*1024:
            raise ValueError("Payload too large")
        pin = hashlib.sha256(payload.encode()).hexdigest()
        fingerprint = hashlib.sha256(canonical({
            "record": record, "keep": keep, "reason": reason
        }).encode()).hexdigest()

        self.db.execute("BEGIN IMMEDIATE")
        try:
            position = self.position(stream, partition)
            receipt = self.db.execute("""
                SELECT fingerprint FROM intake_receipts
                WHERE stream_id=? AND partition_id=? AND offset_id=?
            """, (stream, partition, offset)).fetchone()
            if offset < position:
                if receipt != (fingerprint,):
                    raise ValueError("Replay evidence missing or changed")
                self.db.commit()
                return "replayed"
            if offset != position:
                raise ValueError("Offset gap; explicit review required")
            if receipt:
                raise ValueError("Inconsistent checkpoint receipt")

            if keep:
                identity = (
                    record["topic"], partition, offset, payload, pin
                )
                old = self.db.execute("""
                    SELECT topic,partition_id,offset_id,payload,payload_sha256
                    FROM inbox WHERE uid=?
                """, (uid,)).fetchone()
                if old and old != identity:
                    raise ValueError("UID or transport conflict")
                if not old:
                    self.db.execute("""
                        INSERT INTO inbox VALUES (?,?,?,?,?,?,'pending',NULL)
                    """, (uid, *identity))

            self.db.execute(
                "INSERT INTO intake_receipts VALUES (?,?,?,?)",
                (stream, partition, offset, fingerprint),
            )
            self.db.execute("""
                UPDATE checkpoints SET next_offset=?
                WHERE stream_id=? AND partition_id=?
            """, (offset+1, stream, partition))
            self.db.commit()
            return "queued" if keep else "ignored"
        except BaseException:
            self.db.rollback()
            raise
