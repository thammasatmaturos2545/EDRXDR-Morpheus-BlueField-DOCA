from pathlib import Path
import os
import tempfile
import unittest
from step174_severity_inbox import Inbox

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/"inbox.sqlite"
        self.queue = Inbox(self.path)

    def tearDown(self):
        self.queue.close()
        self.temp.cleanup()

    def row(self, letter="a", offset=1):
        return {
            "uid": letter*64,
            "topic": "morpheus-input",
            "partition": 0,
            "offset": offset,
            "payload": {"fixture": letter},
        }

    def test_pending_survives_reopen_and_replay(self):
        row = self.row()
        self.assertEqual(self.queue.enqueue([row]), 1)
        self.queue.close()
        self.queue = Inbox(self.path)
        self.assertEqual(self.queue.enqueue([row]), 0)
        self.assertEqual(len(self.queue.claim("1"*32)), 1)

    def test_conflict_rolls_back_entire_enqueue(self):
        self.queue.enqueue([self.row()])
        changed = self.row()
        changed["payload"] = {"fixture": "changed"}
        with self.assertRaises(ValueError):
            self.queue.enqueue([self.row("b", 2), changed])
        self.assertEqual(
            self.queue.db.execute("SELECT COUNT(*) FROM inbox").fetchone()[0], 1
        )

    def test_transport_collision_rejected(self):
        self.queue.enqueue([self.row()])
        with self.assertRaises(Exception):
            self.queue.enqueue([self.row("b", 1)])
        self.assertEqual(
            self.queue.db.execute("SELECT COUNT(*) FROM inbox").fetchone()[0], 1
        )

    def test_dispatched_is_not_automatically_retried(self):
        self.queue.enqueue([self.row()])
        self.queue.claim("1"*32)
        self.queue.close()
        self.queue = Inbox(self.path)
        self.assertEqual(self.queue.claim("2"*32), [])
        self.assertEqual(
            self.queue.db.execute(
                "SELECT state FROM attempts WHERE id=?", ("1"*32,)
            ).fetchone()[0], "dispatched"
        )

    def test_completion_replay_and_conflict(self):
        self.queue.enqueue([self.row()])
        self.queue.claim("1"*32)
        self.queue.complete("1"*32, "a"*64)
        self.queue.complete("1"*32, "a"*64)
        with self.assertRaises(ValueError):
            self.queue.complete("1"*32, "b"*64)
        self.assertEqual(
            self.queue.db.execute("SELECT state FROM inbox").fetchone()[0],
            "completed",
        )

    def test_unknown_completion_rejected(self):
        with self.assertRaises(ValueError):
            self.queue.complete("9"*32, "a"*64)

if __name__ == "__main__":
    os.umask(0o077)
    unittest.main(verbosity=2)
