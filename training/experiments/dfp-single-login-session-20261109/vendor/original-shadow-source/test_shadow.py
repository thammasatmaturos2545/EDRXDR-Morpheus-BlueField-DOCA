"""Synthetic only. Never access VM/private files, containers, journals, keys or models."""
import ast
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tempfile
import unittest
from unittest.mock import patch
import shadow_contract as contract
import run_shadow as runner
from inspect_account_binding import canonical, derive_reference
from adapter_core import FEATURES, score_batch

LEFT = datetime(2026,11,8,15,0,tzinfo=timezone.utc)
RIGHT = LEFT+timedelta(seconds=300)
KEY = b'SYNTHETIC-ONLY-NONPRIVATE-KEY-0000'[:32]
BOOT = 'a'*32


def journal(message='Accepted publickey for invented-user from 192.0.2.1 port 12345 ssh2',
            program='sshd', when=None, cursor='invented-cursor'):
    return {'MESSAGE':message, '_COMM':program,'SYSLOG_IDENTIFIER':program,
            '_BOOT_ID':BOOT,'__CURSOR':cursor,
            '__REALTIME_TIMESTAMP':str(int(((when or LEFT+timedelta(seconds=1)).timestamp())*1000000))}


def project(records=None):
    return contract.project_window(b'\n'.join(canonical(r) for r in (records or [journal()])),
                                   KEY,'invented-user',BOOT,LEFT,RIGHT,'b'*64)


def bundle():
    projection=project()
    model={'sha256':'c'*64,'subject_ref':derive_reference(KEY,'invented-user')}
    value=dict(schema='dfp-single-window-shadow-input-1',run_ref='b'*64,window=projection['window'],
        records=projection['records'],closed_window_observed_not_coverage_accepted=True,
        captured_at_utc=(RIGHT+timedelta(seconds=10)).isoformat(),boot_unchanged=True,
        binding_sha256='d'*64,model_sha256=model['sha256'],source_coverage_accepted=False)
    return value,model


