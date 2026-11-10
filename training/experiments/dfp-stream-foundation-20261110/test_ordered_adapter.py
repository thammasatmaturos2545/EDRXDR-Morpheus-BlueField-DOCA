import copy
import tempfile
import unittest
from pathlib import Path
from observer_bridge import bridge
from ordered_adapter import prepare_batch, apply_batch
from stream_core import Stream, digest
from test_observer_bridge import projection


def batch(rows, start=0, **kwargs):
    args=dict(stream_partition_ref='c'*64,endpoint_ref='a'*64,cohort_refs=['b'*64])
    args.update(kwargs)
    return prepare_batch(rows,digest(rows),start_offset=start,**args)


class OrderedTests(unittest.TestCase):
    def setUp(self):
        self.first=batch([projection()])
        self.store=Stream(':memory:',self.first['source_ref'])

    def tearDown(self):self.store.close()

    def test_different_snapshots_one_stream_atomic_provenance(self):
        second=batch([projection(journal_record_ref='3'*64,query_snapshot_sha256='4'*64)],1)
        self.assertEqual(self.first['source_ref'],second['source_ref'])
        self.assertNotEqual(self.first['projection_sha256'],second['projection_sha256'])
        apply_batch(self.store,self.first);apply_batch(self.store,second)
        self.assertEqual(self.store.summary()['durable_provenance_rows'],2)
        self.assertEqual(self.store.summary()['durable_input_next_offset'],2)

    def test_retry_same_proof_idempotent(self):
        apply_batch(self.store,self.first);apply_batch(self.store,self.first)
        self.assertEqual(self.store.summary()['durable_provenance_rows'],1)

    def test_changed_retry_proof_rejected(self):
        apply_batch(self.store,self.first)
        changed=copy.deepcopy(self.first)
        changed['private_evidence'][0]['query_row']=2
        with self.assertRaises(ValueError):apply_batch(self.store,changed)
        self.assertEqual(self.store.summary()['durable_provenance_rows'],1)

    def test_proof_failure_rolls_back_events_and_checkpoint(self):
        self.store.db.execute("CREATE TRIGGER synthetic_failure BEFORE INSERT ON provenance BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        self.store.db.commit()
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):apply_batch(self.store,self.first)
        summary=self.store.summary()
        self.assertEqual(summary['durable_input_next_offset'],0)
        self.assertEqual(summary['durable_provenance_rows'],0)
        self.assertEqual(summary['dispositions'],{})

    def test_missing_or_foreign_evidence_rejected(self):
        for mutate in ('missing','foreign','raw'):
            changed=copy.deepcopy(self.first)
            if mutate=='missing':changed['private_evidence']=[]
            elif mutate=='foreign':changed['private_evidence'][0]['event_ref']='f'*64
            else:changed['private_evidence'][0]['full_log']='PRIVATE'
            with self.assertRaises(ValueError):apply_batch(self.store,changed)
        self.assertEqual(self.store.summary()['durable_input_next_offset'],0)

    def test_source_scope_change_rejected(self):
        for changes in ({'endpoint_ref':'d'*64},{'stream_partition_ref':'e'*64},{'cohort_refs':['d'*64]}):
            with self.assertRaises(ValueError):apply_batch(self.store,batch([projection()],**changes))

    def test_no_gaps_or_backwards_offset(self):
        with self.assertRaises(ValueError):apply_batch(self.store,batch([projection()],1))
        with self.assertRaises(ValueError):batch([projection()],True)
        with self.assertRaises(ValueError):batch([projection()],-1)

    def test_legacy_record_cannot_gain_provenance_on_retry(self):
        self.store.ingest(self.first['records'])
        with self.assertRaises(ValueError):apply_batch(self.store,self.first)

    def test_restart_continues_and_preserves_unscored_reason(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            path=str(Path(tmp)/'ordered.sqlite');s=Stream(path,self.first['source_ref'])
            apply_batch(s,self.first);s.close()
            s=Stream(path,self.first['source_ref'])
            try:
                apply_batch(s,self.first)
                row=projection(journal_record_ref='5'*64,status='unscored',reason='unsupported_message_format',
                               event_kind=None,subject_role=None,subject_ref=None,target_ref=None)
                apply_batch(s,batch([row],1))
                self.assertEqual(s.summary()['durable_provenance_rows'],2)
                self.assertEqual(s.summary()['dispositions'],{'candidate':1,'unscored':1})
                self.assertIn('unsupported_message_format',s.db.execute('SELECT payload FROM provenance WHERE offset=1').fetchone()[0])
            finally:s.close()


if __name__=='__main__':unittest.main(verbosity=2)
