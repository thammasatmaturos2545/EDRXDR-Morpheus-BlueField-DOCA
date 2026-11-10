"""Operator-approved passive source only. Default verifies source and previews.

Execution must already be an ordinary owner process with temporary journal group,
NoNewPrivs=1 and zero capabilities. This script never invokes sudo/setpriv.
"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,faulthandler,hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,time
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
BASE=Path('/mnt/nexus-copilot-mQTssj')
REPO=Path('/home/saiuser/EDRXDR-Morpheus')
KEY=Path('/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd/source-refs-private.key')
BINDING=BASE/'dfp-model-binding-ypgy8kyc/binding-private.json'
BINDING_SHA='81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d'

def sha(raw):return hashlib.sha256(raw).hexdigest()
def need(ok):
    if not ok:raise ValueError('PASSIVE_SOURCE_CONTRACT_REJECTED')
def load_contract():
    import passive_source_contract as contract
    globals().update({name:getattr(contract,name) for name in ('LIMITS','schedule','stamp','guard','query_due')})
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def write_new(p,value):
    raw=canonical(value)+b'\n'
    with p.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    return sha(raw)

def verify_sources():
    pins=json.loads((ROOT/'candidate-sha256.json').read_bytes());total=0
    for name,digest in pins.items():
        rel=Path(name);p=ROOT/rel
        need(not rel.is_absolute() and '..' not in rel.parts and p.resolve()==p and p.is_file() and not p.is_symlink())
        need(p.stat().st_size<=1024*1024);raw=p.read_bytes();total+=len(raw)
        need(total<=3*1024*1024 and sha(raw)==digest)
    return sha((ROOT/'candidate-sha256.json').read_bytes())

def private_read(p,cap):
    need(p.resolve()==p)
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        info=os.fstat(f.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600 and info.st_size<=cap)
        raw=f.read(cap+1);need(len(raw)<=cap)
    return raw

def privilege_ok(text,journal_gid,groups):
    need(journal_gid in groups)
    need(re.search(r'^NoNewPrivs:\s+1$',text,re.M) is not None)
    for field in ('CapEff','CapPrm','CapBnd'):
        need(re.search(r'^'+field+r':\s+0+$',text,re.M) is not None)

def state():
    git=subprocess.check_output(['git','status','--porcelain=v1','--untracked-files=all'],cwd=REPO,timeout=15,env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,timeout=15)
    # Read-only local user bus; do not export environment/credentials.
    uid=os.getuid();env={**os.environ,'XDG_RUNTIME_DIR':f'/run/user/{uid}',
        'DBUS_SESSION_BUS_ADDRESS':f'unix:path=/run/user/{uid}/bus'}
    units=subprocess.check_output(['systemctl','--user','show','nexus-all-events-prod-3006.service','nexus-live-indexer.service',
        '--no-pager','-p','Id','-p','ActiveState','-p','SubState','-p','WorkingDirectory'],timeout=15,env=env)
    return sha(git+b'\0'+head+b'\0'+units)

def execute():
    import fcntl,grp,pwd,resource,socket
    source_pin=verify_sources();os.umask(0o077)
    need(sys.platform.startswith('linux') and os.getuid()==os.geteuid()!=0 and sys.stdin.isatty())
    need(pwd.getpwuid(os.getuid()).pw_name=='saiuser' and socket.gethostname().split('.')[0]=='oa-hgx-h100-bu-02')
    for name in ('/usr/bin/python3','/usr/bin/setpriv','/usr/bin/journalctl'):
        info=Path(name).resolve(strict=True).stat()
        need(stat.S_ISREG(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022)
    privilege_ok(Path('/proc/self/status').read_text(),grp.getgrnam('systemd-journal').gr_gid,set(os.getgroups())|{os.getgid()})
    need(shutil.disk_usage(BASE).free>=LIMITS['minimum_free_bytes']+2*LIMITS['maximum_state_bytes'])
    lockfd=os.open(BASE/'.dfp-passive-source.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    info=os.fstat(lockfd);need(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1 and stat.S_IMODE(info.st_mode)==0o600)
    fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    try:
        write_new(ROOT/'approved-source-attempt-private.json',{'started_at_utc':datetime.now(timezone.utc).isoformat(),'source_manifest_sha256':source_pin})
        return collect(source_pin)
    finally:os.close(lockfd)

def collect(source_pin):
    import pwd,resource
    resource.setrlimit(resource.RLIMIT_AS,(512*1024**2,2*1024**3));resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    faulthandler.dump_traceback_later(1850,exit=True)
    for folder in (ROOT/'foundation',ROOT/'corrected',ROOT):sys.path.insert(0,str(folder))
    from acquisition_boundary import build_query,validate_capture
    from journal_acquisition import bounded_capture
    from journal_core import token
    from store import mac
    from ordered_adapter import prepare_batch
    from stream_core import digest
    from private_store import PrivateStore
    from poll_transaction import PollStream
    from raw_poll_adapter import RawPollAdapter,ENDPOINT_NAMESPACE,ACCOUNT_NAMESPACE
    out=Path(tempfile.mkdtemp(prefix='dfp-passive-four-source-',dir=BASE));print('PRIVATE_SOURCE_RUN '+str(out),flush=True)
    phase='initial_guards';wrapper=None;key=None;began=datetime.now(timezone.utc);mono=time.monotonic()
    plan=schedule(began.isoformat());write_new(out/'schedule-private.json',plan)
    boot_path=Path('/proc/sys/kernel/random/boot_id')
    def now():return datetime.now(timezone.utc).isoformat()
    def check():
        guard(plan,now(),time.monotonic()-mono,stop=os.path.lexists(out/'STOP') or os.path.lexists(ROOT/'STOP'))
        need(boot_path.read_text().strip().replace('-','')==boot)
        need(shutil.disk_usage(BASE).free>=LIMITS['minimum_free_bytes']+2*LIMITS['maximum_state_bytes'])
    try:
        before=state();boot=boot_path.read_text().strip().replace('-','')
        need(re.fullmatch('[a-f0-9]{32}',boot))
        phase='existing_reference_binding'
        raw_binding=private_read(BINDING,2*1024*1024);need(sha(raw_binding)==BINDING_SHA)
        binding=json.loads(raw_binding);key=private_read(KEY,32);need(len(key)==32)
        endpoint=token(key,'endpoint',ENDPOINT_NAMESPACE)
        subject=token(key,'account',endpoint,ACCOUNT_NAMESPACE,pwd.getpwuid(os.getuid()).pw_name)
        need(sum(m['subject_ref']==subject for m in binding['models'])==1)
        need(binding['feature_contract']=='linux-journal-auth-observed-counts-engineering-0')
        need(binding['ordered_features']==['ssh_auth_success','ssh_auth_failure','pam_session_open','pam_session_close','pam_auth_failure','sudo_invocation'])
        del raw_binding,binding
        phase='timestamp_only_access_probe'
        prefix=['/usr/bin/python3','-I','-B',str(ROOT/'corrected/journal_exec.py')]
        probe=bounded_capture(prefix+['/usr/bin/journalctl','--no-pager','--quiet','--boot='+boot,'--lines=1','--output=json','--output-fields=__REALTIME_TIMESTAMP'])
        need(bool(probe.strip()));del probe
        partition=mac(key,'passive_source_partition',out.name,source_pin)
        config=dict(schema='dfp-normalized-poll-scope-offline-1',stream_partition_ref=partition,
            endpoint_ref=endpoint,cohort_refs=[subject],boot_ref=mac(key,'raw_poll_boot',boot),
            initial_cursor_ref=mac(key,'passive_source_initial_checkpoint',out.name),
            initial_query_start_utc=plan['start_utc'],lateness_seconds=30,maximum_polls=60,maximum_query_seconds=1800)
        write_new(out/'scope-private.json',config)
        initial=prepare_batch([],digest([]),partition,endpoint,[subject],0)['source_ref']
        dbdir=out/'store';dbdir.mkdir(mode=0o700)
        wrapper=PrivateStore(str(dbdir),initial,limits=dict(events=1000,deliveries=60000,outbox=4,pending=4),
            max_state_bytes=LIMITS['maximum_state_bytes'],min_free_bytes=LIMITS['minimum_free_bytes'])
        poller=PollStream(wrapper.store,config);adapter=RawPollAdapter(poller)
        from passive_source_loop import drive
        poll_number=0;last_progress=0
        def wait():
            nonlocal last_progress
            check();elapsed=time.monotonic()-mono
            if elapsed-last_progress>=30:
                print('WAIT_PASSIVE_SOURCE seconds='+str(int(elapsed)),flush=True);last_progress=elapsed
            time.sleep(.5)
        def read_apply(start,end):
            nonlocal phase,poll_number
            check();phase='bounded_half_open_acquisition'
            need(poll_number<60);spec=build_query(start,end,boot)
            raw=bounded_capture(prefix+spec['args']);observed=now();check()
            validate_capture(spec,raw)
            phase='atomic_normalized_poll'
            wrapper.verify_identity()
            counts=adapter.apply(raw,key=key,query_start_utc=start,query_end_utc=end,observed_at_utc=observed,
                expected_boot=boot,acquisition=dict(success=True,stderr_clean=True,truncated=False))
            del raw
            wrapper.verify_identity();poll_number+=1
            summary=adapter.summary()
            write_new(out/f'poll-{poll_number:02d}-aggregate.json',dict(counts=counts,summary=summary))
            print('PASSIVE_POLL number=%d returned=%d unique_total=%d closed_observed_windows=%d'%(
                poll_number,counts['returned_rows'],summary['raw_source_identities'],summary['outbox_items']),flush=True)
        drive(plan,now_utc=now,elapsed=lambda:time.monotonic()-mono,
            stopped=lambda:os.path.lexists(out/'STOP') or os.path.lexists(ROOT/'STOP'),wait=wait,read_apply=read_apply)
        phase='final_binding_and_state_guards'
        check();need(state()==before and verify_sources()==source_pin)
        need(sha(private_read(BINDING,2*1024*1024))==BINDING_SHA and private_read(KEY,32)==key)
        report=dict(adapter.summary());report.update(status='BOUNDED_PASSIVE_SOURCE_COMPLETE_NOT_QUALITY_ACCEPTANCE',schedule=plan,
            elapsed_seconds=round(time.monotonic()-mono,3),
            real_journal_query_executed=True,reference_key_read_in_memory=True,weights_read=False,
            physical_endpoint_identity_verified=False,account_identity_accepted=False,
            baseline_accepted=False,quality_accepted=False,training_performed=False,gpu_used=False,
            automated_response_allowed=False,existing_git_and_selected_services_preserved=True,
            temporary_journal_group_only=True,continuous_service_installed=False)
        wrapper.close();wrapper=None;key=None
        need(not any(p.name in ('state.sqlite-journal','state.sqlite-wal','state.sqlite-shm') for p in dbdir.iterdir()))
        report['state_sha256']=sha(private_read(dbdir/'state.sqlite',LIMITS['maximum_state_bytes']))
        write_new(out/'summary.json',report);print(json.dumps(report,indent=2),flush=True)
    except BaseException as exc:
        summary=None
        try:
            if wrapper is not None:summary=wrapper.store.summary()
        except Exception:pass
        report=dict(status='STOP_PASSIVE_SOURCE_PRESERVE_STATE_NO_RETRY',phase=phase,error_type=type(exc).__name__,
            ledger_summary=summary,private_details_suppressed=True,no_automatic_retry=True,
            commit_may_already_have_occurred=True,model_calls=0,network_writes=0)
        write_new(out/'stopped-summary.json',report);print(json.dumps(report,indent=2),flush=True)
        raise SystemExit(1)
    finally:
        key=None
        if wrapper is not None:wrapper.close()
        faulthandler.cancel_dump_traceback_later()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--execute-approved-passive-source',action='store_true')
    parser.add_argument('--acknowledge-temporary-journal-group-and-reference-key',action='store_true');args=parser.parse_args()
    try:
        verify_sources();load_contract()
        if args.execute_approved_passive_source:
            need(args.acknowledge_temporary_journal_group_and_reference_key);execute()
        else:
            verify_sources()
            print(json.dumps(dict(status='PASSIVE_SOURCE_PREVIEW_ONLY',limits=LIMITS,
                temporary_journal_group_required=True,persistent_group_changes=False,
                reference_key_and_binding_read_on_execution=True,weights_read=False,
                collector_soft_as_mib=512,journal_child_as_mib=2048,internal_emergency_exit_seconds=1850,
                required_context='ordinary owner; NoNewPrivs=1; CapEff/CapPrm/CapBnd=0',
                source_programs=['sshd','sshd-session','sudo','su','login'],
                actions_required='none; passive only; no extra SSH/sudo test action',
                source_coverage_accepted=False,execution_authorized=False,collector_started=False),indent=2))
    except Exception as exc:
        print(json.dumps(dict(status='PASSIVE_SOURCE_PREFLIGHT_STOP',error_type=type(exc).__name__,details_suppressed=True,no_automatic_retry=True)))
        raise SystemExit(1)
