"""One approved <=20 minute source/action check. No inference/training/GPU."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,hmac,json,os,re,shutil,signal,sqlite3,subprocess,sys,tempfile,time
from controlled_core import MAX_SECONDS,canonical,need,query_args,action_flags,early_finish

PARENT=Path('/mnt/nexus-copilot-mQTssj')
KEY=Path('/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd/source-refs-private.key')
BINDING=Path('/mnt/nexus-copilot-mQTssj/dfp-model-binding-ypgy8kyc/binding-private.json')
BINDING_SHA='81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d'
PHASE='initial'

def private_read(path,cap):
    import stat
    need(path.resolve()==path)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and a.st_nlink==1 and stat.S_IMODE(a.st_mode)==0o600 and a.st_size<=cap)
        raw=os.read(fd,cap+1);b=os.fstat(fd)
        need((a.st_ino,a.st_size,a.st_mtime_ns)==(b.st_ino,b.st_size,b.st_mtime_ns) and len(raw)<=cap)
        return raw
    finally:os.close(fd)

def new(path,value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(canonical(value));f.flush();os.fsync(f.fileno())

def atomic(path,value):
    temporary=path.with_name(path.name+'.pending')
    new(temporary,value);temporary.replace(path)

def session_dir(value):
    p=Path(value);need(p.resolve()==p and p.parent==PARENT and p.name.startswith('dfp-controlled20-session-'))
    import stat
    m=p.stat();need(stat.S_ISDIR(m.st_mode) and m.st_uid==os.getuid() and stat.S_IMODE(m.st_mode)==0o700)
    return p

def process_birth(pid):
    need(type(pid) is int and pid>0)
    return (Path('/proc')/str(pid)/'stat').read_bytes().rsplit(b')',1)[1].split()[19].decode()

def bounded(args,timeout=20,cap=16*1024*1024):
    import selectors
    p=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ);chunks=[];size=0;start=time.monotonic()
    try:
        while sel.get_map():
            need(time.monotonic()-start<=timeout)
            for key,_ in sel.select(0.2):
                block=os.read(key.fileobj.fileno(),65536)
                if not block:sel.unregister(key.fileobj);continue
                size+=len(block);need(size<=cap);chunks.append(block)
        need(p.wait(timeout=2)==0)
        return b''.join(chunks)
    finally:
        sel.close()
        if p.poll() is None:p.kill();p.wait(timeout=5)
        p.stdout.close()

def child_args(uid,gid,groups,python,script,out):
    need(type(uid) is int and uid>0 and type(gid) is int and gid>=0)
    need(type(groups) is list and groups and all(type(x) is int and x>=0 for x in groups))
    return ['sudo','-n','/usr/bin/setpriv','--reuid='+str(uid),'--regid='+str(gid),
        '--groups='+','.join(map(str,sorted(set(groups)))),'--inh-caps=-all','--ambient-caps=-all',
        '--bounding-set=-all','--no-new-privs',python,'-B',script,'--collect','--session',str(out)]

def verify_package():
    base=Path(__file__).resolve().parent
    pins=json.loads((base/'SHA256.json').read_bytes())
    for n,h in pins.items():
        need(Path(n).name==n and hashlib.sha256((base/n).read_bytes()).hexdigest()==h)
    return base

def start():
    global PHASE
    import pwd,grp,fcntl
    need(sys.platform.startswith('linux') and os.getuid()==os.geteuid()!=0 and pwd.getpwuid(os.getuid()).pw_name=='saiuser')
    need(sys.stdin.isatty())
    base=verify_package();os.umask(0o077)
    need(Path('/usr/bin/setpriv').is_file() and Path('/usr/bin/true').is_file())
    need(shutil.disk_usage(PARENT).free>=10*1024**3)
    # Lock this package's purpose; do not edit account group membership or units.
    state=PARENT/'dfp-controlled20-state'
    state.mkdir(mode=0o700,exist_ok=True);need(state.resolve()==state)
    import stat
    sm=state.stat();need(sm.st_uid==os.getuid() and stat.S_IMODE(sm.st_mode)==0o700)
    fd=os.open(state/'round.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    meta=os.fstat(fd);need(stat.S_ISREG(meta.st_mode) and meta.st_uid==os.getuid() and meta.st_nlink==1 and stat.S_IMODE(meta.st_mode)==0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print('Authenticate sudo locally if asked. Password is not read by this script.',flush=True)
        PHASE='sudo_authentication_before_capture'
        need(subprocess.run(['sudo','-v'],timeout=120).returncode==0)
        groups=[grp.getgrnam('systemd-journal').gr_gid]
        out=Path(tempfile.mkdtemp(prefix='dfp-controlled20-session-',dir=PARENT))
        new(out/'plan.json',{'schema':'dfp-controlled20-plan-1','uid':os.getuid(),'gid':os.getgid(),
            'maximum_seconds':MAX_SECONDS,'action':'one SSH plus one sudo /usr/bin/true','models_allowed':False})
        args=child_args(os.getuid(),os.getgid(),groups,sys.executable,str(base/'session.py'),out)
        print('PRIVATE_SESSION',str(out),flush=True)
        PHASE='temporary_reader_privilege_drop'
        result=subprocess.run(args,timeout=MAX_SECONDS+90)
        need(result.returncode==0)
    finally:os.close(fd)

def collect(value):
    global PHASE
    import pwd,resource,faulthandler
    from journal_core import token
    from store import Store
    os.umask(0o077);faulthandler.dump_traceback_later(MAX_SECONDS+45,exit=True)
    need(os.getuid()==os.geteuid()!=0)
    PHASE='reader_privilege_guards'
    # The reader must remain an ordinary user with no privilege-gaining path.
    status=Path('/proc/self/status').read_text()
    need(re.search(r'^NoNewPrivs:\s+1$',status,re.M) is not None)
    for field in ('CapEff','CapPrm','CapBnd'):
        need(re.search(r'^'+field+r':\s+0+$',status,re.M) is not None)
    resource.setrlimit(resource.RLIMIT_AS,(512*1024*1024,512*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    out=session_dir(value);plan=json.loads(private_read(out/'plan.json',16384))
    need(plan['uid']==os.getuid() and plan['maximum_seconds']==MAX_SECONDS and plan['models_allowed'] is False)
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')
    PHASE='journal_access_metadata_probe'
    probe=bounded(['journalctl','--system','--no-pager','--quiet','--boot='+boot,'--lines=1','--output=json','--output-fields=__REALTIME_TIMESTAMP'])
    need(bool(probe.strip()))
    PHASE='existing_experiment_reference_binding'
    key=private_read(KEY,32);need(len(key)==32)
    binding_raw=private_read(BINDING,2*1024*1024);need(hashlib.sha256(binding_raw).hexdigest()==BINDING_SHA)
    models=json.loads(binding_raw)['models'];principal=pwd.getpwuid(os.getuid()).pw_name
    endpoint=token(key,'endpoint','agent003-private-candidate-source-not-physical-identity')
    subject=token(key,'account',endpoint,'linux-account-namespace-unverified',principal)
    need(sum(m['subject_ref']==subject for m in models)==1)
    begin=datetime.now(timezone.utc);mono=time.monotonic();deadline=mono+MAX_SECONDS
    new(out/'ready.json',{'started_at_utc':begin.isoformat(),'deadline_epoch':begin.timestamp()+MAX_SECONDS,'uid':os.getuid(),
        'collector_pid':os.getpid(),'collector_starttime':process_birth(os.getpid())})
    store=Store(out/'observations-private.sqlite')
    page_size=store.db.execute('PRAGMA page_size').fetchone()[0]
    store.db.execute('PRAGMA max_page_count=%d'%(64*1024**2//page_size))
    report={'status':'OBSERVING','maximum_seconds':MAX_SECONDS,'observation_started_utc':begin.isoformat(),'new_collection_started':True,
        'raw_messages_saved':False,'experiment_reference_key_read_in_memory':True,'other_keys_read':False,
        'model_invocations':0,'training_performed':False,'gpu_used':False,'source_coverage_accepted':False,
        'quality_accepted':False,'threshold_selected':False,'automated_response_allowed':False,'existing_services_changed':False}
    report.update(physical_endpoint_identity_verified=False,account_identity_accepted=False)
    report.update(final_holdout_opened=False,bert_replaced=False,baseline_accepted=False)
    report.update(source_type='linux_system_journal',wazuh_or_kafka_path_verified=False)
    print('READY_FOR_TEST: in SECOND PowerShell copy this ONE command:',flush=True)
    print('ssh -t saiuser@172.16.30.147 "python3 -B '+str(Path(__file__).resolve())+' --do-action --session '+str(out)+'"',flush=True)
    print('No done input is needed. Keep this first window open; auto-stop within 20 minutes.',flush=True)
    failed=None;flags={};receipt=None;ended_early=False
    try:
        while time.monotonic()<deadline:
            PHASE='capture_resource_guards'
            elapsed=time.monotonic()-mono;now=datetime.now(timezone.utc)
            need(abs((now-begin).total_seconds()-elapsed)<=5)
            need(shutil.disk_usage(out).free>=10*1024**3)
            need(sum(p.stat().st_size for p in out.iterdir() if p.is_file())<64*1024**2)
            need(store.db.execute('SELECT COUNT(*) FROM records').fetchone()[0]<2000)
            PHASE='bounded_journal_query'
            raw=bounded(query_args(begin.timestamp(),min(now.timestamp(),begin.timestamp()+MAX_SECONDS),boot))
            need(len(raw.splitlines())<=2000)
            PHASE='normalized_projection_transaction'
            store.apply(raw,key,{subject},begin,now,dict(observed_at_utc=now.isoformat(),elapsed_monotonic_seconds=elapsed))
            flags=action_flags(raw,principal)
            if (out/'action-result.json').exists():receipt=json.loads(private_read(out/'action-result.json',16384))
            report.update(seconds_observed=round(elapsed,3),**store.summary())
            atomic(out/'receipt.json',report)
            print('PROGRESS seconds=%d records=%d SSH_matches=%d sudo_true_matches=%d'%(elapsed,report['records_preserved'],flags['ssh_success'],flags['sudo_true']),flush=True)
            if early_finish(flags,receipt,now.timestamp(),elapsed):ended_early=True;break
            time.sleep(max(0,min(30,deadline-time.monotonic())))
    except BaseException as e:failed=type(e).__name__
    finally:
        report.update(status='CONTROLLED_SOURCE_CHECK_COMPLETE_NOT_QUALITY_ACCEPTANCE' if failed is None else 'CONTROLLED_SOURCE_CHECK_STOPPED_INCOMPLETE',
            observation_finished_utc=datetime.now(timezone.utc).isoformat(),
            failure_type=failed,failure_phase=PHASE if failed else None,seconds_observed=round(min(time.monotonic()-mono,MAX_SECONDS),3),
            ended_early_after_matching_closed_window=ended_early,
            source_format_counts={k:v for k,v in flags.items() if k!='latest_matching_time'},
            action_receipt_present=receipt is not None,sudo_true_exit_success=receipt is not None and receipt.get('exit_code')==0,
            causal_session_link_independently_verified=False,attack_or_benign_reference_label_created=False,
            collection_result='action_receipt_and_formats_observed' if receipt and receipt.get('exit_code')==0 and flags.get('ssh_success',0)>0 and flags.get('sudo_true',0)>0 else 'actions_not_fully_observed',
            private_output=str(out),**store.summary())
        store.close()
        report['observation_db_sha256']=hashlib.sha256(private_read(out/'observations-private.sqlite',64*1024**2)).hexdigest()
        atomic(out/'receipt.json',report)
        new(out/'closed.json',{'closed_at_utc':datetime.now(timezone.utc).isoformat(),'status':report['status']})
        new(out/'receipt-SHA256.json',{'receipt.json':hashlib.sha256(private_read(out/'receipt.json',65536)).hexdigest()})
        print(json.dumps(report,sort_keys=True),flush=True)
        print('RECEIPT_SHA256',hashlib.sha256(private_read(out/'receipt.json',65536)).hexdigest(),flush=True)
        faulthandler.cancel_dump_traceback_later()
    need(failed is None)

def action(value):
    global PHASE
    PHASE='approved_action_once_guard'
    import pwd
    verify_package()
    need(os.getuid()==os.geteuid()!=0 and pwd.getpwuid(os.getuid()).pw_name=='saiuser' and sys.stdin.isatty())
    out=session_dir(value);ready=json.loads(private_read(out/'ready.json',16384))
    need(ready['uid']==os.getuid() and datetime.now(timezone.utc).timestamp()<=ready['deadline_epoch'])
    need(not (out/'closed.json').exists())
    os.kill(ready['collector_pid'],0)
    need(process_birth(ready['collector_pid'])==ready['collector_starttime'])
    need('SSH_CONNECTION' in os.environ)  # No connection value is read or stored.
    new(out/'action-once.json',{'action':'sudo /usr/bin/true','started_at_utc':datetime.now(timezone.utc).isoformat()})
    print('Running the approved sudo /usr/bin/true once. Enter sudo password locally if asked.',flush=True)
    result=subprocess.run(['sudo','/usr/bin/true'],timeout=120)
    atomic(out/'action-result.json',{'action':'sudo /usr/bin/true','exit_code':result.returncode,
        'finished_at_utc':datetime.now(timezone.utc).isoformat(),'uid':os.getuid(),
        'ssh_session_environment_present':True,'attack_or_benign_label_created':False})
    print('ACTION_FINISHED. No done input is needed; watch the first window.',flush=True)
    need(result.returncode==0)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--start-approved-session',action='store_true');g.add_argument('--collect',action='store_true');g.add_argument('--do-action',action='store_true')
    p.add_argument('--session');args=p.parse_args()
    try:
        if args.start_approved_session:start()
        elif args.collect:collect(args.session)
        else:action(args.session)
    except Exception as e:
        print(json.dumps({'status':'CONTROLLED_SESSION_STOP','phase':PHASE,'exception_type':type(e).__name__,'details_withheld':True,'automatic_retry':False}),flush=True)
        raise SystemExit(1)
