import os
import sqlite3
import tempfile
import unittest

from pathlib import Path

from encrypted_cursor_vault import VaultError
from encrypted_cursor_vault_v2 import EncryptedCursorVault
from key_provider import KeyProvider


class RecoveryTests(unittest.TestCase):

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
            self.db, self.source,
            self.provider, ("legacy", 1)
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
            "payload": {"event": "synthetic", "n": n},
            "evidence": {"source": "synthetic", "n": n},
        }

    def reopen(self):
        self.vault.close()
        self.vault = EncryptedCursorVault(
            self.db, self.source,
            self.provider, ("legacy", 1)
        )

    def test_restart_recovers_latest_cursor_after_rotation(self):
        old = "recovery-old-cursor"
        new = "recovery-new-cursor"

        self.vault.commit_batch([self.record(old, 1)])

        self.provider.activate("rotated", 2)

        self.vault.commit_batch(
            [self.record(new, 2)],
            before_cursor=old,
        )

        self.reopen()

        self.assertEqual(self.vault.resume_cursor(), new)

        row = self.vault.db.execute(
            "SELECT cursor_ref,nonce,ciphertext "
            "FROM private_cursors WHERE offset=0"
        ).fetchone()

        self.assertEqual(
            self.vault._decrypt(
                row[0], 0, row[1], row[2]
            ),
            old,
        )

        identities = self.vault.db.execute(
            "SELECT key_id,key_version "
            "FROM cursor_key_metadata ORDER BY offset"
        ).fetchall()

        self.assertEqual(
            identities,
            [("legacy", 1), ("rotated", 2)],
        )

    def test_idempotent_retry_after_restart(self):
        records = [self.record("restart-retry-cursor")]

        first = self.vault.commit_batch(records)
        self.reopen()

        second = self.vault.commit_batch(records)

        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(second["state"]["events"], 1)
        self.assertEqual(
            second["state"]["next_offset"], 1
        )

    def test_unknown_key_version_after_restart(self):
        self.vault.commit_batch([
            self.record("restart-unknown-key")
        ])

        self.vault.db.execute(
            "UPDATE cursor_key_metadata "
            "SET key_version=999 WHERE offset=0"
        )

        self.reopen()

        with self.assertRaises(VaultError):
            self.vault.resume_cursor()

    def test_key_metadata_failure_rolls_back_all_records(self):
        self.vault.db.execute("""
            CREATE TRIGGER fail_key_metadata
            BEFORE INSERT ON cursor_key_metadata
            BEGIN
                SELECT RAISE(ABORT, 'synthetic_key_failure');
            END;
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.vault.commit_batch([
                self.record("restart-atomic-failure")
            ])

        state = self.vault.summary()

        self.assertEqual(state["next_offset"], 0)
        self.assertEqual(state["events"], 0)
        self.assertEqual(state["evidence"], 0)
        self.assertEqual(state["batches"], 0)
        self.assertEqual(state["multi_key_records"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
