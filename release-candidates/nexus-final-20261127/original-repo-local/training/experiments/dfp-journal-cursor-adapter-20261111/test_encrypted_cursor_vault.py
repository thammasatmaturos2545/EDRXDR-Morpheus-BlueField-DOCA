import json
import os
import sqlite3
import tempfile
import unittest

from pathlib import Path

from encrypted_cursor_vault import (
    EncryptedCursorVault,
    VaultError,
)


class EncryptedVaultTests(unittest.TestCase):

    def setUp(self):

        self.tmp = tempfile.TemporaryDirectory()
        self.parent = Path(self.tmp.name)
        os.chmod(self.parent, 0o700)

        self.db = self.parent / "vault.sqlite"
        self.key = bytes(range(32))
        self.source = "a" * 64

        self.vault = EncryptedCursorVault(
            self.db,
            self.source,
            self.key,
        )

    def tearDown(self):

        if getattr(self.vault, "db", None):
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

    def test_encryption_roundtrip(self):

        raw = "synthetic-cursor-001"

        self.vault.commit_batch([self.record(raw)])

        self.assertEqual(self.vault.resume_cursor(), raw)

    def test_restart_recovers_cursor(self):

        raw = "synthetic-cursor-002"

        self.vault.commit_batch([self.record(raw)])
        self.vault.close()

        self.vault = EncryptedCursorVault(
            self.db,
            self.source,
            self.key,
        )

        self.assertEqual(self.vault.resume_cursor(), raw)

    def test_tampered_ciphertext_rejected(self):

        raw = "synthetic-cursor-003"

        self.vault.commit_batch([self.record(raw)])

        nonce, ciphertext = self.vault.db.execute(
            "SELECT nonce,ciphertext FROM private_cursors"
        ).fetchone()

        damaged = bytearray(ciphertext)
        damaged[-1] ^= 1

        self.vault.db.execute(
            "UPDATE private_cursors SET ciphertext=? WHERE offset=0",
            (bytes(damaged),),
        )

        with self.assertRaises(VaultError):
            self.vault.resume_cursor()

    def test_wrong_key_rejected(self):

        self.vault.commit_batch([
            self.record("synthetic-cursor-004")
        ])

        self.vault.close()

        self.vault = EncryptedCursorVault(
            self.db,
            self.source,
            bytes(range(1, 33)),
        )

        with self.assertRaises(VaultError):
            self.vault.resume_cursor()

    def test_nonce_uniqueness(self):

        records = [
            self.record("synthetic-cursor-101", 1),
            self.record("synthetic-cursor-102", 2),
            self.record("synthetic-cursor-103", 3),
        ]

        self.vault.commit_batch(records)

        nonces = [
            x[0] for x in self.vault.db.execute(
                "SELECT nonce FROM private_cursors"
            ).fetchall()
        ]

        self.assertEqual(len(nonces), 3)
        self.assertEqual(len(set(nonces)), 3)

    def test_atomic_rollback(self):

        self.vault.db.execute("""
            CREATE TRIGGER fail_evidence
            BEFORE INSERT ON evidence
            BEGIN
                SELECT RAISE(ABORT, 'synthetic_failure');
            END;
        """)

        with self.assertRaises(sqlite3.IntegrityError):

            self.vault.commit_batch([
                self.record("synthetic-cursor-201")
            ])

        summary = self.vault.summary()

        self.assertEqual(summary["next_offset"], 0)
        self.assertEqual(summary["events"], 0)
        self.assertEqual(summary["evidence"], 0)
        self.assertEqual(summary["batches"], 0)

        count = self.vault.db.execute(
            "SELECT COUNT(*) FROM private_cursors"
        ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_idempotent_retry(self):

        records = [self.record("synthetic-cursor-301")]

        first = self.vault.commit_batch(records)
        second = self.vault.commit_batch(records)

        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(second["state"]["events"], 1)

    def test_plaintext_absent_from_sqlite(self):

        raw = "PLAINTEXT_CURSOR_SECRET_987654321"

        self.vault.commit_batch([self.record(raw)])

        summary = json.dumps(self.vault.summary())

        self.assertNotIn(raw, summary)

        columns = {
            x[1] for x in self.vault.db.execute(
                "PRAGMA table_info(private_cursors)"
            )
        }

        self.assertIn("nonce", columns)
        self.assertIn("ciphertext", columns)
        self.assertNotIn("raw_cursor", columns)

        self.vault.close()

        data = self.db.read_bytes()

        self.assertNotIn(raw.encode(), data)

        self.vault = EncryptedCursorVault(
            self.db,
            self.source,
            self.key,
        )

    def test_wrong_source_rejected(self):

        with self.assertRaises(VaultError):

            EncryptedCursorVault(
                self.db,
                "b" * 64,
                self.key,
            )

    def test_private_permissions(self):

        mode = self.db.stat().st_mode & 0o777

        self.assertEqual(mode, 0o600)


if __name__ == "__main__":
    unittest.main(verbosity=2)
