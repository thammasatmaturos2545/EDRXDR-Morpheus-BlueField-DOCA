from pathlib import Path
import os
import sqlite3
import tempfile
import unittest
from step175_severity_checkpoint import Intake

STREAM = "a"*64

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/"state.sqlite"
        self.queue = Intake(self.path)
        self.queue.initialize(STREAM, 0, 10)

    def tearDown(self):
        self.queue.close()
        self.temp.cleanup()

    def record(self, offset=10):
        return {
            "uid": "b"*64,
            "topic": "morpheus-input",
            "partition": 0,
            "offset": offset,
            "payload": {"fixture": True},
        }

    def test_reopen_resume_and_replay(self):
        record = self.record()
        self.assertEqual(self.queue.stage(STREAM, record, True, "in_scope"), "queued")
        self.queue.close()
        self.queue = Intake(self.path)
        # Initialization cannot silently overwrite an existing checkpoint.
        self.assertEqual(self.queue.initialize(STREAM, 0, 99), 11)
        self.assertEqual(self.queue.resume(STREAM, 0, 0, 100), 11)
        self.assertEqual(self.queue.stage(STREAM, record, True, "in_scope"), "replayed")
        self.assertEqual(
            self.queue.db.execute("SELECT COUNT(*) FROM inbox").fetchone()[0], 1
        )

    def test_changed_replay_rejected(self):
        self.queue.stage(STREAM, self.record(), True, "in_scope")
        changed = self.record()
        changed["payload"] = {"fixture": False}
        with self.assertRaises(ValueError):
            self.queue.stage(STREAM, changed, True, "in_scope")
        self.assertEqual(self.queue.position(STREAM, 0), 11)

    def test_gap_and_expired_checkpoint_blocked(self):
        with self.assertRaises(ValueError):
            self.queue.stage(STREAM, self.record(12), True, "in_scope")
        with self.assertRaises(ValueError):
            self.queue.resume(STREAM, 0, 11, 100)
        self.assertEqual(self.queue.position(STREAM, 0), 10)

    def test_checkpoint_failure_rolls_back_inbox_and_receipt(self):
        self.queue.db.execute("""
            CREATE TEMP TRIGGER injected_checkpoint_failure
            BEFORE UPDATE ON checkpoints
            BEGIN SELECT RAISE(ABORT,'fixture failure'); END
        """)
        with self.assertRaises(sqlite3.DatabaseError):
            self.queue.stage(STREAM, self.record(), True, "in_scope")
        self.assertEqual(self.queue.position(STREAM, 0), 10)
        for table in ("inbox", "intake_receipts"):
            self.assertEqual(
                self.queue.db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0], 0
            )

    def test_out_of_scope_receipt_advances_without_queueing(self):
        self.assertEqual(
            self.queue.stage(STREAM, self.record(), False, "outside_agent_scope"),
            "ignored",
        )
        self.assertEqual(self.queue.position(STREAM, 0), 11)
        self.assertEqual(
            self.queue.db.execute("SELECT COUNT(*) FROM inbox").fetchone()[0], 0
        )

if __name__ == "__main__":
    os.umask(0o077)
    unittest.main(verbosity=2)
