import tempfile
import unittest
from pathlib import Path
from step120_window_store import Store

def event(uid="a", timestamp=301):
    return dict(uid=uid*64, subject_ref="b"*64, endpoint_ref="c"*64,
                timestamp=timestamp, kind="ssh_auth_success")

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"state.sqlite"
        self.s = Store(self.path)

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def key(self):
        return self.s.db.execute(
            "SELECT window_key FROM windows").fetchone()[0]

    def test_replay_deduplicates_membership(self):
        self.s.ingest("fixture", 0, 1, [event()])
        self.s.ingest("fixture", 1, 2, [event()])
        snap = self.s.snapshot(self.key())
        self.assertEqual(snap["revision"], 1)
        self.assertEqual(sum(snap["features"].values()), 1)

    def test_conflict_rolls_back_batch_and_cursor(self):
        self.s.ingest("fixture", 0, 1, [event()])
        changed = event()
        changed["kind"] = "pam_session_open"
        with self.assertRaises(ValueError):
            self.s.ingest("fixture", 1, 3, [event("d"), changed])
        self.assertEqual(self.s.db.execute(
            "SELECT COUNT(*) FROM events").fetchone()[0], 1)
        self.assertEqual(self.s.db.execute(
            "SELECT last_rowid FROM checkpoints").fetchone()[0], 1)

    def test_close_and_reopen_preserves_pending(self):
        self.s.ingest("fixture", 0, 1, [event()])
        key = self.key()
        self.s.close()
        self.s = Store(self.path)
        self.assertEqual(self.s.snapshot(key)["status"], "pending")

    def test_late_member_invalidates_old_revision(self):
        self.s.ingest("fixture", 0, 1, [event()])
        key = self.key()
        self.s.save_score(key, 1, "e"*64, 2.5)
        self.s.ingest("fixture", 1, 2, [event("d", 302)])
        snap = self.s.snapshot(key)
        self.assertEqual(snap["status"], "pending")
        self.assertEqual(snap["revision"], 2)
        with self.assertRaises(ValueError):
            self.s.save_score(key, 1, "e"*64, 2.5)
        self.assertEqual(self.s.db.execute(
            "SELECT COUNT(*) FROM scores").fetchone()[0], 1)

    def test_identity_and_window_separation(self):
        other = event("d")
        other["subject_ref"] = "f"*64
        self.s.ingest("fixture", 0, 3,
                      [event(), other, event("e", 600)])
        self.assertEqual(self.s.db.execute(
            "SELECT COUNT(*) FROM windows").fetchone()[0], 3)

    def test_invalid_scores_and_changed_score_rejected(self):
        self.s.ingest("fixture", 0, 1, [event()])
        key = self.key()
        for score in (True, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                self.s.save_score(key, 1, "e"*64, score)
        self.s.save_score(key, 1, "e"*64, 0)
        self.s.save_score(key, 1, "e"*64, 0)
        with self.assertRaises(ValueError):
            self.s.save_score(key, 1, "e"*64, 1)

if __name__ == "__main__":
    unittest.main(verbosity=2)
