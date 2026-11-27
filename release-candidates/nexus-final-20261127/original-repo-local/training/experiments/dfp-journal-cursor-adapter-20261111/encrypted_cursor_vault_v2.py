"""Multi-key encrypted cursor vault.
Isolated synthetic development. No live journal integration.
V1 database compatibility is preserved through legacy AAD.
"""

import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from encrypted_cursor_vault import (
    EncryptedCursorVault as LegacyVault,
    VaultError,
    need,
    canonical,
    sha,
    BATCH_DOMAIN,
    EVENT_DOMAIN,
    MAX_BATCH,
    MAX_JSON_BYTES,
    MAX_NONCE_ATTEMPTS,
)

from journal_cursor import validate_cursor, cursor_ref
from key_provider import KeyProvider, KeyProviderError


SCHEMA_V2 = "nexus-encrypted-cursor-vault-v2"


class EncryptedCursorVault(LegacyVault):

    def __init__(
        self,
        path,
        source_ref,
        key_provider,
        legacy_key_identity,
    ):
        need(
            isinstance(key_provider, KeyProvider),
            "KEY_PROVIDER_REQUIRED",
        )

        need(
            type(legacy_key_identity) is tuple
            and len(legacy_key_identity) == 2,
            "LEGACY_KEY_IDENTITY_REQUIRED",
        )

        try:
            legacy_key = key_provider.get_key(
                *legacy_key_identity
            )
        except KeyProviderError:
            raise VaultError("LEGACY_KEY_UNAVAILABLE") from None

        self.key_provider = key_provider
        self.legacy_key_identity = legacy_key_identity

        # Parent retains V1 schema and exact V1 AAD behavior.
        super().__init__(path, source_ref, legacy_key)

        # Sidecar metadata avoids changing any V1 table.
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS cursor_key_metadata (
                offset INTEGER PRIMARY KEY
                    REFERENCES private_cursors(offset)
                    DEFERRABLE INITIALLY DEFERRED,
                key_id TEXT NOT NULL,
                key_version INTEGER NOT NULL
                    CHECK(key_version BETWEEN 1 AND 2147483647)
            )
        """)

        self._check_database()

    def _aad_v2(self, ref, offset, key_id, key_version):
        return canonical({
            "schema": SCHEMA_V2,
            "source_ref": self.source_ref,
            "cursor_ref": ref,
            "offset": offset,
            "key_id": key_id,
            "key_version": key_version,
        }).encode("utf-8")

    def _encrypt(self, raw, ref, offset):

        raw = validate_cursor(raw)

        key_id, key_version = self.key_provider.active_identity
        key = self.key_provider.get_key(key_id, key_version)

        aad = self._aad_v2(
            ref, offset, key_id, key_version
        )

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

            ciphertext = AESGCM(key).encrypt(
                nonce,
                raw.encode("ascii"),
                aad,
            )

            # Same SQLite transaction as events/evidence/checkpoint.
            self.db.execute(
                "INSERT INTO cursor_key_metadata VALUES(?,?,?)",
                (offset, key_id, key_version),
            )

            return nonce, ciphertext

        raise VaultError("NONCE_COLLISION_LIMIT")

    def _decrypt(self, ref, offset, nonce, ciphertext):

        metadata = self.db.execute(
            "SELECT key_id,key_version "
            "FROM cursor_key_metadata WHERE offset=?",
            (offset,),
        ).fetchone()

        try:
            if metadata is None:
                # Historical V1 row: preserve original AAD exactly.
                identity = self.legacy_key_identity
                key = self.key_provider.get_key(*identity)
                aad = super()._aad(ref, offset)

            else:
                key_id, key_version = metadata

                key = self.key_provider.get_key(
                    key_id, key_version
                )

                aad = self._aad_v2(
                    ref, offset, key_id, key_version
                )

            raw = AESGCM(key).decrypt(
                nonce,
                ciphertext,
                aad,
            ).decode("ascii")

            validate_cursor(raw)

            need(
                cursor_ref(raw) == ref,
                "CURSOR_REFERENCE_MISMATCH",
            )

            return raw

        except KeyProviderError:
            raise VaultError("CURSOR_KEY_UNAVAILABLE") from None

        except Exception:
            raise VaultError(
                "CURSOR_AUTHENTICATION_FAILED"
            ) from None

    def commit_batch(self, records, before_cursor=None):
        """Commit a batch or acknowledge its prior delivery atomically."""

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

        # Serialize writers before consulting the batch table so a retry
        # can see a batch committed by the writer it waited for.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            existing = self.db.execute(
                "SELECT payload_sha256 FROM batches WHERE batch_ref=?",
                (batch_ref,),
            ).fetchone()
            duplicate = existing is not None
            if duplicate:
                need(existing[0] == payload_sha, "BATCH_HASH_COLLISION")
            else:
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

            state = self.summary()
            self.db.execute("COMMIT")

        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

        self._check_database()
        return {
            "duplicate": duplicate,
            "batch_ref": batch_ref,
            "state": state,
        }

    def summary(self):

        result = super().summary()

        result["schema"] = SCHEMA_V2
        result["key_provider"] = self.key_provider.summary()
        result["legacy_key_identity"] = {
            "key_id": self.legacy_key_identity[0],
            "key_version": self.legacy_key_identity[1],
        }

        result["multi_key_records"] = self.db.execute(
            "SELECT COUNT(*) FROM cursor_key_metadata"
        ).fetchone()[0]

        return result
