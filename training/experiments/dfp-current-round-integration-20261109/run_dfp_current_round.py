"""Operator-reviewed ONE new window plus isolated transport. Preview by default."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, os, stat, subprocess, sys, time
from dfp_result_adapter import adapt,parse,canonical,sha,need
from dfp_shadow_transport import validate
from dfp_round_flow import run_flow
from dfp_safe_error import error_frames
ROOT=Path(__file__).resolve().parent
BASE=Path('/mnt/nexus-copilot-mQTssj')
BINDING=BASE/'dfp-model-binding-ypgy8kyc/binding-private.json'
BINDING_SHA='81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d'
CLIENT_IMAGE='sha256:2b0d7bdfcc9653261c7e083de9b5ace58786b2559fcac579bf84c7ef61254059'
os.umask(0o077)
def private(p,pin=None):
    need(p.resolve()==p,'PRIVATE_PATH')
    a=p.lstat();need(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and a.st_uid==os.getuid()
        and stat.S_IMODE(a.st_mode)==0o600 and a.st_size<=2*1024*1024,'PRIVATE_METADATA')
    raw=p.read_bytes();b=p.lstat()
    need((a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns)==(b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns),'PRIVATE_CHANGED')
    need(pin is None or sha(raw)==pin,'PRIVATE_PIN');return raw

def source_check():
    prep=parse((ROOT/'preparation.json').read_bytes())
    for name,digest in prep['source_sha256'].items():
        need(Path(name).name==name and not (ROOT/name).is_symlink() and sha((ROOT/name).read_bytes())==digest,'SOURCE_PIN')
    return prep

def execute():
    import socket,pwd
    need(sys.stdin.isatty() and os.getuid()==os.geteuid()!=0
        and pwd.getpwuid(os.getuid()).pw_name=='saiuser'
        and socket.gethostname().split('.')[0]=='oa-hgx-h100-bu-02','INTERACTIVE_VM_OWNER_REQUIRED')
    prep=source_check()
    need(prep['scope']['maximum_new_windows']==1,'ONE_WINDOW_SCOPE')
    # Single-use per reviewed candidate; even cancellation consumes this attempt.
    with (ROOT/'attempt-private.json').open('x') as f:
        json.dump({'started_at_utc':datetime.now(timezone.utc).isoformat()},f);f.flush();os.fsync(f.fileno())
    import session_runner as coordinator
    need(coordinator.MAX_SECONDS==1200 and coordinator.ARCHIVE_SHA==
        '4044265d3e51f0c6eb5fb9f303e0fe035cb2dbbd8afcfef0734db406d6348e45','COORDINATOR_SCOPE')
    coordinator.verify_archive()
    phase='source_and_cpu_window';context={}
    def build(report):
        nonlocal phase
        phase='new_result_binding'
        session=Path(report['private_session_directory'])
        need(session.parent==BASE and session.name.startswith('dfp-single-login-session-')
            and session.resolve()==session,'NEW_SESSION_SCOPE')
        activity=parse(private(session/'case-2-activity-private.json'))
        need(activity['owner_activity_record_complete'] is True and activity['model_executed'] is True,'ACTIVITY_INCOMPLETE')
        evidence=coordinator.owned_evidence(activity['original_evidence_directory'])
        receipt=parse(private(evidence/'receipt.json',activity['receipt_sha256']))
        need(receipt['status']=='ONE_NEW_AUTH_WINDOW_NATIVE_MORPHEUS_CPU_SHADOW_VERIFIED'
            and receipt['private_score_file_hash_verified'] is True
            and receipt['git_and_selected_services_unchanged'] is True,'RECEIPT_SCOPE')
        raw_input=private(evidence/'input/window-private.json');raw_result=private(evidence/'results/score-private.json')
        bundle=parse(raw_input);result=parse(raw_result)
        need(result['scored_at_utc']==receipt['scored_at_utc']
            and result['score']['score']==receipt['native_reconstruction_error'],'RECEIPT_RESULT_BINDING')
        binding=parse(private(BINDING,BINDING_SHA))
        matches=[m for m in binding['models'] if m['subject_ref']==bundle['window']['subject_ref']]
        need(len(matches)==1,'ACCOUNT_BINDING')
        model=dict(subject_ref=matches[0]['subject_ref'],sha256=matches[0]['model_sha256'])
        event=adapt(raw_input,raw_result,expected_input_sha=sha(raw_input),expected_result_sha=sha(raw_result),
            expected_binding_sha=BINDING_SHA,model=model,received_at_utc=datetime.now(timezone.utc).isoformat())
        need(event['document']['delivery_class']=='fresh-shadow','RESULT_STALE_NO_DELIVERY')
        closure=parse(private(evidence/'container-closure.json'));coordinator_closure={
            'image':closure['image'],'status':closure['status'],'exit_code':closure['exit_code'],
            'oom':closure['oom'],'network':closure['network'],'readonly':closure['readonly'],
            'devices':closure['devices'],'device_requests':closure['device_requests'],'privileged':closure['privileged']}
        need(coordinator_closure['status']=='exited' and coordinator_closure['exit_code']==0
            and coordinator_closure['network']=='none' and not coordinator_closure['oom']
            and not coordinator_closure['device_requests'] and not coordinator_closure['devices']
            and coordinator_closure['readonly'] is True and coordinator_closure['privileged'] is False
            and coordinator_closure['image']==coordinator.IMAGE,'CPU_CLOSURE')
        context.update(trusted_models={model['subject_ref']:model['sha256']},evidence=evidence,session=session,
            input_sha256=sha(raw_input),result_sha256=sha(raw_result))
        return event
    def publish(event):
        nonlocal phase
        phase='prepare_transport'
        folder=ROOT/'delivery';folder.mkdir(mode=0o700);(folder/'output').mkdir(mode=0o700)
        names=('adapter_core.py','contract_checks.py','dfp_result_adapter.py','dfp_shadow_transport.py',
            'dfp_kafka_bridge.py','run_dfp_kafka_fresh_once.py')
        hashes={n:sha((ROOT/n).read_bytes()) for n in names}
        # Container worker is invoked under the common filename expected by its own source pins.
        plan=dict(schema='dfp-one-record-kafka-delivery-plan-2',topic='morpheus-dfp-shadow-v1',index='edrxdr-dfp-shadow-v1',
            source_sha256=hashes,event=event,trusted_models=context['trusted_models'],trusted_binding_sha=BINDING_SHA,
            payload_sha256=sha(canonical(event)))
        raw=canonical(plan)
        with (folder/'plan-private.json').open('xb') as f:f.write(raw)
        validate(event,trusted_models=context['trusted_models'],trusted_binding_sha=BINDING_SHA,now_utc=datetime.now(timezone.utc).isoformat())
        phase='one_record_transport'
        cmd=['docker','run','--name','edrxdr-dfp-fresh-'+sha(raw)[:12],'--pull=never','--network','edrxdr-net',
            '--read-only','--user',f'{os.getuid()}:{os.getgid()}','--cpus','1','--memory','512m','--pids-limit','128',
            '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,nosuid,nodev,size=32m',
            '-e','HOME=/tmp','-e','NVIDIA_VISIBLE_DEVICES=void','-e','CUDA_VISIBLE_DEVICES=-1','-e','PYTHONDONTWRITEBYTECODE=1',
            '--mount',f'type=bind,src={ROOT},dst=/code,readonly',
            '--mount',f'type=bind,src={folder},dst=/plan,readonly',
            '--mount',f'type=bind,src={folder}/output,dst=/output','--workdir','/code',
            '--entrypoint','/usr/bin/timeout',CLIENT_IMAGE,'--signal=TERM','--kill-after=5s','100s',
            'python','-B','/code/run_dfp_kafka_fresh_once.py','--execute-one','--plan-sha256',sha(raw)]
        with (folder/'client-private.log').open('xb') as log:
            result=subprocess.run(cmd,stdout=log,stderr=log,timeout=120)
        need(result.returncode==0,'TRANSPORT_CLIENT_FAILED_NO_RETRY')
        report=parse(private(folder/'output/summary.json'))
        need(report['document_id']==event['document_id'],'DELIVERY_ID')
        return report
    try:
        started=time.monotonic()
        result=run_flow(lambda:coordinator.execute(True,True),build,publish)
        report=dict(status='ONE_CURRENT_WINDOW_KAFKA_SINK_INTEGRATION_PASS',
            document_id=result['document_id'],index=result['index'],topic=result['topic'],
            delivery_class='fresh-shadow-at-delivery',produced_records=1,consumed_records=1,
            committed_next_offset=result['committed_next_offset'],elapsed_seconds=round(time.monotonic()-started,3),
            maximum_new_windows=1,model_inference_calls_in_round=2,training=False,gpu=False,
            continuous_service_installed=False,nexus_reader_switched_to_new_document=False,
            source_action_link_independently_verified=False,quality_accepted=False,
            full_bert_replacement_complete=False,automated_response_enabled=False,native_score_exported=False)
        with (ROOT/'summary.json').open('x') as f:json.dump(report,f,indent=2);f.write('\n')
        print(json.dumps(report,indent=2))
    except BaseException as e:
        report=dict(status='STOP_ONE_CURRENT_WINDOW_INTEGRATION',phase=phase,error_type=type(e).__name__,
            private_details_suppressed=True,no_automatic_retry=True,preserve_all_evidence=True,error_frames=error_frames(e))
        with (ROOT/'stopped-summary.json').open('x') as f:json.dump(report,f,indent=2);f.write('\n')
        print(json.dumps(report,indent=2));raise SystemExit(1)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--execute-approved-round',action='store_true')
    parser.add_argument('--acknowledge-new-journal-key-model-and-transport',action='store_true')
    args=parser.parse_args()
    if args.execute_approved_round:
        need(args.acknowledge_new_journal_key_model_and_transport,'SEPARATE_SCOPE_ACK_REQUIRED')
        execute()
    else:
        source_check()
        print(json.dumps(dict(status='ONE_CURRENT_WINDOW_INTEGRATION_PREVIEW_ONLY',maximum_new_windows=1,
            maximum_model_inference_calls=2,source_window_seconds=300,session_maximum_seconds=1200,
            transport_internal_deadline_seconds=100,transport_client_timeout_seconds=120,
            source_container_network='none',transport_network='edrxdr-net',
            source_limits=dict(max_records=512,max_raw_bytes=16777216,max_membership=256),
            topic='morpheus-dfp-shadow-v1',index='edrxdr-dfp-shadow-v1',maximum_produced_records=1,
            owner_action='One permitted successful SSH login; owner ready/done required; no attack label',
            existing_hmac_key_and_saved_weights_read_only=True,new_training=False,gpu=False,response=False,
            final_holdout_opened=False,service_changed=False,real_execution_requires_owner_scope_approval=True,
            source_or_model_accessed=False,network_writes=0),indent=2))
