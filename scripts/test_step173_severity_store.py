from pathlib import Path
import hashlib
import json
import os
import tempfile
import unittest
from step173_severity_store import Store, MODEL

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.path = self.root/"state.sqlite"
        self.store = Store(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def row(self, letter, score=0.1):
        return {
            "event_uid": letter*64,
            "model_name": MODEL,
            "processing_mode": "new_event_shadow",
            "high_severity_score": score,
            "threshold": 0.5,
            "predicted_label": "high_severity" if score >= 0.5 else "low_severity",
            "production_ready": False,
            "automated_response_allowed": False,
            "source_topic": "wazuh-alerts",
            "source_partition": 0,
            "source_offset": int(letter, 16),
            "input_topic": "morpheus-input",
            "input_partition": 0,
            "input_offset": int(letter, 16),
        }

    def evidence(self, name, rows):
        p = self.root/name
        p.write_text(json.dumps({
            "source": "verified_new_event_severity_shadow",
            "processing_mode": "new_event_shadow",
            "scores": rows,
        }))
        p.chmod(0o600)
        return p, hashlib.sha256(p.read_bytes()).hexdigest()

    def snapshot(self):
        return tuple(
            self.store.db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]
            for table in ("sources", "scores", "evidence_files")
        )

    def test_replay_and_reopen(self):
        p, pin = self.evidence("first.json", [self.row("a")])
        self.assertEqual(self.store.ingest_shadow(p, pin)["inserted"], 1)
        self.assertEqual(self.store.ingest_shadow(p, pin)["inserted"], 0)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.snapshot(), (1, 1, 1))

    def test_conflict_rolls_back_entire_batch(self):
        p, pin = self.evidence("first.json", [self.row("a")])
        self.store.ingest_shadow(p, pin)
        before = self.snapshot()
        p, pin = self.evidence("conflict.json", [
            self.row("b"), self.row("a", 0.9)
        ])
        with self.assertRaises(ValueError):
            self.store.ingest_shadow(p, pin)
        self.assertEqual(self.snapshot(), before)

    def test_tampered_evidence_rejected(self):
        p, pin = self.evidence("changed.json", [self.row("a")])
        p.write_text("{}")
        with self.assertRaises(ValueError):
            self.store.ingest_shadow(p, pin)
        self.assertEqual(self.snapshot(), (0, 0, 0))

    def test_duplicate_in_batch_rejected(self):
        p, pin = self.evidence("duplicate.json", [
            self.row("a"), self.row("a")
        ])
        with self.assertRaises(ValueError):
            self.store.ingest_shadow(p, pin)
        self.assertEqual(self.snapshot(), (0, 0, 0))

    def test_invalid_transport_rejected(self):
        row = self.row("a")
        row["input_offset"] = -1
        p, pin = self.evidence("invalid.json", [row])
        with self.assertRaises(ValueError):
            self.store.ingest_shadow(p, pin)
        self.assertEqual(self.snapshot(), (0, 0, 0))

if __name__ == "__main__":
    os.umask(0o077)
    unittest.main(verbosity=2)
