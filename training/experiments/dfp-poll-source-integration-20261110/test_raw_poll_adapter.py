import copy,json,os,sqlite3,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from store import Store,mac
from journal_core import token
from stream_core import Stream,digest
from ordered_adapter import prepare_batch
from poll_transaction import PollStream
from raw_poll_adapter import RawPollAdapter,ENDPOINT_NAMESPACE,ACCOUNT_NAMESPACE

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='synthetic-raw-',dir=Path(__file__).resolve().parent)
        self.key=b'K'*32;self.boot='1'*32;self.user='synthetic_user'
        self.endpoint=token(self.key,'endpoint',ENDPOINT_NAMESPACE)
        self.subject=token(self.key,'account',self.endpoint,ACCOUNT_NAMESPACE,self.user)
        self.config=dict(schema='dfp-normalized-poll-scope-offline-1',stream_partition_ref='a'*64,endpoint_ref=self.endpoint,
            cohort_refs=[self.subject],boot_ref=mac(self.key,'raw_poll_boot',self.boot),initial_cursor_ref='e'*64,
            initial_query_start_utc='2026-11-10T00:00:00Z',lateness_seconds=30,maximum_polls=8,maximum_query_seconds=900)
        self.source=prepare_batch([],digest([]),'a'*64,self.endpoint,[self.subject],0)['source_ref']
        self.path=str(Path(self.tmp.name)/'synthetic.sqlite');self.open()
    def open(self):
        self.stream=Stream(self.path,self.source,limits=dict(events=2000,deliveries=3000,outbox=20,pending=20))
        self.poller=PollStream(self.stream,self.config);self.adapter=RawPollAdapter(self.poller)
    def tearDown(self):self.stream.close();self.tmp.cleanup()
    def item(self,cursor='s=synthetic-cursor',message=None,program='sshd',second=60,**changes):
        epoch=int(datetime(2026,11,10,tzinfo=timezone.utc).timestamp())+second
        d={'__CURSOR':cursor,'_BOOT_ID':self.boot,'__REALTIME_TIMESTAMP':str(epoch*1000000),
           '_COMM':program,'MESSAGE':message if message is not None else 'Accepted password for synthetic_user from 192.0.2.10 port 33333 ssh2'}
        d.update(changes);return d
    def raw(self,*items):return b''.join(json.dumps(x,separators=(',',':')).encode()+b'\n' for x in items)
    def apply(self,raw,**changes):
        kw=dict(key=self.key,query_start_utc='2026-11-10T00:00:00Z',query_end_utc='2026-11-10T00:06:00Z',
            observed_at_utc='2026-11-10T00:06:00Z',expected_boot=self.boot,
            acquisition=dict(success=True,stderr_clean=True,truncated=False))
        kw.update(changes);return self.adapter.apply(raw,**kw)
    def test_old_corrected_store_projection_parity(self):
        items=[self.item(),self.item(cursor='sudo1',program='sudo',message='synthetic_user : TTY=pts/1 ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/true',second=90),
            self.item(cursor='pam1',message='pam_unix(sshd:session): session opened for user synthetic_user(uid=1000) by (uid=0)',second=100),
            self.item(cursor='unsupported',message='Synthetic unsupported message',second=110),
            self.item(cursor='foreign',message='Accepted password for synthetic_other from 192.0.2.10 port 33333 ssh2',second=120)]
        raw=self.raw(*items);self.apply(raw)
        old=Store(':memory:')
        try:
            start=datetime(2026,11,10,tzinfo=timezone.utc);end=datetime(2026,11,10,0,6,tzinfo=timezone.utc)
            old.apply(raw,self.key,{self.subject},start,end,{'observed_at_utc':end.isoformat()})
            expected={ref:json.loads(text) for ref,text in old.db.execute('SELECT identity,projection FROM records')}
            got={}
            for text, in self.stream.db.execute('SELECT payload FROM poll_receipt'):
                for row in json.loads(text)['rows']:got[row['journal_record_ref']]=row
            self.assertEqual(got,expected)
        finally:old.close()
    def test_raw_same_cursor_identity_matches_original(self):
        self.apply(self.raw(self.item()))
        self.assertEqual(self.stream.db.execute('SELECT event_ref FROM raw_identity').fetchone()[0],mac(self.key,'journal_record',self.boot,'s=synthetic-cursor'))
    def test_exact_retry_after_reopen(self):
        raw=self.raw(self.item());first=self.apply(raw);self.stream.close();self.open()
        self.assertTrue(self.apply(raw)['replayed']);self.assertEqual(self.adapter.summary()['raw_poll_receipts'],1)
        self.assertEqual(first['new_unique_rows'],1)
    def test_repeated_cumulative_query_does_not_inflate_events(self):
        raw=self.raw(self.item());self.apply(raw)
        result=self.apply(raw,query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:07:00Z')
        self.assertEqual(result['previously_seen_unique_rows'],1)
        self.assertEqual(self.adapter.summary()['dispositions'],{'candidate':1})
        self.assertEqual(self.adapter.summary()['raw_poll_receipts'],2)
    def test_repeated_occurrences_accounted(self):
        result=self.apply(self.raw(self.item(),self.item()))
        self.assertEqual(result['returned_rows'],2);self.assertEqual(result['unique_rows_in_poll'],1)
        self.assertEqual(result['repeated_occurrences_in_poll'],1)
        receipt=json.loads(self.stream.db.execute('SELECT payload FROM raw_poll_receipt').fetchone()[0])
        self.assertEqual(len(receipt['occurrences']),2)
    def test_conflicting_same_cursor_across_polls_stops(self):
        self.apply(self.raw(self.item()));before=self.adapter.summary()
        with self.assertRaises(ValueError):self.apply(self.raw(self.item(message='Changed raw payload')),
            query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:07:00Z')
        self.assertEqual(self.adapter.summary(),before)
    def test_conflicting_duplicate_in_same_poll_stops(self):
        with self.assertRaises(ValueError):self.apply(self.raw(self.item(),self.item(message='changed')))
        self.assertEqual(self.adapter.summary()['raw_source_identities'],0)
    def test_unknown_field_and_duplicate_json_key(self):
        with self.assertRaises(ValueError):self.apply(self.raw(self.item(UNREVIEWED='field')))
        raw=self.raw(self.item()).replace(b'{',b'{"_COMM":"sshd",',1)
        with self.assertRaises(ValueError):self.apply(raw)
    def test_stderr_truncation_failure_never_empty_success(self):
        for fields in ({'success':False},{'stderr_clean':False},{'truncated':True},{'success':1}):
            acquisition=dict(success=True,stderr_clean=True,truncated=False);acquisition.update(fields)
            with self.assertRaises(ValueError):self.apply(b'',acquisition=acquisition)
        self.assertEqual(self.adapter.summary()['raw_poll_receipts'],0)
    def test_clean_empty_has_receipt_and_no_score(self):
        result=self.apply(b'');self.assertEqual(result['returned_rows'],0)
        self.assertEqual(self.adapter.summary()['outbox_items'],0);self.assertEqual(self.adapter.summary()['raw_poll_receipts'],1)
    def test_upper_boundary_rejected_without_discard(self):
        with self.assertRaises(ValueError):self.apply(self.raw(self.item(second=360)))
        self.assertEqual(self.adapter.summary()['raw_poll_receipts'],0)
    def test_wrong_boot_or_key_rejected(self):
        with self.assertRaises(ValueError):self.apply(self.raw(self.item(_BOOT_ID='2'*32)))
        with self.assertRaises(ValueError):self.apply(b'',key=b'Z'*32)
    def test_row_cap_no_partial_commit(self):
        with self.assertRaises(ValueError):self.apply(self.raw(*[self.item(cursor=f'c{i}') for i in range(1001)]))
        self.assertEqual(self.adapter.summary()['raw_source_identities'],0)
    def test_raw_messages_and_cursors_not_persisted(self):
        self.apply(self.raw(self.item()));self.stream.close()
        data=Path(self.path).read_bytes()
        for value in (b'192.0.2.10',b'synthetic_user',b'Accepted password',b's=synthetic-cursor'):self.assertNotIn(value,data)
        self.open()
    def test_failure_after_poll_rolls_back_fingerprint_and_window(self):
        def crash():raise RuntimeError('synthetic')
        before=self.adapter.summary()
        with self.assertRaises(RuntimeError):self.apply(self.raw(self.item()),before_commit=crash)
        self.assertEqual(self.adapter.summary(),before)
        self.stream.close();self.open();self.assertEqual(self.adapter.summary(),before)
        self.assertEqual(self.apply(self.raw(self.item()))['new_unique_rows'],1)
    def test_invalid_user_attempt_never_account_feature(self):
        result=self.apply(self.raw(self.item(message='Invalid user synthetic_attempt from 192.0.2.10 port 33333')))
        self.assertEqual(result['returned_rows'],1);self.assertEqual(self.adapter.summary()['dispositions'],{'unscored':1})
        self.assertEqual(self.adapter.summary()['outbox_items'],0)
    def test_changed_unknown_record_still_conflicts(self):
        self.apply(self.raw(self.item(message='Unsupported A')))
        with self.assertRaises(ValueError):self.apply(self.raw(self.item(message='Unsupported B')),
            query_end_utc='2026-11-10T00:07:00Z',observed_at_utc='2026-11-10T00:07:00Z')
    def test_empty_does_not_hide_nonempty_unsupported(self):
        result=self.apply(self.raw(self.item(message='Unsupported format')))
        self.assertEqual(result['returned_rows'],1);self.assertEqual(result['unscored_rows'],1)
        self.assertEqual(self.adapter.summary()['raw_source_identities'],1)
    def test_nonfinite_and_bad_cursor_rejected(self):
        with self.assertRaises(ValueError):self.apply(self.raw(self.item()).replace(b'"sshd"',b'NaN'))
        with self.assertRaises(ValueError):self.apply(self.raw(self.item(__CURSOR='bad\ncursor')))
    def test_no_live_execution_imports(self):
        import ast
        tree=ast.parse(Path(__file__).with_name('raw_poll_adapter.py').read_text())
        imports=[n for n in ast.walk(tree) if isinstance(n,(ast.Import,ast.ImportFrom))]
        for n in imports:
            names=[n.module] if isinstance(n,ast.ImportFrom) else [x.name for x in n.names]
            self.assertFalse(set(names)&{'subprocess','socket','torch','requests','kafka'})

if __name__=='__main__':unittest.main(verbosity=2)
