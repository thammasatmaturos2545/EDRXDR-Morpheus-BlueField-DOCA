import json
import os
import sqlite3
import tempfile
import unittest

from pathlib import Path

from encrypted_cursor_vault import (
    EncryptedCursorVault as LegacyVault,
    VaultError,
)

from encrypted_cursor_vault_v2 import (
    EncryptedCursorVault,
    SCHEMA_V2,
)

from key_provider import KeyProvider


class MultiKeyVaultTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.parent = Path(self.tmp.name)
        os.chmod(self.parent, 0o700)

        self.db = self.parent / "vault.sqlite"
        self.source = "a" * 64

        self.k1 = bytes(range(32))
        self.k2 = bytes(range(1, 33))

        self.provider = KeyProvider(
            {
                ("legacy", 1): self.k1,
                ("rotated", 2): self.k2,
            },
            ("legacy", 1),
        )

        self.vault = EncryptedCursorVault(
            self.db,
            self.source,
            self.provider,
            ("legacy", 1),
        )

    def tearDown(self):
        if getattr(self, "vault", None):
            try:
                self.vault.close()
            except sqlite3.Error:
                pass
        self.tmp.cleanup()

    def record(self, cursor, n=1):
        return {
            "cursor": cursor,
            "payload": {"event": "ssh_auth_success", "n": n},
            "evidence": {"source": "synthetic", "n": n},
        }

    def test_v1_legacy_database_remains_decryptable(self):
        legacy_path = self.parent / "legacy.sqlite"

        old = LegacyVault(
            legacy_path, self.source, self.k1
        )
        raw = "synthetic-v1-cursor"
        old.commit_batch([self.record(raw)])
        old.close()

        upgraded = EncryptedCursorVault(
            legacy_path,
            self.source,
            self.provider,
            ("legacy", 1),
        )

        try:
            self.assertEqual(upgraded.resume_cursor(), raw)
            self.assertEqual(
                upgraded.summary()["multi_key_records"], 0
            )
        finally:
            upgraded.close()

    def test_v2_write_stores_key_identity(self):
        raw = "synthetic-v2-cursor"

        self.vault.commit_batch([self.record(raw)])

        row = self.vault.db.execute(
            "SELECT key_id,key_version "
            "FROM cursor_key_metadata WHERE offset=0"
        ).fetchone()

        self.assertEqual(row, ("legacy", 1))
        self.assertEqual(self.vault.resume_cursor(), raw)
        self.assertEqual(self.vault.summary()["schema"], SCHEMA_V2)

        aad = self.vault._aad_v2(
            "b" * 64, 0, "legacy", 1
        )

        self.assertIn(b'"key_id":"legacy"', aad)
        self.assertIn(b'"key_version":1', aad)

    def test_old_key_decryption_after_rotation(self):
        first = "synthetic-old-key-cursor"
        second = "synthetic-new-key-cursor"

        self.vault.commit_batch([
            self.record(first, 1)
        ])

        self.provider.activate("rotated", 2)

        # This also requires successful decryption of the
        # previous cursor during before-cursor validation.
        self.vault.commit_batch(
            [self.record(second, 2)],
            before_cursor=first,
        )

        old = self.vault.db.execute(
            "SELECT cursor_ref,nonce,ciphertext "
            "FROM private_cursors WHERE offset=0"
        ).fetchone()

        self.assertEqual(
            self.vault._decrypt(old[0], 0, old[1], old[2]),
            first,
        )

        self.assertEqual(self.vault.resume_cursor(), second)

        identities = self.vault.db.execute(
            "SELECT key_id,key_version "
            "FROM cursor_key_metadata ORDER BY offset"
        ).fetchall()

        self.assertEqual(
            identities,
            [("legacy", 1), ("rotated", 2)],
        )

    def test_unknown_key_fails_closed(self):
        self.vault.commit_batch([
            self.record("synthetic-unknown-key")
        ])

        self.vault.db.execute(
            "UPDATE cursor_key_metadata SET key_id=?",
            ("missing-key",),
        )

        with self.assertRaises(VaultError):
            self.vault.resume_cursor()

    def test_ciphertext_tampering_rejected(self):
        self.vault.commit_batch([
            self.record("synthetic-tamper")
        ])

        ciphertext = self.vault.db.execute(
            "SELECT ciphertext FROM private_cursors"
        ).fetchone()[0]

        damaged = bytearray(ciphertext)
        damaged[-1] ^= 1

        self.vault.db.execute(
            "UPDATE private_cursors SET ciphertext=?",
            (bytes(damaged),),
        )

        with self.assertRaises(VaultError):
            self.vault.resume_cursor()

    def test_key_metadata_is_authenticated(self):
        self.vault.commit_batch([
            self.record("synthetic-aad-test")
        ])

        self.vault.db.execute(
            "UPDATE cursor_key_metadata "
            "SET key_version=2 WHERE offset=0"
        )

        with self.assertRaises(VaultError):
            self.vault.resume_cursor()

    def test_atomic_event_evidence_and_key_metadata(self):
        self.vault.db.execute("""
            CREATE TRIGGER fail_evidence
            BEFORE INSERT ON evidence
            BEGIN
                SELECT RAISE(ABORT, 'synthetic_failure');
            END;
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.vault.commit_batch([
                self.record("synthetic-rollback")
            ])

        summary = self.vault.summary()

        self.assertEqual(summary["next_offset"], 0)
        self.assertEqual(summary["events"], 0)
        self.assertEqual(summary["evidence"], 0)
        self.assertEqual(summary["batches"], 0)
        self.assertEqual(summary["multi_key_records"], 0)

    def test_idempotent_retry(self):
        records = [
            self.record("synthetic-idempotent")
        ]

        first = self.vault.commit_batch(records)
        second = self.vault.commit_batch(records)

        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(second["state"]["events"], 1)

    def test_nonce_uniqueness(self):
        records = [
            self.record(f"synthetic-nonce-{i}", i)
            for i in range(10)
        ]

        self.vault.commit_batch(records)

        nonces = [
            x[0] for x in self.vault.db.execute(
                "SELECT nonce FROM private_cursors"
            )
        ]

        self.assertEqual(len(nonces), 10)
        self.assertEqual(len(set(nonces)), 10)

    def test_plaintext_cursor_not_stored(self):
        raw = "SYNTHETIC_PLAINTEXT_SECRET_123456789"

        self.vault.commit_batch([self.record(raw)])

        summary = json.dumps(self.vault.summary())
        self.assertNotIn(raw, summary)

        self.vault.close()
        self.vault = None

        data = self.db.read_bytes()
        self.assertNotIn(raw.encode(), data)

    def test_wrong_source_rejected(self):
        with self.assertRaises(VaultError):
            EncryptedCursorVault(
                self.db,
                "b" * 64,
                self.provider,
                ("legacy", 1),
            )

    def test_private_permissions(self):
        self.assertEqual(
            self.db.stat().st_mode & 0o777,
            0o600,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
