import ast,copy,json,unittest
from pathlib import Path
from acquisition_boundary import build_query,validate_query,validate_capture,micros
from journal_exec import command,JOURNAL_AS,COLLECTOR_SOFT_AS

class Tests(unittest.TestCase):
    def setUp(self):self.boot='1'*32;self.q=build_query('2026-11-10T00:00:00Z','2026-11-10T00:05:00Z',self.boot)
    def raw(self,stamp,**changes):
        d={'__REALTIME_TIMESTAMP':str(stamp),'_BOOT_ID':self.boot,'__CURSOR':'synthetic','MESSAGE':'synthetic'}
        d.update(changes);return json.dumps(d).encode()+b'\n'
    def test_exact_upper_microsecond_argument(self):
        args=self.q['args'];self.assertEqual(args[args.index('--until')+1],'2026-11-10 00:04:59.999999 UTC')
        self.assertEqual(args[args.index('--since')+1],'2026-11-10 00:00:00.000000 UTC')
    def test_adjacent_windows_no_loss_or_double_assignment(self):
        q2=build_query(self.q['end_utc'],'2026-11-10T00:10:00Z',self.boot)
        last=self.q['end_exclusive_us']-1;boundary=self.q['end_exclusive_us']
        validate_capture(self.q,self.raw(last));validate_capture(q2,self.raw(boundary))
        with self.assertRaises(ValueError):validate_capture(self.q,self.raw(boundary))
        with self.assertRaises(ValueError):validate_capture(q2,self.raw(last))
    def test_one_microsecond_interval(self):
        q=build_query('2026-11-10T00:00:00.000001Z','2026-11-10T00:00:00.000002Z',self.boot)
        validate_capture(q,self.raw(q['start_us']))
        self.assertEqual(q['args'][q['args'].index('--until')+1],'2026-11-10 00:00:00.000001 UTC')
    def test_day_month_and_year_rollover(self):
        for start,end,wanted in [('2026-11-30T23:59:00Z','2026-12-01T00:00:00Z','2026-11-30 23:59:59.999999 UTC'),
            ('2026-12-31T23:59:00Z','2027-01-01T00:00:00Z','2026-12-31 23:59:59.999999 UTC')]:
            q=build_query(start,end,self.boot);self.assertEqual(q['args'][q['args'].index('--until')+1],wanted)
    def test_equivalent_utc_formats(self):
        self.assertEqual(build_query('2026-11-10T00:00:00+00:00','2026-11-10T00:05:00.000000Z',self.boot),self.q)
    def test_bad_time_and_boot(self):
        for value in ('2026-11-10T00:00:00','2026-11-10T00:00:00+07:00','2026-11-10T00:00:00.0000001Z','2026-11-10T00:00:60Z'):
            with self.assertRaises(ValueError):micros(value)
        with self.assertRaises(ValueError):build_query('2026-11-10T00:00:00Z','2026-11-10T00:05:00Z','bad')
    def test_zero_reverse_and_excessive_interval(self):
        for end in ('2026-11-10T00:00:00Z','2026-11-09T23:59:59Z','2026-11-10T01:00:00.000001Z'):
            with self.assertRaises(ValueError):build_query('2026-11-10T00:00:00Z',end,self.boot)
    def test_tampered_query_rejected(self):
        for key,value in [('maximum_accepted_rows',2000),('source_coverage_accepted',True),('actual_acquisition_performed',True)]:
            q=copy.deepcopy(self.q);q[key]=value
            with self.assertRaises(ValueError):validate_query(q)
        q=copy.deepcopy(self.q);q['args'].append('--follow')
        with self.assertRaises(ValueError):validate_query(q)
        q=copy.deepcopy(self.q);q['start_us']=float(q['start_us'])
        with self.assertRaises(ValueError):validate_query(q)
    def test_existing_readonly_command_and_resource_limits(self):
        self.assertEqual(command(self.q['args']),self.q['args'])
        self.assertEqual(JOURNAL_AS,2*1024**3);self.assertEqual(COLLECTOR_SOFT_AS,512*1024**2)
        self.assertNotIn('--system',self.q['args']);self.assertNotIn('--after-cursor',self.q['args'])
    def test_empty_is_boundary_valid_not_acquisition_proof(self):
        r=validate_capture(self.q,b'');self.assertEqual(r['returned_rows'],0)
        self.assertFalse(r['acquisition_success_independently_verified']);self.assertFalse(r['source_coverage_accepted'])
    def test_row_cap_and_wrong_boot(self):
        row=self.raw(self.q['start_us'])
        with self.assertRaises(ValueError):validate_capture(self.q,row*1001)
        with self.assertRaises(ValueError):validate_capture(self.q,self.raw(self.q['start_us'],_BOOT_ID='2'*32))
    def test_unknown_field_duplicate_key_and_nonfinite(self):
        row=self.raw(self.q['start_us'])
        for raw in (self.raw(self.q['start_us'],UNREVIEWED=1),row.replace(b'{',b'{"MESSAGE":"duplicate",',1),row.replace(b'"synthetic"',b'NaN',1)):
            with self.assertRaises(ValueError):validate_capture(self.q,raw)
    def test_timestamp_shape_and_outside_range(self):
        for value in (self.q['start_us']-1,self.q['end_exclusive_us'],True,'1.0','-1','9'*30):
            with self.assertRaises(ValueError):validate_capture(self.q,self.raw(value))
    def test_valid_raw_unchanged(self):
        raw=self.raw(self.q['start_us']);before=bytes(raw)
        self.assertTrue(validate_capture(self.q,raw)['half_open_timestamps_valid']);self.assertEqual(raw,before)
    def test_no_execution_or_private_file_access(self):
        tree=ast.parse(Path(__file__).with_name('acquisition_boundary.py').read_text())
        forbidden={'subprocess','socket','torch','requests','kafka','sqlite3','os','pathlib'}
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):self.assertFalse({a.name for a in node.names}&forbidden)
            if isinstance(node,ast.ImportFrom):self.assertNotIn(node.module,forbidden)

class RawBoundaryIntegration(unittest.TestCase):
    def test_adjacent_queries_flow_to_pinned_raw_adapter(self):
        import test_raw_poll_adapter as fixtures
        f=fixtures.Tests();f.setUp()
        try:
            left=build_query('2026-11-10T00:00:00Z','2026-11-10T00:05:00Z',f.boot)
            right=build_query(left['end_utc'],'2026-11-10T00:10:00Z',f.boot)
            a=f.item(cursor='last-left');a['__REALTIME_TIMESTAMP']=str(left['end_exclusive_us']-1)
            b=f.item(cursor='first-right');b['__REALTIME_TIMESTAMP']=str(right['start_us'])
            for query,item in ((left,a),(right,b)):
                raw=f.raw(item);validate_capture(query,raw)
                f.apply(raw,query_start_utc=query['start_utc'],query_end_utc=query['end_utc'],observed_at_utc=query['end_utc'])
            summary=f.adapter.summary()
            self.assertEqual(summary['raw_source_identities'],2)
            self.assertEqual(summary['raw_poll_receipts'],2)
            self.assertEqual(summary['dispositions'],{'candidate':2})
            self.assertEqual(summary['outbox_items'],1)
            self.assertIsNone(f.stream.pending()[0]['score'])
        finally:f.tearDown()

if __name__=='__main__':unittest.main(verbosity=2)
