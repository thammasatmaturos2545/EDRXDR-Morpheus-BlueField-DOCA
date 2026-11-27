"""Subprocess crash recovery tests. Synthetic data and keys only."""

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path

from encrypted_cursor_vault import VaultError
from encrypted_cursor_vault_v2 import EncryptedCursorVault
from key_provider import KeyProvider


CHILD_MID_BATCH = r'''
import os
import sys

from pathlib import Path
from encrypted_cursor_vault_v2 import EncryptedCursorVault
from key_provider import KeyProvider

db = Path(sys.argv[1])
source = sys.argv[2]

provider = KeyProvider(
    {
        ("legacy", 1): bytes(range(32)),
        ("rotated", 2): bytes(range(1, 33)),
    },
    ("legacy", 1),
)

vault = EncryptedCursorVault(
    db, source, provider, ("legacy", 1)
)

vault.db.create_function(
    "crash_now", 0, lambda: os._exit(73)
)

vault.db.execute("""
    CREATE TRIGGER crash_mid_batch
    BEFORE INSERT ON evidence
    BEGIN
        SELECT crash_now();
    END
""")

records = [
    {
        "cursor": "process-crash-first",
        "payload": {"event": "synthetic", "n": 1},
        "evidence": {"source": "synthetic", "n": 1},
    },
    {
        "cursor": "process-crash-second",
        "payload": {"event": "synthetic", "n": 2},
        "evidence": {"source": "synthetic", "n": 2},
    },
]

vault.commit_batch(records)
os._exit(74)
'''


CHILD_AFTER_COMMIT = r'''
import os
import sys

from pathlib import Path
from encrypted_cursor_vault_v2 import EncryptedCursorVault
from key_provider import KeyProvider

db = Path(sys.argv[1])
source = sys.argv[2]

provider = KeyProvider(
    {
        ("legacy", 1): bytes(range(32)),
        ("rotated", 2): bytes(range(1, 33)),
    },
    ("rotated", 2),
)

vault = EncryptedCursorVault(
    db, source, provider, ("legacy", 1)
)

records = [
    {
        "cursor": "commit-crash-first",
        "payload": {"event": "synthetic", "n": 1},
        "evidence": {"source": "synthetic", "n": 1},
    },
    {
        "cursor": "commit-crash-second",
        "payload": {"event": "synthetic", "n": 2},
        "evidence": {"source": "synthetic", "n": 2},
    },
]

vault.commit_batch(records)

# Simulate crash after durable commit but before acknowledgment.
os._exit(74)
'''


class ProcessCrashRecoveryTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.parent = Path(self.tmp.name)
        os.chmod(self.parent, 0o700)

        self.db = self.parent / "vault.sqlite"
        self.source = "a" * 64

        self.provider = KeyProvider(
            {
                ("legacy", 1): bytes(range(32)),
                ("rotated", 2): bytes(range(1, 33)),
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
        if self.vault is not None:
            try:
                self.vault.close()
            except sqlite3.Error:
                pass

        self.tmp.cleanup()

    def records(self, prefix):
        return [
            {
                "cursor": f"{prefix}-first",
                "payload": {"event": "synthetic", "n": 1},
                "evidence": {"source": "synthetic", "n": 1},
            },
            {
                "cursor": f"{prefix}-second",
                "payload": {"event": "synthetic", "n": 2},
                "evidence": {"source": "synthetic", "n": 2},
            },
        ]

    def run_child(self, code, expected):
        self.vault.close()
        self.vault = None

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                code,
                str(self.db),
                self.source,
            ],
            cwd=Path(__file__).resolve().parent,
            env=env,
            capture_output=True,
            timeout=30,
        )

        self.assertEqual(
            result.returncode,
            expected,
            result.stderr.decode("utf-8", errors="replace"),
        )

    def reopen(self):
        self.vault = EncryptedCursorVault(
            self.db,
            self.source,
            self.provider,
            ("legacy", 1),
        )

    def test_process_crash_mid_transaction_rolls_back(self):
        self.run_child(CHILD_MID_BATCH, 73)
        self.reopen()

        state = self.vault.summary()

        self.assertEqual(state["events"], 0)
        self.assertEqual(state["evidence"], 0)
        self.assertEqual(state["batches"], 0)
        self.assertEqual(state["multi_key_records"], 0)
        self.assertEqual(state["next_offset"], 0)
        self.assertIsNone(self.vault.resume_cursor())

        integrity = self.vault.db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        self.assertEqual(integrity, "ok")

        self.vault.db.execute(
            "DROP TRIGGER crash_mid_batch"
        )

        records = self.records("process-crash")

        result = self.vault.commit_batch(records)

        self.assertFalse(result["duplicate"])
        self.assertEqual(result["state"]["events"], 2)
        self.assertEqual(result["state"]["evidence"], 2)
        self.assertEqual(result["state"]["next_offset"], 2)

        self.assertEqual(
            self.vault.resume_cursor(),
            "process-crash-second",
        )

        retry = self.vault.commit_batch(records)

        self.assertTrue(retry["duplicate"])
        self.assertEqual(retry["state"]["events"], 2)
        self.assertEqual(retry["state"]["next_offset"], 2)

    def test_process_crash_after_commit_is_idempotent(self):
        self.run_child(CHILD_AFTER_COMMIT, 74)
        self.reopen()

        state = self.vault.summary()

        self.assertEqual(state["events"], 2)
        self.assertEqual(state["evidence"], 2)
        self.assertEqual(state["batches"], 1)
        self.assertEqual(state["next_offset"], 2)

        self.assertEqual(
            self.vault.resume_cursor(),
            "commit-crash-second",
        )

        identities = self.vault.db.execute(
            """
            SELECT key_id, key_version
            FROM cursor_key_metadata
            ORDER BY offset
            """
        ).fetchall()

        self.assertEqual(
            identities,
            [("rotated", 2), ("rotated", 2)],
        )

        retry = self.vault.commit_batch(
            self.records("commit-crash")
        )

        self.assertTrue(retry["duplicate"])
        self.assertEqual(retry["state"]["events"], 2)
        self.assertEqual(retry["state"]["next_offset"], 2)

        integrity = self.vault.db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        self.assertEqual(integrity, "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
