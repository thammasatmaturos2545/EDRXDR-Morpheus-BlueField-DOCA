import copy,math,unittest
from datetime import timedelta
from passive_source_contract import schedule,stamp,guard,query_due
from passive_source_loop import drive

class Tests(unittest.TestCase):
    def setUp(self):self.p=schedule('2026-11-10T10:00:01+00:00')
    def time(self,seconds):return (stamp(self.p['created_at_utc'])+timedelta(seconds=seconds)).isoformat()
    def test_four_future_slots_with_tail(self):
        left,right=map(stamp,(self.p['start_utc'],self.p['end_utc']))
        self.assertEqual((right-left).total_seconds(),1200)
        self.assertGreater(left,stamp(self.p['created_at_utc'])+timedelta(seconds=15))
        self.assertEqual((stamp(self.p['final_query_end_utc'])-right).total_seconds(),35)
    def test_no_query_before_first_poll(self):
        self.assertIsNone(query_due(self.p,self.p['start_utc']))
    def test_first_and_final_queries_are_cumulative(self):
        first=(stamp(self.p['start_utc'])+timedelta(seconds=30)).isoformat()
        self.assertEqual(query_due(self.p,first),(self.p['start_utc'],first))
        final=self.p['final_query_end_utc']
        self.assertEqual(query_due(self.p,final,first),(self.p['start_utc'],final))
        self.assertIsNone(query_due(self.p,final,final))
    def test_poll_spacing(self):
        first=(stamp(self.p['start_utc'])+timedelta(seconds=30)).isoformat()
        self.assertIsNone(query_due(self.p,(stamp(first)+timedelta(seconds=1)).isoformat(),first))
    def test_stop_clock_and_total_deadline(self):
        guard(self.p,self.time(1),1)
        for elapsed in (-1,1801,float('nan'),float('inf')):
            with self.assertRaises(ValueError):guard(self.p,self.time(1),elapsed)
        with self.assertRaises(ValueError):guard(self.p,self.time(20),1)
        with self.assertRaises(ValueError):guard(self.p,self.time(1),1,stop=True)
    def test_tampered_limits_rejected(self):
        p=copy.deepcopy(self.p);p['limits']['model_calls']=1
        with self.assertRaises(ValueError):guard(p,self.time(1),1)
    def test_query_end_never_beyond_tail(self):
        now=(stamp(self.p['final_query_end_utc'])+timedelta(seconds=10)).isoformat()
        self.assertEqual(query_due(self.p,now)[1],self.p['final_query_end_utc'])
    def test_no_clock_rewind_poll(self):
        with self.assertRaises(ValueError):query_due(self.p,self.p['start_utc'],self.p['end_utc'])

class LoopTests(unittest.TestCase):
    def setUp(self):
        self.plan=schedule('2026-11-10T10:00:01+00:00');self.seconds=0;self.calls=[]
    def now(self):return (stamp(self.plan['created_at_utc'])+timedelta(seconds=self.seconds)).isoformat()
    def wait(self):self.seconds+=1
    def read(self,*args):self.calls.append(args)
    def run_loop(self,read=None,stopped=lambda:False):
        return drive(self.plan,now_utc=self.now,elapsed=lambda:self.seconds,stopped=stopped,wait=self.wait,read_apply=read or self.read)
    def test_all_passive_polls_finish_without_action(self):
        result=self.run_loop();self.assertGreater(len(self.calls),4)
        self.assertLessEqual(len(self.calls),60);self.assertEqual(result['final_query_end_utc'],self.plan['final_query_end_utc'])
        self.assertTrue(all(start==self.plan['start_utc'] for start,end in self.calls))
    def test_acquisition_failure_does_not_retry(self):
        def fail(*args):self.calls.append(args);raise RuntimeError('synthetic')
        with self.assertRaises(RuntimeError):self.run_loop(read=fail)
        self.assertEqual(len(self.calls),1)
    def test_owner_stop_prevents_next_poll(self):
        with self.assertRaises(ValueError):self.run_loop(stopped=lambda:len(self.calls)==1)
        self.assertEqual(len(self.calls),1)
    def test_stop_while_waiting_no_source_call(self):
        with self.assertRaises(ValueError):self.run_loop(stopped=lambda:self.seconds>=10)
        self.assertEqual(self.calls,[])

class WorkerGuardTests(unittest.TestCase):
    def isolated_cli(self,extra):
        import hashlib,json,subprocess,sys,tempfile
        from pathlib import Path
        root=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix='synthetic-preview-',dir=root) as folder:
            dest=Path(folder);pins={}
            for name in ('passive_source.py','passive_source_contract.py'):
                raw=(root/name).read_bytes();(dest/name).write_bytes(raw);pins[name]=hashlib.sha256(raw).hexdigest()
            (dest/'candidate-sha256.json').write_text(json.dumps(pins),encoding='utf-8')
            r=subprocess.run([sys.executable,'-I','-B',str(dest/'passive_source.py'),*extra],capture_output=True,timeout=15)
            self.assertFalse((dest/'approved-source-attempt-private.json').exists())
            return r.returncode,json.loads(r.stdout)
    def test_default_isolated_preview_has_no_private_io(self):
        code,result=self.isolated_cli([])
        self.assertEqual(code,0);self.assertEqual(result['status'],'PASSIVE_SOURCE_PREVIEW_ONLY')
        self.assertFalse(result['collector_started']);self.assertFalse(result['execution_authorized'])
    def test_execution_without_explicit_ack_stops_before_attempt(self):
        code,result=self.isolated_cli(['--execute-approved-passive-source'])
        self.assertNotEqual(code,0);self.assertEqual(result['status'],'PASSIVE_SOURCE_PREFLIGHT_STOP')
    def test_privileges_all_required(self):
        from passive_source import privilege_ok
        text='NoNewPrivs:\t1\nCapEff:\t00000000\nCapPrm:\t00000000\nCapBnd:\t00000000\n'
        privilege_ok(text,5,{5})
        for bad in (text.replace('NoNewPrivs:\t1','NoNewPrivs:\t0'),text.replace('CapBnd:\t00000000','CapBnd:\t00000001')):
            with self.assertRaises(ValueError):privilege_ok(bad,5,{5})
        with self.assertRaises(ValueError):privilege_ok(text,5,{6})
    def test_worker_has_no_privileged_launcher_or_gpu_command(self):
        import ast
        from pathlib import Path
        tree=ast.parse(Path(__file__).with_name('passive_source.py').read_text())
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and node.args and isinstance(node.args[0],ast.List) and node.args[0].elts:
                first=node.args[0].elts[0]
                if isinstance(first,ast.Constant):self.assertNotIn(first.value,{'sudo','setpriv','docker','nvidia-smi'})

if __name__=='__main__':unittest.main(verbosity=2)
