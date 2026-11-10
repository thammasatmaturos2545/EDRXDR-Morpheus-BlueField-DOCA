import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from stream_core import Stream, canonical, FEATURES


def record(offset=0, **changes):
    r = dict(offset=offset, event_ref=hashlib.sha256(str(offset).encode()).hexdigest(),
             endpoint_ref='a'*64, subject_ref='b'*64,
             event_time_utc='2026-11-10T00:01:00+00:00', event_kind='ssh_auth_success', status='candidate')
    r.update(changes)
    return r


class Tests(unittest.TestCase):
    def setUp(self):
        self.s = Stream(':memory:', 'c'*64)

    def tearDown(self):
        self.s.close()

    def test_exact_transport_retry(self):
        self.s.ingest([record()]); self.s.ingest([record()])
        self.assertEqual(self.s.summary()['durable_input_next_offset'], 1)
        self.assertEqual(self.s.summary()['dispositions'], {'candidate': 1})

    def test_conflicting_retry_rolls_back_whole_batch(self):
        self.s.ingest([record()])
        with self.assertRaises(ValueError):
            self.s.ingest([record(1), record(event_kind='ssh_auth_failure')])
        self.assertEqual(self.s.summary()['durable_input_next_offset'], 1)

    def test_gap_rejected_and_not_checkpointed(self):
        with self.assertRaises(ValueError): self.s.ingest([record(1)])
        self.assertEqual(self.s.summary()['durable_input_next_offset'], 0)

    def test_same_event_different_delivery_not_inflated(self):
        self.s.ingest([record(), record(1, event_ref=record()['event_ref'])])
        self.s.close_windows('2026-11-10T00:05:00Z')
        self.assertEqual(self.s.pending()[0]['features']['ssh_auth_success'], 1)

    def test_conflicting_event_new_offset_rejected(self):
        self.s.ingest([record()])
        with self.assertRaises(ValueError):
            self.s.ingest([record(1, event_ref=record()['event_ref'], event_kind='sudo_invocation')])
        self.assertEqual(self.s.summary()['durable_input_next_offset'], 1)

    def test_no_empty_windows_and_safety_flags(self):
        self.s.close_windows('2026-11-10T00:05:00Z')
        self.assertEqual(self.s.pending(), [])
        self.s.ingest([record(event_time_utc='2026-11-10T00:06:00Z')])
        self.s.close_windows('2026-11-10T00:10:00Z')
        row=self.s.pending()[0]
        self.assertEqual(row['feature_order'], list(FEATURES))
        self.assertFalse(row['window_complete']); self.assertIsNone(row['score'])
        self.assertFalse(row['source_coverage_accepted']); self.assertFalse(row['automated_response_allowed'])

    def test_late_record_preserved_without_revision(self):
        self.s.ingest([record()]); self.s.close_windows('2026-11-10T00:05:00Z')
        before=canonical(self.s.pending())
        self.s.ingest([record(1)]); self.s.close_windows('2026-11-10T00:10:00Z')
        self.assertEqual(canonical(self.s.pending()), before)
        self.assertEqual(self.s.summary()['dispositions']['late_not_applied'], 1)

    def test_unscored_is_not_assigned_to_account(self):
        self.s.ingest([record(status='unscored', event_kind=None, subject_ref=None)])
        self.s.close_windows('2026-11-10T00:05:00Z')
        self.assertEqual(self.s.pending(), [])
        self.assertEqual(self.s.summary()['dispositions'], {'unscored': 1})

    def test_foreign_fields_no_partial_commit(self):
        with self.assertRaises(ValueError): self.s.ingest([record(),record(1, full_log='PRIVATE')])
        self.assertEqual(self.s.summary()['durable_input_next_offset'], 0)

    def test_account_and_endpoint_separation(self):
        self.s.ingest([record(),record(1,subject_ref='d'*64),record(2,endpoint_ref='e'*64)])
        self.s.close_windows('2026-11-10T00:05:00Z')
        self.assertEqual(len(self.s.pending()),3)

    def test_watermark_cannot_go_backwards(self):
        self.s.close_windows('2026-11-10T00:10:00Z')
        with self.assertRaises(ValueError): self.s.close_windows('2026-11-10T00:05:00Z')

    def test_naive_time_and_bool_offset_rejected(self):
        for row in (record(event_time_utc='2026-11-10T00:01:00'),record(offset=True)):
            with self.assertRaises(ValueError): self.s.ingest([row])

    def test_readback_mismatch_not_acknowledged(self):
        self.s.ingest([record()]);self.s.close_windows('2026-11-10T00:05:00Z')
        row=self.s.pending()[0]
        with self.assertRaises(ValueError): self.s.acknowledge(row['observation_id'],'f'*64)
        self.assertEqual(len(self.s.pending()),1)
        proof=hashlib.sha256(canonical(row)).hexdigest()
        self.s.acknowledge(row['observation_id'],proof)
        self.s.acknowledge(row['observation_id'],proof)
        self.assertEqual(self.s.pending(),[])

    def test_restart_after_delivery_before_local_ack(self):
        # An idempotent synthetic sink stores exact content; replay after restart
        # verifies readback, rather than interpreting a timeout as successful ack.
        fixture=Path(__file__).parent/'synthetic-test-artifacts'
        fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            path=str(Path(tmp)/'test.sqlite')
            s=Stream(path,'c'*64);s.ingest([record()]);s.close_windows('2026-11-10T00:05:00Z')
            item=s.pending()[0]; sink={item['observation_id']:canonical(item)};s.close()
            s=Stream(path,'c'*64)
            try:
                retry=s.pending()[0]
                self.assertEqual(sink[retry['observation_id']],canonical(retry))
                s.acknowledge(retry['observation_id'],hashlib.sha256(sink[retry['observation_id']]).hexdigest())
                self.assertEqual(s.pending(),[])
                self.assertEqual(s.summary()['durable_input_next_offset'],1)
            finally:s.close()


if __name__=='__main__': unittest.main(verbosity=2)
