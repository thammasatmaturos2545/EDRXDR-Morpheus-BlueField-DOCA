import copy,os,tempfile,unittest
from pathlib import Path
from stream_core import Stream,digest,FEATURES
from ordered_adapter import prepare_batch
from observer_bridge import SCHEMA
from poll_transaction import PollStream,seal_poll

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="synthetic-poll-",dir=Path(__file__).resolve().parent);self.path=str(Path(self.temp.name)/'synthetic.sqlite')
        self.config=dict(schema='dfp-normalized-poll-scope-offline-1',stream_partition_ref='a'*64,
            endpoint_ref='b'*64,cohort_refs=['c'*64],boot_ref='d'*64,initial_cursor_ref='e'*64,
            initial_query_start_utc='2026-11-10T00:00:00Z',lateness_seconds=30,maximum_polls=8,maximum_query_seconds=900)
        self.source=prepare_batch([],digest([]),'a'*64,'b'*64,['c'*64],0)['source_ref']
        self.open()
    def open(self):
        self.store=Stream(self.path,self.source,limits=dict(events=100,deliveries=100,outbox=10,pending=10))
        self.polls=PollStream(self.store,self.config)
    def tearDown(self):self.store.close();self.temp.cleanup()
    def row(self,ref='1'*64,time='2026-11-10T00:01:00Z',observed='2026-11-10T00:06:00Z',query='9'*64):
        return dict(schema_version=SCHEMA,journal_record_ref=ref,event_time_utc=time,poll_observed_at_utc=observed,
            query_snapshot_sha256=query,query_row=1,status='candidate_mapping_only_not_scored',
            reason='unverified_journal_format_identity_and_coverage',event_kind='ssh_auth_success',
            subject_role='candidate_account',subject_ref='c'*64,actor_ref=None,target_ref='c'*64,
            attempt_ref=None,source_ip_ref=None,model_scored=False,window_complete=False,
            source_coverage_accepted=False,training_eligible=False,
            identity_scope='bounded_journal_observation_candidate_not_legacy_event_uid')
    def poll(self,rows=None,**changes):
        rows=[self.row()] if rows is None else rows
        p=dict(schema='dfp-normalized-poll-offline-1',before_ref='e'*64,after_ref='f'*64 if rows else 'e'*64,
            boot_ref='d'*64,query_start_utc='2026-11-10T00:00:00Z',query_end_utc='2026-11-10T00:06:00Z',
            observed_at_utc='2026-11-10T00:06:00Z',acquisition_success=True,stderr_clean=True,truncated=False,
            query_snapshot_sha256='9'*64,rows=rows,projection_sha256=digest(rows))
        p.update(changes);return seal_poll(p)
    def test_one_poll_atomic_window_and_no_score(self):
        result=self.polls.apply(self.poll());self.assertEqual(result['polls'],1)
        self.assertEqual(result['durable_input_next_offset'],1);self.assertEqual(result['outbox_items'],1)
        item=self.store.pending()[0];self.assertIsNone(item['score']);self.assertFalse(item['window_complete'])
    def test_empty_success_receipt_no_fabricated_window(self):
        result=self.polls.apply(self.poll([]));self.assertEqual(result['polls'],1)
        self.assertEqual(result['outbox_items'],0);self.assertEqual(result['durable_input_next_offset'],0)
    def test_empty_replay(self):
        p=self.poll([]);self.polls.apply(p);self.assertTrue(self.polls.apply(p)['replayed'])
        self.assertEqual(self.polls.summary()['polls'],1)
    def test_reopen_exact_retry_no_inflation(self):
        p=self.poll();first=self.polls.apply(p);self.store.close();self.open()
        again=self.polls.apply(p);self.assertTrue(again['replayed'])
        for k in ('polls','outbox_items','durable_input_next_offset','durable_source_batches'):self.assertEqual(first[k],again[k])
    def test_injected_failure_rolls_back_everything(self):
        before=self.polls.summary()
        def crash():raise RuntimeError('synthetic crash')
        with self.assertRaises(RuntimeError):self.polls.apply(self.poll(),before_commit=crash)
        self.assertEqual(self.polls.summary(),before)
        self.assertEqual(self.db_head(),('e'*64,None,None))
        self.assertIsNone(self.store.db.execute('SELECT watermark FROM meta').fetchone()[0])
        self.store.close();self.open();self.assertEqual(self.polls.summary()['polls'],0)
        self.assertEqual(self.polls.apply(self.poll())['polls'],1)
    def db_head(self):return self.store.db.execute('SELECT cursor_ref,query_end,observed FROM poll_head').fetchone()
    def test_bad_acquisition_never_commits_empty_poll(self):
        for change in ({'stderr_clean':False},{'truncated':True},{'acquisition_success':False},{'acquisition_success':1}):
            with self.assertRaises(ValueError):self.polls.apply(self.poll([],**change))
        self.assertEqual(self.polls.summary()['polls'],0)
    def test_wrong_boot_or_cursor_rejected(self):
        for change in ({'boot_ref':'0'*64},{'before_ref':'0'*64}):
            with self.assertRaises(ValueError):self.polls.apply(self.poll(**change))
    def test_query_gap_does_not_close_window(self):
        self.polls.apply(self.poll([]))
        with self.assertRaises(ValueError):self.polls.apply(self.poll([],query_start_utc='2026-11-10T00:07:00Z',query_end_utc='2026-11-10T00:08:00Z',observed_at_utc='2026-11-10T00:08:00Z'))
        self.assertEqual(self.polls.summary()['polls'],1)
    def test_clock_or_query_end_regression(self):
        self.polls.apply(self.poll([]))
        with self.assertRaises(ValueError):self.polls.apply(self.poll([],query_end_utc='2026-11-10T00:05:00Z'))
        with self.assertRaises(ValueError):self.polls.apply(self.poll([],query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:06:00Z'))
    def test_empty_cannot_advance_cursor(self):
        with self.assertRaises(ValueError):self.polls.apply(self.poll([],after_ref='f'*64))
    def test_nonempty_cannot_reuse_cursor(self):
        with self.assertRaises(ValueError):self.polls.apply(self.poll(after_ref='e'*64))
    def test_late_event_retained_without_revising_window(self):
        self.polls.apply(self.poll());original=copy.deepcopy(self.store.pending())
        row=self.row(ref='2'*64,observed='2026-11-10T00:07:00Z')
        p=self.poll([row],before_ref='f'*64,after_ref='0'*64,query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:07:00Z')
        result=self.polls.apply(p);self.assertEqual(result['dispositions']['late_not_applied'],1)
        self.assertEqual(self.store.pending(),original)
    def test_delivery_duplicate_not_event_inflation(self):
        self.polls.apply(self.poll());row=self.row(observed='2026-11-10T00:07:00Z')
        p=self.poll([row],before_ref='f'*64,after_ref='0'*64,query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:07:00Z')
        result=self.polls.apply(p);self.assertEqual(result['durable_input_next_offset'],2)
        self.assertEqual(result['dispositions'],{'candidate':1})
    def test_conflicting_event_rolls_back_poll(self):
        self.polls.apply(self.poll());before=self.polls.summary();row=self.row(observed='2026-11-10T00:07:00Z')
        row['event_kind']='ssh_auth_failure'
        p=self.poll([row],before_ref='f'*64,after_ref='0'*64,query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:07:00Z')
        with self.assertRaises(ValueError):self.polls.apply(p)
        self.assertEqual(self.polls.summary(),before)
    def test_old_retry_does_not_rewind_head(self):
        old=self.poll();self.polls.apply(old)
        self.polls.apply(self.poll([],before_ref='f'*64,after_ref='f'*64,query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:07:00Z'))
        head=self.db_head();self.polls.apply(old);self.assertEqual(self.db_head(),head)
    def test_scope_change_rejected_on_reopen(self):
        altered=copy.deepcopy(self.config);altered['lateness_seconds']=60
        with self.assertRaises(ValueError):PollStream(self.store,altered)
    def test_poll_cap_rolls_back(self):
        for minute in range(6,14):
            stamp=f'2026-11-10T00:{minute:02d}:00Z'
            self.polls.apply(self.poll([],query_end_utc=stamp,observed_at_utc=stamp))
        with self.assertRaises(ValueError):self.polls.apply(self.poll([],query_end_utc='2026-11-10T00:14:00Z',observed_at_utc='2026-11-10T00:14:00Z'))
        self.assertEqual(self.polls.summary()['polls'],8)
    def test_in_memory_scope_change_rejected(self):
        self.polls.config['lateness_seconds']=0
        with self.assertRaises(ValueError):self.polls.apply(self.poll())
        self.assertEqual(self.polls.summary()['polls'],0)
    def test_unscored_preserved_not_benign(self):
        row=self.row();row.update(status='unscored',reason='unsupported_message_format',event_kind=None,subject_role=None,subject_ref=None,target_ref=None)
        result=self.polls.apply(self.poll([row]));self.assertEqual(result['dispositions'],{'unscored':1})
        self.assertEqual(result['outbox_items'],0)
    def test_raw_field_and_bad_projection_rejected(self):
        row=self.row();row['MESSAGE']='not accepted'
        with self.assertRaises(ValueError):self.polls.apply(self.poll([row]))
        p=self.poll();p['projection_sha256']='0'*64
        with self.assertRaises(ValueError):self.polls.apply(seal_poll({k:v for k,v in p.items() if k!='poll_ref'}))
    def test_query_snapshot_and_observation_bindings(self):
        row=self.row(query='8'*64)
        with self.assertRaises(ValueError):self.polls.apply(self.poll([row]))
        row=self.row(observed='2026-11-10T00:07:00Z')
        with self.assertRaises(ValueError):self.polls.apply(self.poll([row]))

    @unittest.skipUnless(os.name=='posix','Linux private-file integration')
    def test_private_wrapper_commit_and_reopen(self):
        from private_store import PrivateStore
        directory=Path(self.temp.name)/'private';directory.mkdir(mode=0o700)
        options=dict(limits=dict(events=100,deliveries=100,outbox=10,pending=10),
            max_state_bytes=2*1024*1024,min_free_bytes=0)
        with_private=PrivateStore(str(directory),self.source,**options)
        try:
            poller=PollStream(with_private.store,self.config)
            poller.apply(self.poll());with_private.verify_identity()
        finally:with_private.close()
        with_private=PrivateStore(str(directory),self.source,**options)
        try:
            poller=PollStream(with_private.store,self.config)
            self.assertTrue(poller.apply(self.poll())['replayed'])
            self.assertEqual(poller.summary()['outbox_items'],1)
        finally:with_private.close()

if __name__=='__main__':unittest.main(verbosity=2)