class Tests(unittest.TestCase):
    def test_future_schedule_full_aligned_interval_and_wait_cap(self):
        for offset in (0,1,289,290,299):
            now=LEFT+timedelta(seconds=offset,microseconds=123456)
            start,end=contract.schedule(now)
            self.assertEqual((end-start).total_seconds(),300)
            self.assertEqual(int(start.timestamp())%300,0)
            self.assertGreaterEqual((start-now).total_seconds(),10)
            self.assertLessEqual((start-now).total_seconds(),310)

    def test_journal_command_is_fixed_read_only_system_scope(self):
        cmd=contract.journal_command(LEFT,RIGHT,BOOT)
        self.assertEqual(cmd[:3],['sudo','-n','journalctl'])
        self.assertIn('--system',cmd)
        self.assertIn('--lines=513',cmd)
        self.assertNotIn('bash',cmd)
        self.assertNotIn('--follow',cmd)
        self.assertIn('2026-11-08 15:04:59.999999 UTC',cmd)
        with self.assertRaises(ValueError):
            contract.journal_command(LEFT,RIGHT,'--bad-argument')

    def test_metadata_probe_requests_no_message(self):
        cmd=contract.journal_command(LEFT,RIGHT,BOOT,metadata_only=True)
        fields=next(s for s in cmd if s.startswith('--output-fields='))
        self.assertNotIn('MESSAGE',fields)
        self.assertIn('--lines=1',cmd)

    def test_current_account_only_no_raw_values_persisted(self):
        records=[journal(),journal('Accepted password for another-account from 192.0.2.2 port 12345',
                                  cursor='second')]
        before=deepcopy(records)
        result=project(records)
        self.assertEqual(records,before)
        self.assertEqual(result['included_records'],1)
        self.assertEqual(result['excluded_records'],1)
        self.assertEqual(result['window']['features']['ssh_auth_success'],1)
        text=json.dumps(result)
        for secret in ('invented-user','another-account','192.0.2.1','MESSAGE','invented-cursor'):
            self.assertNotIn(secret,text)

    def test_sudo_counts_initiator_not_target(self):
        row=journal('invented-user : TTY=pts/1 ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/true',program='sudo')
        result=project([row])
        self.assertEqual(result['window']['features']['sudo_invocation'],1)
        row['MESSAGE']='root : TTY=pts/1 ; PWD=/tmp ; USER=invented-user ; COMMAND=/usr/bin/true'
        self.assertIsNone(project([row])['window'])

    def test_invalid_user_attempt_does_not_enter_account_features(self):
        result=project([journal('Failed password for invalid user invented-user from 192.0.2.1 port 12345')])
        self.assertIsNone(result['window'])
        self.assertEqual(result['excluded_records'],1)

    def test_empty_does_not_fabricate_zero_window(self):
        result=contract.project_window(b'',KEY,'invented-user',BOOT,LEFT,RIGHT,'b'*64)
        self.assertIsNone(result['window'])
        self.assertEqual(result['synthesized_empty_windows'],0)

    def test_duplicate_delivery_not_double_counted_conflict_rejected(self):
        r=journal()
        result=project([r,r])
        self.assertEqual(result['included_records'],1)
        self.assertEqual(result['repeated_delivery_records'],1)
        changed=dict(r,MESSAGE='unrecognized changed message')
        with self.assertRaisesRegex(ValueError,'CONFLICTING_JOURNAL_DELIVERY'):
            project([r,changed])

    def test_wrong_boot_and_outside_timestamps_rejected(self):
        for row in (dict(journal(),_BOOT_ID='e'*32),journal(when=RIGHT),
                    journal(when=LEFT-timedelta(microseconds=1))):
            with self.assertRaises(ValueError):
                project([row])

    def test_duplicate_json_key_rejected(self):
        raw=canonical(journal())[:-1]+b',"MESSAGE":"duplicate"}'
        with self.assertRaisesRegex(ValueError,'DUPLICATE_JOURNAL_FIELD'):
            contract.project_window(raw,KEY,'invented-user',BOOT,LEFT,RIGHT,'b'*64)

    def test_unknown_message_and_program_conflict_excluded(self):
        for row in (journal('unknown message'),dict(journal(),SYSLOG_IDENTIFIER='sudo'),
                    journal('Accepted publickey for invented-user from INVALID-IP port 12345')):
            result=project([row])
            self.assertIsNone(result['window'])
            self.assertEqual(result['excluded_records'],1)

    def test_record_and_membership_caps_stop_without_truncation(self):
        with self.assertRaisesRegex(ValueError,'JOURNAL_RECORD_CAP'):
            project([journal(cursor=str(i)) for i in range(513)])
        with self.assertRaisesRegex(ValueError,'MEMBERSHIP_CAP'):
            project([journal(cursor=str(i)) for i in range(257)])

    def test_new_closed_window_input_preserved(self):
        value,model=bundle()
        before=deepcopy(value)
        row=contract.validate_input(value,model,RIGHT+timedelta(seconds=20))
        self.assertEqual(value,before)
        self.assertEqual(row['source_mode'],'shadow')

    def test_wrong_model_account_replay_and_extra_raw_fields_rejected(self):
        for edit in ('model','subject','replay','raw'):
            value,model=bundle()
            if edit=='model': model['sha256']='e'*64
            elif edit=='subject': model['subject_ref']='e'*64
            elif edit=='replay': value['window']['source_mode']='replay'
            else: value['records'][0]['MESSAGE']='raw-content'
            with self.assertRaises(ValueError):
                contract.validate_input(value,model,RIGHT+timedelta(seconds=20))

    def test_missing_or_changed_memberships_and_counts_rejected(self):
        for edit in ('missing','ref','count','time','role'):
            value,model=bundle()
            if edit=='missing': value['records']=[]
            elif edit=='ref': value['records'][0]['record_ref']='e'*64
            elif edit=='count': value['window']['features']['ssh_auth_success']=2
            elif edit=='time': value['records'][0]['event_time_utc']=RIGHT.isoformat()
            else: value['records'][0]['subject_role']='initiating_account'
            with self.assertRaises(ValueError):
                contract.validate_input(value,model,RIGHT+timedelta(seconds=20))

    def test_future_stale_and_incomplete_window_rejected(self):
        for now in (RIGHT-timedelta(seconds=1),RIGHT+timedelta(seconds=241)):
            value,model=bundle()
            with self.assertRaises(ValueError): contract.validate_input(value,model,now)
        value,model=bundle()
        value['window']['window_start_utc']=(LEFT+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError): contract.validate_input(value,model,RIGHT+timedelta(seconds=20))

    def test_native_error_above_one_is_not_clipped_or_promoted(self):
        value,model=bundle()
        row=value['window']
        score=score_batch([row],model['subject_ref'],lambda matrix:[3.42],score_semantics='reconstruction-error')[0]
        self.assertEqual(contract.verify_score(score,row)['score'],3.42)
        for flag in ('threshold_selected','coverage_accepted','detection_quality_accepted','automated_response_allowed'):
            changed=deepcopy(score);changed[flag]=True
            with self.assertRaises(ValueError): contract.verify_score(changed,row)
        score['verdict']='attack'
        with self.assertRaises(ValueError): contract.verify_score(score,row)

    def test_private_result_reconciles_independent_pins_time_and_scope(self):
        value,model=bundle()
        score=score_batch([value['window']],model['subject_ref'],lambda matrix:[3.42],
                          score_semantics='reconstruction-error')[0]
        result=dict(schema='dfp-single-window-shadow-scores-private-1',run_ref=value['run_ref'],
            input_sha256='a'*64,binding_sha256=value['binding_sha256'],model_sha256=model['sha256'],
            scored_at_utc=(RIGHT+timedelta(seconds=15)).isoformat(),score=score,
            actual_morpheus_pipeline_executed=True,real_saved_model_loaded=True,
            counters={k:1 for k in ('source_batches','validated_batches','scored_batches','sink_batches')},
            direct_vs_pipeline_absolute_delta=0.0,model_inference_calls=2,
            **{k:False for k in ('semantic_account_mapping_accepted','physical_endpoint_identity_verified',
                'writer_process_attribution_verified','source_coverage_accepted','threshold_selected',
                'detection_quality_accepted','automated_response_allowed','training_performed','gpu_requested',
                'bert_replaced','live_deployed')})
        verify=lambda x:contract.verify_result(x,value,model,'a'*64,'d'*64,RIGHT+timedelta(seconds=20))
        verify(result)
        for field,change in [('input_sha256','0'*64),('run_ref','0'*64),('model_sha256','0'*64),
            ('binding_sha256','0'*64),('actual_morpheus_pipeline_executed',False),
            ('automated_response_allowed',True),('model_inference_calls',True),
            ('direct_vs_pipeline_absolute_delta',10.0),('direct_vs_pipeline_absolute_delta',float('nan')),
            ('scored_at_utc',(RIGHT+timedelta(seconds=9)).isoformat())]:
            with self.assertRaises(ValueError): verify(dict(result,**{field:change}))
        changed=deepcopy(result);changed['counters']['source_batches']=True
        with self.assertRaises(ValueError): verify(changed)

    def test_no_default_mode_private_io(self):
        with patch.object(runner,'run',side_effect=AssertionError('run called')):
            with patch('sys.argv',['candidate.zip']),patch('builtins.print') as output:
                runner.main()
        public=json.loads(output.call_args.args[0])
        self.assertFalse(public['response'])
        self.assertEqual(public['status'],'PREVIEW_ONLY_NO_VM_READS_OR_WRITES')

    def test_container_has_only_private_copies_no_keys_repo_socket_network_gpu(self):
        cmd=runner.container_command(PurePosixPath('/invented/run'),'edrxdr-dfp-shadow-test','a'*64,1001,1001)
        self.assertIn('none',cmd)
        self.assertIn('--read-only',cmd)
        self.assertNotIn('--gpus',cmd)
        self.assertNotIn('--privileged',cmd)
        self.assertNotIn('--rm',cmd)
        self.assertIn('180s',cmd)
        mounts=[cmd[i+1] for i,s in enumerate(cmd) if s=='--mount']
        self.assertEqual(len(mounts),6)
        self.assertEqual(sum(not s.endswith(',readonly') for s in mounts),1)
        for forbidden in ('source-refs-private.key','docker.sock','/home/saiuser','binding-private','observations-private.sqlite'):
            self.assertFalse(any(forbidden in m for m in mounts))
        self.assertIn('dst=/results',next(s for s in mounts if not s.endswith(',readonly')))

    def test_container_failed_exit_gpu_or_network_cannot_pass(self):
        good=dict(image=runner.IMAGE,status='exited',exit_code=0,oom=False,network='none',readonly=True,
                  device_requests=None,devices=[],privileged=False)
        runner.check_container(good)
        for name,value in [('image','wrong'),('status','running'),('exit_code',124),('oom',True),
                           ('network','bridge'),('readonly',False),('device_requests',[{}]),('privileged',True)]:
            with self.assertRaises(ValueError): runner.check_container(dict(good,**{name:value}))

    def test_orchestrator_empty_capture_never_starts_model_or_retries(self):
        # Exercise the actual sequence with synthetic filesystem data and fake command replies.
        # No private/VM file read, sudo, Docker, journal access or waiting occurs in this test.
        # Windows sandbox Temp may resolve through a junction outside its writable view.
        with tempfile.TemporaryDirectory(prefix='dfp-shadow-synthetic-',
                dir=Path.cwd() if os.name=='nt' else None) as temp:
            root=Path(temp).resolve()
            adapter=root/'invented-adapter'
            paths={adapter/'dfencoder_cpu/__init__.py':b'# invented init',
                   adapter/'dfencoder_cpu/autoencoder.py':b'# invented source'}
            subject=derive_reference(KEY,'invented-user')
            model_path=root/'invented-model.pkl'
            model={'subject_ref':subject,'model_path':str(model_path),'model_sha256':runner.sha(b'invented-not-a-pickle')}
            binding={'models':[model],'checked_files':{str(p):runner.sha(v) for p,v in paths.items()},
                     'ordered_features':list(FEATURES),'feature_contract':'linux-journal-auth-observed-counts-engineering-0'}
            def read(path,*args,**kwargs):
                if path==runner.BINDING:return canonical(binding)
                if path==runner.KEY:return KEY
                if path==model_path:return b'invented-not-a-pickle'
                return paths[path]
            commands=[]
            def command(args,*unused,**kwargs):
                commands.append(args)
                if args[0]=='systemctl':return 0,b'LoadState=not-found\nActiveState=inactive\n'
                if args[:3]==['docker','image','inspect']:return 0,(runner.IMAGE+'\n').encode()
                if args[:3]==['sudo','-n','journalctl']:
                    return 0,b'{"__REALTIME_TIMESTAMP":"synthetic"}' if '--lines=1' in args else b''
                raise AssertionError('Unexpected command')
            with patch.object(runner,'STORE',root),patch.object(runner,'ADAPTER',adapter),\
                 patch.object(runner,'state',return_value={'invented':'stable'}),\
                 patch.object(runner,'read_file',side_effect=read),\
                 patch.object(runner,'validate_binding'),patch.object(runner,'verify_artifacts'),\
                 patch.object(runner,'bounded_command',side_effect=command),\
                 patch.object(runner,'boot_id',return_value=BOOT),patch.object(runner,'await_time'),\
                 patch.object(runner.os,'O_NOFOLLOW',getattr(os,'O_NOFOLLOW',0),create=True),\
                 patch('builtins.print'):
                runner.run_locked('invented-user')
            receipts=list(root.glob('dfp-single-window-shadow-*/receipt.json'))
            self.assertEqual(len(receipts),1)
            receipt=json.loads(receipts[0].read_bytes())
            self.assertEqual(receipt['status'],'NO_ELIGIBLE_CURRENT_ACCOUNT_RECORDS_NO_MODEL_RUN')
            self.assertFalse(receipt['model_executed'])
            self.assertEqual(sum(c[:3]==['sudo','-n','journalctl'] for c in commands),2)
            self.assertFalse(any(c[:2]==['docker','run'] for c in commands))

    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux pipe/select guard exercised on VM self-test')
    def test_bounded_subprocess_output_and_timeout(self):
        code,raw=runner.bounded_command([sys.executable,'-B','-c','print("invented")'],maximum=32)
        self.assertEqual(code,0)
        self.assertEqual(raw.strip(),b'invented')
        with self.assertRaisesRegex(ValueError,'SUBPROCESS_OUTPUT_LIMIT'):
            runner.bounded_command([sys.executable,'-B','-c','print("x"*10000)'],maximum=32)
        with self.assertRaisesRegex(ValueError,'SUBPROCESS_TIME_LIMIT'):
            runner.bounded_command([sys.executable,'-B','-c','import time; time.sleep(2)'],timeout=.1)

    def test_worker_has_no_fit_call_or_shell_command(self):
        # Works from ZIP without extracting or importing model-facing worker.
        import pkgutil
        source=pkgutil.get_data('shadow_contract','shadow_worker.py').decode()
        tree=ast.parse(source)
        calls=[node for node in ast.walk(tree) if isinstance(node,ast.Call)]
        self.assertFalse(any(isinstance(n.func,ast.Attribute) and n.func.attr in ('fit','system','Popen','run')
                             and not (n.func.attr=='run' and isinstance(n.func.value,ast.Name)
                                      and n.func.value.id=='pipeline') for n in calls))
        self.assertIn("setattr(AutoEncoder, method, forbidden_training)",source)


if __name__=='__main__':
    unittest.main(verbosity=2)
