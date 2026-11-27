"""Activate only the exact existing private intake session; no web/service switch."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

ROOT=Path('/mnt/nexus-risk-work-20261121')
SESSION=ROOT/'dfp-shadow-session-13m3ofei'
STATE=ROOT/'dfp-intake-only-state-imqazb5t'
INTAKE_CODE=ROOT/'dfp-continuous-shadow-code-sfo86uob'
INTAKE_PID=443141
INTAKE_ENTRY_PIN='8cedf01b257b4fc880b939fc929c939f29b0f83a302c72d09a3b934801f20c5c'
EXPECTED={'controller.py','test_controller.py','dfp_intake_candidate.py','dfp_ready_preview.py',
    'step120_intake.py','step120_window_store.py','prepare_dfp_snapshot_batch.py','policy.py',
    'gpu_backend.py','gpu_worker.py','occupancy.py','scoring_worker.py','test_gpu_backend.py','worker_entry.py',
    'activate_scoring.py','test_activation_helpers.py'}

def need(ok,code):
    if not ok:raise ValueError(code)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(path,cap=1024*1024):
    need(path.is_file() and not path.is_symlink() and path.resolve()==path and path.stat().st_size<=cap,'PRIVATE_PATH')
    info=path.stat();need(info.st_uid==os.getuid() and info.st_mode&0o077==0,'PRIVATE_OWNER_MODE')
    return path.read_bytes()
def put(path,value):
    raw=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
def remove_owned_stop(path,identity):
    need(path==SESSION/'STOP' and path.resolve()==path and not path.is_symlink(),'STOP_MARKER_SCOPE')
    current=path.stat()
    need((current.st_dev,current.st_ino,current.st_size,current.st_uid)==(identity.st_dev,identity.st_ino,0,identity.st_uid),'OWN_STOP_MARKER_CHANGED')
    path.unlink()
def intake_identity():
    need(sha(read(INTAKE_CODE/'worker_entry.py'))==INTAKE_ENTRY_PIN,'ORIGINAL_INTAKE_ENTRY_PIN')
    proc=Path('/proc')/str(INTAKE_PID)
    need(proc.exists() and proc.stat().st_uid==os.getuid() and (proc/'cwd').resolve()==INTAKE_CODE,'ORIGINAL_INTAKE_PROCESS')
    args=[part.decode() for part in (proc/'cmdline').read_bytes().split(b'\0') if part]
    need(args==['/usr/bin/python3','-I','-B',str(INTAKE_CODE/'worker_entry.py'),str(SESSION)],'ORIGINAL_INTAKE_PROCESS_ARGUMENTS')

def main():
    need(sys.argv[1:]==['--activate-scoring-trial'],'EXPLICIT_PRIVATE_SCORING_TRIAL_ARGUMENT')
    os.umask(0o077)
    need(socket.gethostname()=='oa-hgx-h100-bu-02' and Path.home()==Path('/home/saiuser') and os.getuid()!=0,'VM02_ACCOUNT')
    need(SESSION.is_dir() and SESSION.resolve()==SESSION and STATE.is_dir() and STATE.resolve()==STATE,'EXACT_EXISTING_SESSION')
    run=json.loads(read(SESSION/'run-private.json'));receipt=json.loads(read(SESSION/'start-receipt.json'))
    need(run['state']==str(STATE) and run['code_directory']==str(INTAKE_CODE) and run['inference_enabled'] is False,'ORIGINAL_INTAKE_CONFIG')
    need(receipt['baseline_rowid']==74638 and receipt['worker_pid']==INTAKE_PID and receipt['agent_id']=='003','START_RECEIPT_IDENTITY')
    need(not (SESSION/'scoring-trial-private.json').exists() and not (SESSION/'STOP').exists(),'PRIOR_SCORING_OR_STOP_MARKER_REVIEW_REQUIRED')
    intake_identity()
    with ZipFile(sys.argv[0]) as archive:
        pins=json.loads(archive.read('PAYLOAD-MANIFEST.json'));need(set(pins)==EXPECTED,'PAYLOAD_SCOPE')
        payload={}
        for name,pin in pins.items():
            raw=archive.read('payload/'+name);need(len(raw)<=256*1024 and sha(raw)==pin,'PAYLOAD_PIN');payload[name]=raw
    folder=Path(tempfile.mkdtemp(prefix='dfp-shadow-scorer-code-',dir=ROOT))
    for name,raw in payload.items():
        fd=os.open(folder/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    print('DFP_SHADOW_SCORER_CODE='+str(folder),flush=True)
    for test_name in ('test_controller.py','test_gpu_backend.py','test_activation_helpers.py'):
        result=subprocess.run(['/usr/bin/python3','-I','-B',str(folder/test_name)],cwd=folder,capture_output=True,text=True,timeout=90)
        need(len(result.stdout)+len(result.stderr)<128*1024,'NATIVE_FIXTURE_OUTPUT_BOUND')
        print(result.stderr,file=sys.stderr,flush=True);need(result.returncode==0,'NATIVE_SCORER_FIXTURES_FAILED_NO_WORKER_SWITCH')
    sys.path.insert(0,str(folder));import controller
    import gpu_backend as backend
    config=controller.intake.load_state(STATE)
    need(config['baseline_rowid']==74638 and config['source_plan']['binding']['agent_id']=='003'
        and config['first_window_epoch']==run['first_window_epoch'],'EXACT_STATE_BINDING_BASELINE')
    before=backend.protected();scorer=backend.NativeScorer(STATE)
    try:resource=scorer.preflight(time.time())
    except Exception as error:
        diagnostic={'status':'DFP_SHADOW_SCORER_PREFLIGHT_STOP_INTAKE_UNCHANGED','error_type':type(error).__name__,
            'code':str(error)[:120] if isinstance(error,ValueError) else 'Read-only preflight failed',
            'gpu_allocated_by_preflight':False,'intake_worker_changed':False,'production_changed':False}
        try:diagnostic['passive_gpu_snapshot']=backend.snapshot()
        except Exception as diagnostic_error:diagnostic['snapshot_error_type']=type(diagnostic_error).__name__
        print(json.dumps(diagnostic,indent=2));return 2
    need(backend.protected()==before,'PROTECTED_SERVICE_CHANGED_BEFORE_PRIVATE_SWITCH')
    intake_identity()
    import fcntl
    stop=SESSION/'STOP';descriptor=os.open(stop,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    stop_identity=os.fstat(descriptor);os.close(descriptor)
    worker_lock=None;process=None
    try:
        # Only pause this private intake worker, never a user/system web service.
        lock_fd=os.open(SESSION/'.worker.lock',os.O_RDWR|getattr(os,'O_NOFOLLOW',0))
        deadline=time.monotonic()+25
        try:
            while True:
                try:fcntl.flock(lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB);worker_lock=lock_fd;break
                except BlockingIOError:
                    need(time.monotonic()<deadline,'PRIVATE_INTAKE_STOP_TIMEOUT');time.sleep(.2)
        except BaseException:os.close(lock_fd);raise
        status=json.loads(read(SESSION/'status.json'))
        need(status['status']=='DFP_SHADOW_INTAKE_LOOP_STOPPED','PRIVATE_INTAKE_STOP_NOT_CONFIRMED')
        private_config={'schema':'nexus-dfp-bounded-shadow-scoring-trial-v1','session':str(SESSION),'state':str(STATE),
            'code_directory':str(folder),'code_sha256':pins,'experimental_only':True,'production_publication_allowed':False,
            'booking_start_utc':datetime.fromtimestamp(backend.START,timezone.utc).isoformat(),
            'booking_end_utc':datetime.fromtimestamp(backend.END,timezone.utc).isoformat(),
            'maximum_gpu_batches':12,'maximum_windows_per_batch':4,'resource_preflight':resource}
        put(SESSION/'scoring-trial-private.json',private_config)
        controller.status_file(SESSION,{'status':'DFP_SHADOW_SCORING_PREPARED_WAITING_FIRST_CYCLE',
            'checked_at_utc':datetime.now(timezone.utc).isoformat(),'inference_adapter_enabled':True,
            'scored_windows_this_worker':0,'production_changed':False,'ai_risk':'Not assessed'})
        remove_owned_stop(stop,stop_identity)
        fcntl.flock(worker_lock,fcntl.LOCK_UN);os.close(worker_lock);worker_lock=None
        with (SESSION/'scoring-stdout-private.log').open('xb') as stdout,(SESSION/'scoring-stderr-private.log').open('xb') as stderr:
            process=subprocess.Popen(['/usr/bin/python3','-I','-B',str(folder/'scoring_worker.py'),str(SESSION)],cwd=folder,
                stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True,close_fds=True)
        time.sleep(1);need(process.poll() is None,'SCORING_WORKER_EXITED_EARLY_REVIEW_PRIVATE_STATUS')
        need(backend.protected()==before,'PROTECTED_SERVICE_CHANGED_AFTER_PRIVATE_SWITCH')
    except BaseException:
        if worker_lock is not None:fcntl.flock(worker_lock,fcntl.LOCK_UN);os.close(worker_lock)
        if process is not None and process.poll() is None:
            process.terminate()
            try:process.wait(timeout=15)
            except subprocess.TimeoutExpired:pass # Preserve unknown job; never kill arbitrary GPU workloads.
        if stop.exists() and not stop.is_symlink():
            current=stop.stat()
            if (current.st_dev,current.st_ino,current.st_size)==(stop_identity.st_dev,stop_identity.st_ino,0):remove_owned_stop(stop,stop_identity)
        # Restart only the exact original intake process if its singleton lock is free.
        rollback={'intake_only_resumed':False,'scoring_automatic_retry_allowed':False}
        check=os.open(SESSION/'.worker.lock',os.O_RDWR|getattr(os,'O_NOFOLLOW',0))
        try:
            try:fcntl.flock(check,fcntl.LOCK_EX|fcntl.LOCK_NB);available=True
            except BlockingIOError:available=False
            if available:
                fcntl.flock(check,fcntl.LOCK_UN)
                with (SESSION/'rollback-intake-stdout.log').open('ab') as stdout,(SESSION/'rollback-intake-stderr.log').open('ab') as stderr:
                    restored=subprocess.Popen(['/usr/bin/python3','-I','-B',str(INTAKE_CODE/'worker_entry.py'),str(SESSION)],cwd=INTAKE_CODE,
                        stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True,close_fds=True)
                time.sleep(.5);rollback.update(intake_only_resumed=restored.poll() is None,restored_pid=restored.pid)
        finally:os.close(check)
        put(SESSION/'scoring-activation-rollback.json',rollback)
        print(json.dumps({'private_rollback':rollback}));raise
    report={'status':'DFP_BOUNDED_H100_SHADOW_SCORING_WORKER_STARTED','checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'session':str(SESSION),'state':str(STATE),'scoring_code_directory':str(folder),'worker_pid':process.pid,
        'native_fixtures_passed':34,'reservation_end_utc':datetime.fromtimestamp(backend.END,timezone.utc).isoformat(),
        'legacy_severity_worker_required_for_dfp':False,'legacy_severity_worker_baseline':before[backend.UNITS[2]],
        'latest_new_events_baseline':74638,'baseline_reset':False,'agent_id':'003','maximum_gpu_batches':12,
        'maximum_windows_per_batch':4,'resource_preflight':resource,'model_sha256':backend.policy.MODEL,
        'training_performed':False,'production_changed':False,'staging_changed':False,'preview_3195_changed':False,
        'new_scores_published_to_dashboard':False,'continuous_live_acceptance_established':False,'ai_risk':'Not assessed',
        'note':'Worker start is not proof of a scored window. Read status after windows pass 5-minute interval plus 600-second grace.'}
    put(SESSION/'scoring-start-receipt.json',report);print(json.dumps(report,indent=2));return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as error:
        print(json.dumps({'status':'DFP_SHADOW_SCORING_ACTIVATION_STOP','error_type':type(error).__name__,
            'code':str(error)[:120] if isinstance(error,ValueError) else 'Inspect private rollback/status before retry.',
            'production_service_restart_requested':False}));raise SystemExit(1)
