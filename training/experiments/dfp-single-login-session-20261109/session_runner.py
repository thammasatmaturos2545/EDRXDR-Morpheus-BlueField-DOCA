"""Controlled-session coordinator. Preview by default. Real execution needs separate owner approval."""
import argparse,hashlib,json,os,re,selectors,signal,socket,stat,subprocess,sys,tempfile,time,zipfile
from datetime import datetime,timezone,timedelta
from pathlib import Path
BASE=Path('/mnt/nexus-copilot-mQTssj')
ARCHIVE=Path(__file__).with_name('original-single-window-shadow.zip')
ARCHIVE_SHA='4044265d3e51f0c6eb5fb9f303e0fe035cb2dbbd8afcfef0734db406d6348e45'
IMAGE='sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e'
MAX_SECONDS=1200
ROUND_SECONDS=900
CASES=('quiet-observation','ordinary-login','ordinary-admin','controlled-frequency-change')
ACTIONS=('Observe only; no activity is requested.','In a SECOND terminal, make ONE permitted successful SSH login as your own existing saiuser account.','In a SECOND terminal, run sudo /usr/bin/true ONCE only if already authorized.','In a SECOND terminal, run sudo /usr/bin/true AT MOST THREE times, only if already authorized.')

def need(ok,code='SESSION_GUARD'):
    if not ok:raise ValueError(code)

def utc_now():return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
def stamp(value):
    d=datetime.fromisoformat(value.replace('Z','+00:00'));need(d.utcoffset() is not None and d.utcoffset().total_seconds()==0);return d

