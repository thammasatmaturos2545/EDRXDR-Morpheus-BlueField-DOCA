import contextlib,io,json,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,Mock
import session_runner as runner
class Tests(unittest.TestCase):
    def activity(self,case='ordinary-admin'):
        a=runner.Activity(case);a.left=runner.stamp('2026-11-09T00:00:00Z');a.right=runner.stamp('2026-11-09T00:05:00Z');a.open_window();return a
    def test_default_no_execution_or_private_access(self):
        with patch.object(sys,'argv',['session_runner.py']),patch.object(runner,'execute',side_effect=AssertionError('actual execution')),patch.object(runner,'verify_archive',side_effect=AssertionError('private read')),contextlib.redirect_stdout(io.StringIO()) as out:runner.main()
        self.assertEqual(json.loads(out.getvalue())['status'],'PREVIEW_ONLY_NO_VM_READS_OR_ACTIONS')
    def test_pinned_public_archive(self):self.assertEqual(runner.verify_archive()['payload_files'],11)
    def test_missing_scope_flags_rejected_before_vm_access(self):
        with self.assertRaisesRegex(ValueError,'EXPLICIT_SCOPE'):runner.execute(False,False)
    def test_action_needs_start_before_done(self):
        a=self.activity()
        with self.assertRaises(ValueError):a.command('done',runner.stamp('2026-11-09T00:00:10Z'))
        self.assertFalse(a.summary()['owner_activity_record_complete'])
    def test_confirmation_in_window_never_labels_attack(self):
        a=self.activity();a.command('start',runner.stamp('2026-11-09T00:00:10Z'));a.command('done',runner.stamp('2026-11-09T00:00:11Z'))
        self.assertTrue(a.summary()['owner_activity_record_complete']);self.assertFalse(a.summary()['attack_or_benign_label_created'])
    def test_end_boundary_or_late_confirmation_rejected(self):
        a=self.activity()
        with self.assertRaises(ValueError):a.command('start',a.right)
    def test_quiet_observation_no_invented_action(self):
        a=self.activity('quiet-observation');self.assertTrue(a.summary()['owner_activity_record_complete']);self.assertIsNone(a.summary()['owner_started_at'])
    def test_duplicate_start_cannot_overwrite_reference(self):
        a=self.activity();a.command('start',a.left)
        with self.assertRaises(ValueError):a.command('start',a.left)
    def test_budget_stop_before_child_or_private_log(self):
        with patch.object(runner.time,'monotonic',return_value=100),patch.object(runner.subprocess,'Popen',side_effect=AssertionError('child launched')):
            with self.assertRaisesRegex(ValueError,'INSUFFICIENT'):runner.round_once('quiet-observation',0,Path('unused'),999)
    def test_cleanup_cannot_stop_existing_container(self):
        process=Mock();process.poll.return_value=0;process.stdout.fileno.return_value=123
        evidence=Path('/mnt/nexus-copilot-mQTssj/dfp-single-window-shadow-invented')
        with patch.object(runner.os,'read',return_value=b''),patch.object(runner.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'CONTAINER_NOT_OWNED'):runner.cleanup_child(process,evidence,'edrxdr-normalizer')
            run.assert_not_called()
    def test_cleanup_requires_image_label_and_new_evidence_mount(self):
        process=Mock();process.poll.return_value=0;process.stdout.fileno.return_value=123
        evidence=Path('/mnt/nexus-copilot-mQTssj/dfp-single-window-shadow-invented')
        reply=SimpleNamespace(returncode=0,stdout=runner.IMAGE+'|one-window-auth-shadow-no-response|/foreign/model;',stderr='')
        with patch.object(runner.os,'read',return_value=b''),patch.object(runner.subprocess,'run',return_value=reply) as run:
            with self.assertRaisesRegex(ValueError,'OWNED_CONTAINER_SCOPE'):runner.cleanup_child(process,evidence,'edrxdr-dfp-shadow-invented')
            self.assertEqual(run.call_count,1)
    def test_cleanup_stops_only_verified_new_container(self):
        process=Mock();process.poll.return_value=0;process.stdout.fileno.return_value=123
        evidence=Path('/mnt/nexus-copilot-mQTssj/dfp-single-window-shadow-invented');name='edrxdr-dfp-shadow-invented'
        inspect=SimpleNamespace(returncode=0,stdout=runner.IMAGE+'|one-window-auth-shadow-no-response|'+str(evidence)+'/model;',stderr='')
        with patch.object(runner.os,'read',return_value=b''),patch.object(runner.subprocess,'run',side_effect=[inspect,SimpleNamespace(returncode=0)]) as run:
            runner.cleanup_child(process,evidence,name)
            self.assertEqual(run.call_args_list[-1].args[0],['docker','stop','--time','2',name])

    def test_round_filters_producer_scores_and_never_executes_owner_actions(self):
        class Stream:
            def __init__(self,number):self.number=number
            def fileno(self):return self.number
            def close(self):pass
        stdout,stderr=Stream(10),Stream(11)
        class Selector:
            def __init__(self):self.mapping={}
            def register(self,stream,event):
                fd=stream.fileno() if stream is not sys.stdin else 0
                self.mapping[fd]=SimpleNamespace(fileobj=stream,fd=fd)
            def unregister(self,stream):self.mapping.pop(stream.fileno())
            def get_map(self):return self.mapping
            def select(self,timeout):
                fd=10 if 10 in self.mapping else 11
                return [(self.mapping[fd],None)]
            def close(self):pass
        evidence=Path('/mnt/nexus-copilot-mQTssj/dfp-single-window-shadow-invented')
        text=('EVIDENCE_DIRECTORY='+str(evidence)+'\nWINDOW_START_UTC=2026-11-09T00:00:00Z\nWINDOW_END_UTC=2026-11-09T00:05:00Z\nSTAGE=WINDOW_OPEN\n{"synthetic_private_score":9999}\n').encode()
        process=Mock();process.stdout=stdout;process.stderr=stderr;process.wait.return_value=0
        with patch.object(runner.time,'monotonic',return_value=100),patch.object(runner,'verify_archive'),patch.object(runner,'owned_evidence',return_value=evidence),patch.object(runner.os,'open',return_value=88),patch.object(runner.os,'O_NOFOLLOW',0,create=True),patch.object(runner.os,'set_blocking'),patch.object(runner.os,'read',side_effect=[text,b'',b'']),patch.object(runner.os,'write') as log,patch.object(runner.os,'close'),patch.object(runner.selectors,'DefaultSelector',return_value=Selector()),patch.object(runner.subprocess,'Popen',return_value=process) as popen,patch.object(runner,'read_receipt',return_value=({'status':'NO_ELIGIBLE_CURRENT_ACCOUNT_RECORDS_NO_MODEL_RUN','model_executed':False},'a'*64)),patch.object(runner,'write_new'),contextlib.redirect_stdout(io.StringIO()) as output:
            result=runner.round_once('quiet-observation',0,Path('unused'),1100)
        self.assertTrue(result['owner_activity_record_complete']);self.assertFalse(result['model_executed'])
        self.assertNotIn('synthetic_private_score',output.getvalue());self.assertNotIn('9999',output.getvalue())
        self.assertIn('--run-one-window',popen.call_args.args[0]);self.assertEqual(popen.call_count,1)
        self.assertEqual(popen.call_args.kwargs['process_group'],0)
        self.assertNotIn('start_new_session',popen.call_args.kwargs)

    def test_journal_authentication_is_local_cache_only(self):
        with patch.object(runner.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as call,contextlib.redirect_stdout(io.StringIO()):runner.authorize_journal_read()
        self.assertEqual(call.call_args.args[0],['sudo','-v']);self.assertEqual(call.call_args.kwargs['timeout'],60)
        self.assertNotIn('input',call.call_args.kwargs);self.assertNotIn('capture_output',call.call_args.kwargs)

    @unittest.skipUnless(sys.platform.startswith('linux'),'POSIX process group/session check runs on VM without journal/model access')
    def test_owned_process_group_retains_original_terminal_session(self):
        import os,subprocess
        code='import os,json; print(json.dumps({"sid":os.getsid(0),"pgid":os.getpgrp(),"pid":os.getpid()}))'
        process=subprocess.Popen([sys.executable,'-B','-c',code],stdout=subprocess.PIPE,stderr=subprocess.PIPE,process_group=0)
        raw,errors=process.communicate(timeout=5)
        self.assertEqual(process.returncode,0)
        row=json.loads(raw);self.assertEqual(row['sid'],os.getsid(0));self.assertEqual(row['pgid'],process.pid);self.assertEqual(row['pid'],process.pid)

    def test_ready_then_done_never_fabricates_action_start(self):
        a=self.activity();a.owner_ready_at=runner.stamp('2026-11-08T23:59:00Z');a.command('done',runner.stamp('2026-11-09T00:01:00Z'))
        result=a.summary();self.assertTrue(result['owner_activity_record_complete']);self.assertIsNone(result['owner_started_at']);self.assertTrue(result['actual_action_start_unmeasured'])
    def test_readiness_requires_owner_and_typo_does_not_start_work(self):
        with patch('builtins.input',side_effect=['later','ready']),contextlib.redirect_stdout(io.StringIO()):result=runner.wait_for_owner_ready()
        self.assertIsNotNone(result)
    def test_stop_before_ready_does_not_start_round(self):
        with patch('builtins.input',return_value='stop'),contextlib.redirect_stdout(io.StringIO()):result=runner.wait_for_owner_ready()
        self.assertIsNone(result)
    def test_preview_is_one_case_twenty_minutes(self):
        with patch.object(sys,'argv',['session_runner.py']),contextlib.redirect_stdout(io.StringIO()) as out:runner.main()
        result=json.loads(out.getvalue());self.assertEqual(result['maximum_cases'],1);self.assertEqual(result['proposed_maximum_seconds'],1200)
