import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path
from ordered_adapter import apply_batch, attach_source_position
from stream_core import Stream
from test_ordered_adapter import batch
from test_observer_bridge import projection


def positioned(start=0, before='a'*64, after='b'*64, **changes):
    return attach_source_position(batch([projection(journal_record_ref=f'{start+1:064x}', **changes)], start), before, after)


class SourcePositionTests(unittest.TestCase):
    def setUp(self):
        self.first=positioned()
        self.s=Stream(':memory:',self.first['source_ref'])

    def tearDown(self):self.s.close()

    def test_cursor_event_evidence_checkpoint_advance_together(self):
        apply_batch(self.s,self.first)
        summary=self.s.summary()
        self.assertEqual(summary['durable_source_batches'],1)
        self.assertEqual(summary['durable_provenance_rows'],1)
        self.assertTrue(summary['source_position_tracked'])
        self.assertEqual(self.s.db.execute('SELECT cursor_ref,next_offset FROM source_position').fetchone(),('b'*64,1))

    def test_older_exact_retry_does_not_rewind_cursor(self):
        apply_batch(self.s,self.first)
        apply_batch(self.s,positioned(1,before='b'*64,after='c'*64))
        apply_batch(self.s,self.first)
        self.assertEqual(self.s.db.execute('SELECT cursor_ref,next_offset FROM source_position').fetchone(),('c'*64,2))
        self.assertEqual(self.s.summary()['durable_source_batches'],2)

    def test_cursor_jump_rejected_without_checkpoint_move(self):
        apply_batch(self.s,self.first)
        with self.assertRaises(ValueError):apply_batch(self.s,positioned(1,before='f'*64,after='c'*64))
        self.assertEqual(self.s.summary()['durable_input_next_offset'],1)

    def test_changed_history_rejected(self):
        apply_batch(self.s,self.first)
        altered=copy.deepcopy(self.first);altered['source_position']['after_ref']='e'*64
        with self.assertRaises(ValueError):apply_batch(self.s,altered)

    def test_source_history_write_failure_rolls_back_all(self):
        self.s.db.execute("CREATE TRIGGER fail_history BEFORE INSERT ON source_batches BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        self.s.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):apply_batch(self.s,self.first)
        self.assertEqual(self.s.summary()['durable_input_next_offset'],0)
        self.assertEqual(self.s.summary()['durable_provenance_rows'],0)
        self.assertEqual(self.s.summary()['dispositions'],{})
        self.assertFalse(self.s.summary()['source_position_tracked'])

    def test_cursor_downgrade_bypass_rejected(self):
        apply_batch(self.s,self.first)
        with self.assertRaises(ValueError):apply_batch(self.s,batch([projection(journal_record_ref='9'*64)],1))

    def test_existing_untracked_data_not_promoted(self):
        apply_batch(self.s,batch([projection()]))
        with self.assertRaises(ValueError):apply_batch(self.s,positioned(1,before='b'*64,after='c'*64))

    def test_empty_poll_does_not_fabricate_cursor_progress(self):
        with self.assertRaises(ValueError):attach_source_position(batch([]),'a'*64,'b'*64)

    def test_same_cursor_and_raw_cursor_rejected(self):
        for before,after in [('a'*64,'a'*64),('s=RAW_CURSOR','b'*64)]:
            with self.assertRaises(ValueError):attach_source_position(batch([projection()]),before,after)

    def test_position_without_provenance_rejected(self):
        with self.assertRaises(ValueError):self.s.ingest(self.first['records'],source_position=self.first['source_position'])

    def test_restart_recovers_latest_position(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            path=str(Path(tmp)/'position.sqlite');s=Stream(path,self.first['source_ref'])
            apply_batch(s,self.first);s.close()
            s=Stream(path,self.first['source_ref'])
            try:
                apply_batch(s,self.first)
                apply_batch(s,positioned(1,before='b'*64,after='c'*64))
                self.assertEqual(s.db.execute('SELECT next_offset FROM source_position').fetchone()[0],2)
            finally:s.close()


if __name__=='__main__':unittest.main(verbosity=2)
