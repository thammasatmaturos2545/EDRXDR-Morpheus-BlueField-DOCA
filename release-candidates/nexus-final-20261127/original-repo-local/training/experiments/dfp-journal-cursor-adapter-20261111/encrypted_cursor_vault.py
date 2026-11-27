"""Isolated AES-256-GCM encrypted journal cursor vault.
Synthetic development only. No live journal integration.
"""

import hashlib
import json
import os
import re
import sqlite3
import stat

from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

from journal_cursor import validate_cursor, cursor_ref


SCHEMA = "nexus-encrypted-cursor-vault-v1"
EVENT_DOMAIN = b"nexus-encrypted-event-v1\x00"
BATCH_DOMAIN = b"nexus-encrypted-batch-v1\x00"

MAX_BATCH = 1000
MAX_CURSOR_BYTES = 4096
MAX_JSON_BYTES = 65536
MAX_NONCE_ATTEMPTS = 16


class VaultError(ValueError):
    pass


def need(condition, reason):
    if not condition:
        raise VaultError(reason)


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def sha(value):
    return hashlib.sha256(value).hexdigest()


class EncryptedCursorVault:

    def __init__(self, path, source_ref, key):

        need(
            type(source_ref) is str
            and re.fullmatch(r"[0-9a-f]{64}", source_ref),
            "INVALID_SOURCE_REF",
        )

        need(
            type(key) is bytes and len(key) == 32,
            "AES256_KEY_REQUIRED",
        )

        self.source_ref = source_ref
        self.aead = AESGCM(key)
        self.path = Path(path).absolute()

        parent = self.path.parent

        need(not parent.is_symlink(), "PARENT_SYMLINK")
        need(parent.is_dir(), "PRIVATE_PARENT_REQUIRED")
        need(parent.resolve() == parent, "PARENT_PATH_UNSAFE")

        pst = os.lstat(parent)

        need(
            stat.S_ISDIR(pst.st_mode)
            and pst.st_uid == os.geteuid()
            and not (pst.st_mode & 0o077),
            "PRIVATE_PARENT_REQUIRED",
        )

        need(not self.path.is_symlink(), "DATABASE_SYMLINK")

        if self.path.exists():

            st = os.lstat(self.path)

            need(stat.S_ISREG(st.st_mode), "DATABASE_NOT_REGULAR")
            need(st.st_uid == os.geteuid(), "DATABASE_OWNER_MISMATCH")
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
                next_offset INTEGER NOT NULL CHECK(next_offset>=0)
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
                nonce BLOB NOT NULL UNIQUE
                    CHECK(length(nonce)=12),
                ciphertext BLOB NOT NULL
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

        self._check_database()

    def _check_database(self):

        st = os.lstat(self.path)

        need(stat.S_ISREG(st.st_mode), "DATABASE_NOT_REGULAR")
        need(st.st_uid == os.geteuid(), "DATABASE_OWNER_MISMATCH")
        need(st.st_nlink == 1, "DATABASE_HARDLINK_REJECTED")
        need(not (st.st_mode & 0o077), "DATABASE_PERMISSION_FAILURE")

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _aad(self, ref, offset):

        return canonical({
            "schema": SCHEMA,
            "source_ref": self.source_ref,
            "cursor_ref": ref,
            "offset": offset,
        }).encode("utf-8")

    def _encrypt(self, raw, ref, offset):

        plaintext = raw.encode("ascii")
        aad = self._aad(ref, offset)

        for _ in range(MAX_NONCE_ATTEMPTS):

            nonce = os.urandom(12)

            need(
                type(nonce) is bytes and len(nonce) == 12,
                "NONCE_INVALID",
            )

            exists = self.db.execute(
                "SELECT 1 FROM private_cursors WHERE nonce=?",
                (nonce,),
            ).fetchone()

            if exists:
                continue

            ciphertext = self.aead.encrypt(
                nonce,
                plaintext,
                aad,
            )

            return nonce, ciphertext

        raise VaultError("NONCE_COLLISION_LIMIT")

    def _decrypt(self, ref, offset, nonce, ciphertext):

        try:

            raw = self.aead.decrypt(
                nonce,
                ciphertext,
                self._aad(ref, offset),
            ).decode("ascii")

            validate_cursor(raw)

            need(
                cursor_ref(raw) == ref,
                "CURSOR_REFERENCE_MISMATCH",
            )

            return raw

        except Exception:
            raise VaultError(
                "CURSOR_AUTHENTICATION_FAILED"
            ) from None

    def resume_cursor(self):

        ref, offset = self.db.execute(
            "SELECT cursor_ref,next_offset FROM state "
            "WHERE singleton=1"
        ).fetchone()

        if offset == 0:
            return None

        saved = self.db.execute(
            "SELECT cursor_ref,nonce,ciphertext "
            "FROM private_cursors WHERE offset=?",
            (offset - 1,),
        ).fetchone()

        need(saved is not None, "PRIVATE_CURSOR_MISSING")
        need(saved[0] == ref, "CURSOR_REFERENCE_MISMATCH")

        return self._decrypt(
            saved[0],
            offset - 1,
            saved[1],
            saved[2],
        )

    def summary(self):

        row = self.db.execute(
            "SELECT cursor_ref,next_offset FROM state "
            "WHERE singleton=1"
        ).fetchone()

        return {
            "schema": SCHEMA,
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
            "encryption": "AES-256-GCM",
            "raw_cursor_exported": False,
            "raw_cursor_plaintext_at_rest": False,
        }

    def commit_batch(self, records, before_cursor=None):

        need(type(records) is list, "RECORDS_INVALID")
        need(1 <= len(records) <= MAX_BATCH, "BATCH_LIMIT_INVALID")

        if before_cursor is not None:
            validate_cursor(before_cursor)

        prepared = []
        seen = set()
        total_bytes = 0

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

            total_bytes += len(payload.encode()) + len(evidence.encode())

            need(
                len(payload.encode()) <= MAX_JSON_BYTES
                and len(evidence.encode()) <= MAX_JSON_BYTES,
                "JSON_SIZE_LIMIT",
            )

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

        need(total_bytes <= 4 * 1024 * 1024, "BATCH_SIZE_LIMIT")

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

            current_ref, start = self.db.execute(
                "SELECT cursor_ref,next_offset FROM state "
                "WHERE singleton=1"
            ).fetchone()

            if start == 0:

                need(
                    before_cursor is None,
                    "INITIAL_CURSOR_MISMATCH",
                )

            else:

                need(
                    before_cursor is not None,
                    "BEFORE_CURSOR_REQUIRED",
                )

                need(current_ref == before_ref, "BEFORE_REF_MISMATCH")

                need(
                    self.resume_cursor() == before_cursor,
                    "BEFORE_CURSOR_MISMATCH",
                )

            for i, item in enumerate(prepared):

                offset = start + i

                nonce, ciphertext = self._encrypt(
                    item["cursor"],
                    item["cursor_ref"],
                    offset,
                )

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
                    "INSERT INTO private_cursors VALUES(?,?,?,?)",
                    (
                        offset,
                        item["cursor_ref"],
                        nonce,
                        ciphertext,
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

        self._check_database()

        return {
            "duplicate": False,
            "batch_ref": batch_ref,
            "state": self.summary(),
        }
