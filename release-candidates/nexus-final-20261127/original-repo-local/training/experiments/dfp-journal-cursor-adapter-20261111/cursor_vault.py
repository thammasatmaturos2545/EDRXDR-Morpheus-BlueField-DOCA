"""Private SQLite cursor vault with atomic event/evidence commits.
Synthetic development component. No live journal access.
"""
import hashlib
import json
import os
import sqlite3
import stat
from pathlib import Path

from journal_cursor import validate_cursor, cursor_ref

MAX_BATCH = 256
HEX = set("0123456789abcdef")
EVENT_DOMAIN = b"nexus-dfp-event-v1\x00"
BATCH_DOMAIN = b"nexus-dfp-batch-v1\x00"


class VaultError(ValueError):
    pass


def need(condition, message):
    if not condition:
        raise VaultError(message)


def canonical(value):
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError):
        raise VaultError("INVALID_JSON_PAYLOAD")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def valid_hex(value):
    return (
        type(value) is str
        and len(value) == 64
        and all(c in HEX for c in value)
    )


class CursorVault:

    def __init__(self, path, source_ref):
        need(valid_hex(source_ref), "INVALID_SOURCE_REF")

        self.path = Path(path)
        self.source_ref = source_ref

        parent = self.path.parent

        need(not parent.is_symlink(), "PARENT_SYMLINK")
        need(parent.is_dir(), "PRIVATE_PARENT_REQUIRED")

        parent_stat = os.lstat(parent)

        need(
            stat.S_ISDIR(parent_stat.st_mode)
            and not (parent_stat.st_mode & 0o077),
            "PRIVATE_PARENT_REQUIRED",
        )

        need(not self.path.is_symlink(), "DATABASE_SYMLINK")

        if self.path.exists():
            st = os.lstat(self.path)
            need(stat.S_ISREG(st.st_mode), "DATABASE_NOT_REGULAR")
            need(st.st_nlink == 1, "DATABASE_HARDLINK_REJECTED")
            need(not (st.st_mode & 0o077), "DATABASE_NOT_PRIVATE")
        else:
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
            flags |= getattr(os, "O_NOFOLLOW", 0)

            fd = os.open(str(self.path), flags, 0o600)
            os.close(fd)

        self.db = sqlite3.connect(
            str(self.path),
            timeout=5,
            isolation_level=None,
        )

        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA synchronous=FULL")

        mode = self.db.execute(
            "PRAGMA journal_mode=DELETE"
        ).fetchone()[0]

        need(mode.lower() == "delete", "UNSAFE_JOURNAL_MODE")

        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS state (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                source_ref TEXT NOT NULL,
                cursor_ref TEXT,
                next_offset INTEGER NOT NULL
                    CHECK(next_offset >= 0)
            );

            CREATE TABLE IF NOT EXISTS events (
                offset INTEGER PRIMARY KEY,
                event_ref TEXT NOT NULL UNIQUE,
                cursor_ref TEXT NOT NULL UNIQUE,
                payload TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS private_cursors (
                offset INTEGER PRIMARY KEY
                    REFERENCES events(offset),
                cursor_ref TEXT NOT NULL UNIQUE,
                raw_cursor TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS evidence (
                offset INTEGER PRIMARY KEY
                    REFERENCES events(offset),
                payload TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS batches (
                batch_ref TEXT PRIMARY KEY,
                payload_sha256 TEXT NOT NULL,
                before_ref TEXT,
                after_ref TEXT NOT NULL,
                start_offset INTEGER NOT NULL,
                end_offset INTEGER NOT NULL
            );
        """)

        row = self.db.execute(
            "SELECT source_ref FROM state WHERE singleton=1"
        ).fetchone()

        if row is None:
            self.db.execute(
                "INSERT INTO state VALUES(1,?,NULL,0)",
                (source_ref,),
            )
        else:
            need(row[0] == source_ref, "SOURCE_REF_MISMATCH")

        st = os.lstat(self.path)
        need(not (st.st_mode & 0o077), "DATABASE_PERMISSION_FAILURE")
        need(st.st_nlink == 1, "DATABASE_HARDLINK_REJECTED")

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def resume_cursor(self):
        """Return raw cursor only to the trusted local reader."""
        row = self.db.execute(
            "SELECT cursor_ref,next_offset FROM state "
            "WHERE singleton=1"
        ).fetchone()

        ref, offset = row

        if offset == 0:
            return None

        saved = self.db.execute(
            "SELECT cursor_ref,raw_cursor FROM private_cursors "
            "WHERE offset=?",
            (offset - 1,),
        ).fetchone()

        need(saved is not None, "PRIVATE_CURSOR_MISSING")
        need(saved[0] == ref, "CURSOR_REFERENCE_MISMATCH")
        need(cursor_ref(saved[1]) == ref, "CURSOR_INTEGRITY_FAILURE")

        return saved[1]

    def summary(self):
        row = self.db.execute(
            "SELECT cursor_ref,next_offset FROM state "
            "WHERE singleton=1"
        ).fetchone()

        return {
            "source_ref": self.source_ref,
            "cursor_ref": row[0],
            "next_offset": row[1],
            "events": self.db.execute(
                "SELECT COUNT(*) FROM events"
            ).fetchone()[0],
            "evidence": self.db.execute(
                "SELECT COUNT(*) FROM evidence"
            ).fetchone()[0],
            "batches": self.db.execute(
                "SELECT COUNT(*) FROM batches"
            ).fetchone()[0],
            "raw_cursor_exported": False,
        }

    def commit_batch(self, records, before_cursor=None):
        need(type(records) is list, "RECORDS_INVALID")
        need(1 <= len(records) <= MAX_BATCH, "BATCH_LIMIT_INVALID")

        if before_cursor is not None:
            validate_cursor(before_cursor)

        prepared = []
        seen = set()

        for record in records:
            need(
                type(record) is dict
                and set(record) == {"cursor", "payload", "evidence"},
                "RECORD_SCHEMA_INVALID",
            )

            raw = validate_cursor(record["cursor"])
            ref = cursor_ref(raw)

            need(ref not in seen, "DUPLICATE_CURSOR_IN_BATCH")
            seen.add(ref)

            need(type(record["payload"]) is dict, "PAYLOAD_INVALID")
            need(type(record["evidence"]) is dict, "EVIDENCE_INVALID")

            payload = canonical(record["payload"])
            evidence = canonical(record["evidence"])

            event_ref = sha(
                EVENT_DOMAIN
                + self.source_ref.encode()
                + ref.encode()
            )

            prepared.append({
                "cursor": raw,
                "cursor_ref": ref,
                "event_ref": event_ref,
                "payload": payload,
                "evidence": evidence,
            })

        before_ref = (
            cursor_ref(before_cursor)
            if before_cursor is not None else None
        )

        need(
            before_ref != prepared[0]["cursor_ref"],
            "CURSOR_DID_NOT_ADVANCE",
        )

        after_ref = prepared[-1]["cursor_ref"]

        envelope = {
            "source_ref": self.source_ref,
            "before_ref": before_ref,
            "after_ref": after_ref,
            "records": [
                {
                    "cursor_ref": x["cursor_ref"],
                    "event_ref": x["event_ref"],
                    "payload": x["payload"],
                    "evidence": x["evidence"],
                }
                for x in prepared
            ],
        }

        payload_sha = sha(canonical(envelope).encode())
        batch_ref = sha(BATCH_DOMAIN + payload_sha.encode())

        existing = self.db.execute(
            "SELECT payload_sha256 FROM batches WHERE batch_ref=?",
            (batch_ref,),
        ).fetchone()

        if existing:
            need(existing[0] == payload_sha, "BATCH_HASH_COLLISION")
            return {
                "duplicate": True,
                "batch_ref": batch_ref,
                "state": self.summary(),
            }

        self.db.execute("BEGIN IMMEDIATE")

        try:
            current = self.db.execute(
                "SELECT cursor_ref,next_offset FROM state "
                "WHERE singleton=1"
            ).fetchone()

            current_ref, start = current

            if start == 0:
                need(before_cursor is None, "INITIAL_CURSOR_MISMATCH")
            else:
                need(before_cursor is not None, "BEFORE_CURSOR_REQUIRED")

                saved = self.db.execute(
                    "SELECT raw_cursor FROM private_cursors "
                    "WHERE offset=?",
                    (start - 1,),
                ).fetchone()

                need(saved is not None, "CHECKPOINT_MISSING")
                need(current_ref == before_ref, "BEFORE_REF_MISMATCH")
                need(saved[0] == before_cursor, "BEFORE_CURSOR_MISMATCH")

            for i, item in enumerate(prepared):
                offset = start + i

                self.db.execute(
                    "INSERT INTO events VALUES(?,?,?,?)",
                    (
                        offset,
                        item["event_ref"],
                        item["cursor_ref"],
                        item["payload"],
                    ),
                )

                self.db.execute(
                    "INSERT INTO private_cursors VALUES(?,?,?)",
                    (
                        offset,
                        item["cursor_ref"],
                        item["cursor"],
                    ),
                )

                self.db.execute(
                    "INSERT INTO evidence VALUES(?,?)",
                    (offset, item["evidence"]),
                )

            end = start + len(prepared)

            self.db.execute(
                "INSERT INTO batches VALUES(?,?,?,?,?,?)",
                (
                    batch_ref,
                    payload_sha,
                    before_ref,
                    after_ref,
                    start,
                    end,
                ),
            )

            self.db.execute(
                "UPDATE state SET cursor_ref=?,next_offset=? "
                "WHERE singleton=1",
                (after_ref, end),
            )

            self.db.execute("COMMIT")

        except Exception:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

        return {
            "duplicate": False,
            "batch_ref": batch_ref,
            "state": self.summary(),
        }
