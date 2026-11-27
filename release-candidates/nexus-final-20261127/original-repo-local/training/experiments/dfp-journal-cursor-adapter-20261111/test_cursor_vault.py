import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path

from cursor_vault import CursorVault, VaultError


SOURCE = "a" * 64


def record(cursor, value):
    return {
        "cursor": cursor,
        "payload": {"event": value},
        "evidence": {"synthetic": True},
    }


class VaultTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "vault.sqlite3"
        self.vault = CursorVault(self.path, SOURCE)

    def tearDown(self):
        try:
            self.vault.close()
        except Exception:
            pass
        self.temp.cleanup()

    def test_atomic_event_evidence_cursor_commit(self):
        result = self.vault.commit_batch([
            record("cursor-001", 1),
            record("cursor-002", 2),
        ])

        self.assertFalse(result["duplicate"])
        state = self.vault.summary()
        self.assertEqual(state["events"], 2)
        self.assertEqual(state["evidence"], 2)
        self.assertEqual(state["next_offset"], 2)
        self.assertEqual(state["batches"], 1)

    def test_restart_recovers_private_cursor(self):
        self.vault.commit_batch([
            record("cursor-001", 1),
        ])

        self.vault.close()
        self.vault = CursorVault(self.path, SOURCE)

        self.assertEqual(
            self.vault.resume_cursor(),
            "cursor-001",
        )

    def test_idempotent_retry(self):
        batch = [record("cursor-001", 1)]

        first = self.vault.commit_batch(batch)
        second = self.vault.commit_batch(batch)

        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(self.vault.summary()["events"], 1)

    def test_second_batch_advances_checkpoint(self):
        self.vault.commit_batch([
            record("cursor-001", 1),
        ])

        self.vault.commit_batch(
            [record("cursor-002", 2)],
            before_cursor="cursor-001",
        )

        self.assertEqual(
            self.vault.resume_cursor(),
            "cursor-002",
        )
        self.assertEqual(self.vault.summary()["next_offset"], 2)

    def test_wrong_before_cursor_rejected(self):
        self.vault.commit_batch([
            record("cursor-001", 1),
        ])

        with self.assertRaises(VaultError):
            self.vault.commit_batch(
                [record("cursor-002", 2)],
                before_cursor="wrong-cursor",
            )

        self.assertEqual(self.vault.summary()["next_offset"], 1)

    def test_changed_retry_rejected(self):
        self.vault.commit_batch([
            record("cursor-001", 1),
        ])

        with self.assertRaises(VaultError):
            self.vault.commit_batch([
                record("cursor-001", 999),
            ])

        self.assertEqual(self.vault.summary()["events"], 1)

    def test_sql_failure_rolls_back_everything(self):
        self.vault.db.execute("""
            CREATE TRIGGER synthetic_failure
            BEFORE INSERT ON evidence
            BEGIN
                SELECT RAISE(ABORT,'synthetic failure');
            END;
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.vault.commit_batch([
                record("cursor-001", 1),
            ])

        state = self.vault.summary()

        self.assertEqual(state["events"], 0)
        self.assertEqual(state["evidence"], 0)
        self.assertEqual(state["batches"], 0)
        self.assertEqual(state["next_offset"], 0)
        self.assertIsNone(state["cursor_ref"])

    def test_raw_cursor_not_in_summary(self):
        self.vault.commit_batch([
            record("cursor-SECRET-001", 1),
        ])

        summary = str(self.vault.summary())

        self.assertNotIn("cursor-SECRET-001", summary)
        self.assertFalse(self.vault.summary()["raw_cursor_exported"])

    def test_private_database_permissions(self):
        mode = stat.S_IMODE(os.lstat(self.path).st_mode)
        self.assertEqual(mode & 0o077, 0)

    def test_nonprivate_directory_rejected(self):
        other = Path(self.temp.name) / "public"
        other.mkdir()
        os.chmod(other, 0o755)

        try:
            with self.assertRaises(VaultError):
                CursorVault(other / "vault.sqlite3", SOURCE)
        finally:
            os.chmod(other, 0o700)

    def test_symlink_database_rejected(self):
        target = self.root / "target"
        target.write_bytes(b"synthetic")
        link = self.root / "link.sqlite3"
        link.symlink_to(target)

        with self.assertRaises(VaultError):
            CursorVault(link, SOURCE)

    def test_hardlink_database_rejected(self):
        target = self.root / "target.db"
        target.write_bytes(b"synthetic")
        os.chmod(target, 0o600)

        link = self.root / "hardlink.db"
        os.link(target, link)

        with self.assertRaises(VaultError):
            CursorVault(link, SOURCE)

    def test_source_identity_mismatch(self):
        with self.assertRaises(VaultError):
            CursorVault(self.path, "b" * 64)

    def test_duplicate_cursor_in_batch_rejected(self):
        with self.assertRaises(VaultError):
            self.vault.commit_batch([
                record("cursor-001", 1),
                record("cursor-001", 2),
            ])

        self.assertEqual(self.vault.summary()["events"], 0)

    def test_batch_bound(self):
        records = [
            record(f"cursor-{i:04d}", i)
            for i in range(257)
        ]

        with self.assertRaises(VaultError):
            self.vault.commit_batch(records)

        self.assertEqual(self.vault.summary()["events"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