def write_new(path,value):
    raw=value if type(value) is bytes else (json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    return hashlib.sha256(raw).hexdigest()

def verify_archive():
    need(not ARCHIVE.is_symlink() and ARCHIVE.is_file() and ARCHIVE.stat().st_size<1048576,'ARCHIVE_METADATA')
    raw=ARCHIVE.read_bytes();need(hashlib.sha256(raw).hexdigest()==ARCHIVE_SHA,'ORIGINAL_SOURCE_PIN')
    with zipfile.ZipFile(ARCHIVE) as z:
        manifest=json.loads(z.read('MANIFEST.json'))['files']
        need(type(manifest) is dict and len(manifest)==11,'ORIGINAL_MANIFEST')
        for name,digest in manifest.items():
            need('/' not in name and '\\' not in name and name not in ('.','..') and hashlib.sha256(z.read(name)).hexdigest()==digest,'ORIGINAL_PAYLOAD_PIN')
    return {'status':'ORIGINAL_PUBLIC_RUNNER_SOURCE_VERIFIED','payload_files':11,'model_or_vm_accessed':False}

class Activity:
    def __init__(self,case):self.case=case;self.left=None;self.right=None;self.started=None;self.done=None;self.open=False;self.invalid=False;self.owner_ready_at=None
    def open_window(self):
        need(self.left is not None and self.right is not None and (self.right-self.left).total_seconds()==300,'WINDOW_SCOPE')
        self.open=True
    def command(self,text,when):
        need(self.open and self.case!='quiet-observation' and self.left<=when<self.right,'ACTION_OUTSIDE_WINDOW')
        if text=='start':need(self.started is None and self.done is None,'DUPLICATE_START');self.started=when
        elif text=='done':need((self.started is not None or self.owner_ready_at is not None) and self.done is None and (self.started is None or when>=self.started),'UNSTARTED_OR_DUPLICATE_DONE');self.done=when
        else:raise ValueError('ONLY_START_DONE_OR_STOP')
    def summary(self):
        confirmed=self.case=='quiet-observation' or ((self.started is not None or self.owner_ready_at is not None) and self.done is not None and not self.invalid)
        return {'case_id':self.case,'owner_activity_record_complete':confirmed,'owner_activity_is_self_report_not_verified_execution':True,'owner_ready_at':self.owner_ready_at.isoformat() if self.owner_ready_at else None,'actual_action_start_unmeasured':self.started is None,'owner_started_at':self.started.isoformat() if self.started else None,'owner_done_at':self.done.isoformat() if self.done else None,'attack_or_benign_label_created':False}

def owned_evidence(path):
    p=Path(path)
    need(p.parent==BASE and re.fullmatch(r'dfp-single-window-shadow-[A-Za-z0-9_]+',p.name) is not None and p.resolve()==p,'NEW_EVIDENCE_PATH')
    info=p.lstat();need(stat.S_ISDIR(info.st_mode) and info.st_uid==os.getuid() and stat.S_IMODE(info.st_mode)==0o700,'NEW_EVIDENCE_OWNER')
    return p

def read_receipt(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as stream:
        before=os.fstat(stream.fileno());need(stat.S_ISREG(before.st_mode) and before.st_uid==os.getuid() and before.st_nlink==1 and stat.S_IMODE(before.st_mode)==0o600 and before.st_size<=65536,'RECEIPT_METADATA')
        raw=stream.read(65537);after=os.fstat(stream.fileno())
        need(len(raw)<=65536 and (before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'RECEIPT_CHANGED')
    return json.loads(raw),hashlib.sha256(raw).hexdigest()

def cleanup_child(process,evidence,container):
    # No existing container is stopped: require exact new evidence-derived identity/mount.
    if process.poll() is None:
        os.killpg(process.pid,signal.SIGTERM)
        try:process.wait(timeout=2)
        except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=2)
    # Drain already-emitted ownership metadata after stopping our child, before cleanup.
    # A deadline must not lose the CONTAINER line that was waiting in the pipe.
    drained=bytearray()
    while True:
        try:block=os.read(process.stdout.fileno(),4096)
        except BlockingIOError:break
        if not block:break
        drained.extend(block);need(len(drained)<=2*1024*1024,'CLEANUP_OUTPUT_CAP')
    for raw in drained.splitlines():
        if raw.startswith(b'EVIDENCE_DIRECTORY='):
            found=owned_evidence(raw.split(b'=',1)[1].decode());need(evidence is None or evidence==found,'CLEANUP_EVIDENCE_CONFLICT');evidence=found
        elif raw.startswith(b'CONTAINER='):
            found=raw.split(b'=',1)[1].decode();need(container is None or container==found,'CLEANUP_CONTAINER_CONFLICT');container=found
    if evidence is not None and container is None and os.path.lexists(evidence/'container.json'):
        declaration,_=read_receipt(evidence/'container.json')
        need(declaration.get('image')==IMAGE and declaration.get('worker_deadline_seconds')==180,'CLEANUP_DECLARATION_SCOPE')
        container=declaration.get('name')
    if container:
        need(evidence is not None and container=='edrxdr-dfp-shadow-'+evidence.name.rsplit('-',1)[-1],'CONTAINER_NOT_OWNED')
        fmt='{{.Image}}|{{index .Config.Labels "edrxdr.scope"}}|{{range .Mounts}}{{.Source}};{{end}}'
        r=subprocess.run(['docker','inspect','--format',fmt,container],capture_output=True,text=True,timeout=4)
        if r.returncode!=0 and not r.stdout.strip() and any(r.stderr.strip()==prefix+container for prefix in ('Error: No such object: ','Error: No such container: ')):
            return  # declaration written, but Docker creation never happened
        need(r.returncode==0 and len(r.stdout)<16384,'OWNED_CONTAINER_INSPECT')
        fields=r.stdout.strip().split('|');need(len(fields)==3 and fields[0]==IMAGE and fields[1]=='one-window-auth-shadow-no-response' and any(s.startswith(str(evidence)+'/') for s in fields[2].split(';') if s),'OWNED_CONTAINER_SCOPE')
        result=subprocess.run(['docker','stop','--time','2',container],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
        need(result.returncode==0,'OWNED_CONTAINER_STOP')

def round_once(case,index,directory,deadline,owner_ready_at=None):
    need(deadline-time.monotonic()>=ROUND_SECONDS,'INSUFFICIENT_REMAINING_BUDGET')
    verify_archive();activity=Activity(case);activity.owner_ready_at=owner_ready_at;evidence=None;container=None
    print('CASE '+case+'; this run executes ONE case only',flush=True)
    log_fd=os.open(directory/('case-'+str(index+1)+'-producer-private.log'),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    process=subprocess.Popen([sys.executable,'-B',str(ARCHIVE),'--run-one-window'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,process_group=0)
    selector=selectors.DefaultSelector();buffers={};total=0;started=time.monotonic();complete=False;last_reminder=started
    for stream in (process.stdout,process.stderr):os.set_blocking(stream.fileno(),False);selector.register(stream,selectors.EVENT_READ);buffers[stream.fileno()]=bytearray()
    selector.register(sys.stdin,selectors.EVENT_READ)
    try:
        while any(key.fileobj is not sys.stdin for key in selector.get_map().values()):
            need(time.monotonic()<deadline and time.monotonic()-started<ROUND_SECONDS,'SESSION_OR_ROUND_DEADLINE')
            wall=datetime.now(timezone.utc)
            if owner_ready_at is not None and activity.open and activity.done is None and wall>=activity.right:
                raise ValueError('DONE_NOT_RECEIVED_BEFORE_WINDOW_END_NO_AUTOMATIC_RETRY')
            if time.monotonic()-last_reminder>=30:
                if activity.open and activity.done is None:
                    seconds=max(0,int((activity.right-wall).total_seconds()))
                    print('\aWINDOW OPEN: SSH in the second PowerShell, then type done HERE. Remaining seconds: '+str(seconds),flush=True)
                elif activity.done is not None:
                    print('Done recorded. Waiting for window closure and CPU result; do nothing else.',flush=True)
                else:print('Waiting for window opening. Do NOT make the test SSH login yet.',flush=True)
                last_reminder=time.monotonic()
            for key,_ in selector.select(.2):
                if key.fileobj is sys.stdin:
                    line=sys.stdin.readline()
                    need(line!='','TERMINAL_INPUT_CLOSED')
                    command=line.strip().lower()
                    if command=='stop':raise ValueError('OWNER_STOP')
                    try:
                        if owner_ready_at is not None:need(command=='done','DONE_ONLY_AFTER_SSH_SUCCESS')
                        activity.command(command,datetime.now(timezone.utc));print('Done recorded. Do nothing else; wait for the result.',flush=True)
                    except ValueError:
                        if owner_ready_at is None:activity.invalid=True
                        print('Not recorded. For this single case, type done AFTER SSH succeeds during WINDOW OPEN, or stop.',flush=True)
                    continue
                chunk=os.read(key.fd,4096)
                if not chunk:selector.unregister(key.fileobj);continue
                total+=len(chunk);need(total<=2*1024*1024,'PRODUCER_OUTPUT_CAP');os.write(log_fd,chunk)
                if key.fileobj is not process.stdout:continue
                buffers[key.fd].extend(chunk)
                while b'\n' in buffers[key.fd]:
                    raw,_,remaining=buffers[key.fd].partition(b'\n');buffers[key.fd]=bytearray(remaining)
                    text=raw.decode('utf-8')
                    if text.startswith('EVIDENCE_DIRECTORY='):evidence=owned_evidence(text.split('=',1)[1])
                    elif text.startswith('WINDOW_START_UTC='):activity.left=stamp(text.split('=',1)[1]);print('Window opens at Bangkok '+activity.left.astimezone(timezone(timedelta(hours=7))).strftime('%H:%M:%S'),flush=True)
                    elif text.startswith('WINDOW_END_UTC='):activity.right=stamp(text.split('=',1)[1]);print('Window closes at Bangkok '+activity.right.astimezone(timezone(timedelta(hours=7))).strftime('%H:%M:%S'),flush=True)
                    elif text.startswith('CONTAINER='):
                        container=text.split('=',1)[1];need(evidence is not None and container=='edrxdr-dfp-shadow-'+evidence.name.rsplit('-',1)[-1],'UNEXPECTED_NEW_CONTAINER')
                    elif text.startswith('STAGE=WINDOW_OPEN'):
                        activity.open_window();print('\a\aWINDOW OPEN NOW: in the SECOND PowerShell run ssh saiuser@172.16.30.147 ONCE. After login succeeds, return HERE and type done.',flush=True)
                        print('No start command is needed. Do not send any password into this coordinator. Type stop to stop.',flush=True)
                    # Receipt JSON, scores, paths and errors remain in private log only.
        code=process.wait(timeout=2);need(code==0 and evidence is not None,'ORIGINAL_ROUND_STOPPED')
        receipt,digest=read_receipt(evidence/'receipt.json')
        need(receipt.get('status') in ('NO_ELIGIBLE_CURRENT_ACCOUNT_RECORDS_NO_MODEL_RUN','ONE_NEW_AUTH_WINDOW_NATIVE_MORPHEUS_CPU_SHADOW_VERIFIED'),'ROUND_RECEIPT_SCOPE')
        record=activity.summary();record.update(original_evidence_directory=str(evidence),receipt_sha256=digest,source_result=receipt['status'],model_executed=receipt.get('model_executed') is True,source_coverage_accepted=False,quality_accepted=False)
        write_new(directory/('case-'+str(index+1)+'-activity-private.json'),record)
        complete=True;return record
    finally:
        selector.close();os.close(log_fd)
        if not complete:cleanup_child(process,evidence,container)
        process.stdout.close();process.stderr.close()

def authorize_journal_read():
    # Refresh only the owner's sudo authentication cache BEFORE a source window.
    # sudo handles its hidden terminal prompt; no password is captured or stored here.
    print('JOURNAL_ACCESS_AUTHENTICATION_BEFORE_NEXT_WINDOW; enter sudo password locally if asked',flush=True)
    result=subprocess.run(['sudo','-v'],timeout=60)
    need(result.returncode==0,'JOURNAL_ACCESS_AUTHENTICATION_FAILED')

def wait_for_owner_ready():
    print('Open a SECOND PowerShell window but do NOT make the test SSH login yet.',flush=True)
    print('Type ready HERE when you can watch both windows. Type stop to cancel. No source/model round starts before ready.',flush=True)
    while True:
        choice=input().strip().lower()
        if choice=='stop':return None
        if choice=='ready':return datetime.now(timezone.utc)
        print('Only ready or stop is needed here. No round has started.',flush=True)

def execute(ack_key,ack_journal):
    need(ack_key and ack_journal,'EXPLICIT_SCOPE_ACKNOWLEDGEMENTS_REQUIRED')
    need(sys.platform.startswith('linux'),'LINUX_VM_REQUIRED')
    import pwd,fcntl,shutil
    need(sys.platform.startswith('linux') and os.getuid()==os.geteuid()!=0 and pwd.getpwuid(os.getuid()).pw_name=='saiuser' and socket.gethostname().split('.')[0]=='oa-hgx-h100-bu-02' and sys.stdin.isatty(),'EXPECTED_VM_USER_AND_INTERACTIVE_TERMINAL')
    verify_archive();os.umask(0o077)
    need(BASE.resolve()==BASE and BASE.is_dir() and BASE.stat().st_uid==os.getuid() and not BASE.stat().st_mode&0o022 and shutil.disk_usage(BASE).free>=10*1024**3,'PRIVATE_ROOT_OR_DISK')
    owner_ready_at=wait_for_owner_ready()
    if owner_ready_at is None:return {'status':'CANCELLED_BEFORE_ANY_OBSERVATION_OR_MODEL_RUN'}
    lock=os.open(BASE/'.dfp-controlled-session.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    info=os.fstat(lock);need(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600,'SESSION_LOCK_OWNER')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    directory=Path(tempfile.mkdtemp(prefix='dfp-single-login-session-',dir=BASE))
    print('PRIVATE_SESSION_DIRECTORY '+str(directory),flush=True)
    start=time.monotonic();deadline=start+MAX_SECONDS;results=[];failure=None
    write_new(directory/'scope-private.json',{'schema':'controlled-session-runtime-1','started_at_utc':utc_now(),'maximum_seconds':MAX_SECONDS,'maximum_cases':1,'maximum_cpu_inference_calls':2,'local_hmac_key_read_approved':True,'bounded_local_journal_message_read_approved':True,'new_training':False,'runtime_change':False,'response':False})
    try:
        need(deadline-time.monotonic()>=ROUND_SECONDS+60,'INSUFFICIENT_REMAINING_BUDGET')
        authorize_journal_read()
        result=round_once('ordinary-login',1,directory,deadline,owner_ready_at);results.append(result)
        if not result['owner_activity_record_complete']:failure='OWNER_ACTIVITY_UNCONFIRMED'
    except BaseException as error:
        failure=str(error) if type(error) is ValueError and re.fullmatch('[A-Z0-9_]+',str(error)) else type(error).__name__
    finally:os.close(lock)
    report={'status':'SINGLE_LOGIN_CASE_RECORDED_PENDING_SOURCE_ACTION_REVIEW' if len(results)==1 and failure is None else 'CONTROLLED_SESSION_INCOMPLETE_NO_AUTOMATIC_RETRY','completed_cases':len(results),'owner_activity_confirmed_cases':sum(r['owner_activity_record_complete'] for r in results),'scored_windows':sum(r['model_executed'] for r in results),'maximum_inference_calls':2*sum(r['model_executed'] for r in results),'failure_code':failure,'elapsed_seconds':round(time.monotonic()-start,3),'model_scores_displayed':False,'controlled_action_delivery_independently_verified':False,'maximum_cases':1,'new_training':False,'threshold_selected':False,'attack_labels_created':False,'coverage_or_quality_accepted':False,'bert_replaced':False,'automated_response':False,'final_holdout_opened':False,'private_session_directory':str(directory)}
    write_new(directory/'aggregate-report.json',report);return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-approved-single-login',action='store_true');parser.add_argument('--acknowledge-existing-key-and-weights',action='store_true');parser.add_argument('--acknowledge-local-journal-read',action='store_true');parser.add_argument('--offline-check',action='store_true')
    args=parser.parse_args()
    if args.run_approved_single_login:result=execute(args.acknowledge_existing_key_and_weights,args.acknowledge_local_journal_read)
    elif args.offline_check:result=verify_archive()
    else:result={'status':'PREVIEW_ONLY_NO_VM_READS_OR_ACTIONS','proposed_maximum_seconds':1200,'maximum_cases':1,'real_execution_requires_separate_owner_approval':True,'cpu_only':True,'new_training':False,'automated_response':False}
    print(json.dumps(result,sort_keys=True))
if __name__=='__main__':
    try:main()
    except Exception:raise SystemExit('CONTROLLED_SESSION_STOP; private details withheld; retain evidence; no automatic retry') from None
