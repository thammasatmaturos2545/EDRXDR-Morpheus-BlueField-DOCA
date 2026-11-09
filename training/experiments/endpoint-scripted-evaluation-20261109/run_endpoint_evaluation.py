"""Scratch-only controlled evaluation. No process signals, models, services or publication."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,fcntl,hashlib,json,os,pwd,secrets,select,shutil,socket,stat,subprocess,sys,tempfile,time
from endpoint_eval_contract import schedule,summarize,need
from endpoint_lab_rule_20261106 import Rule
from endpoint_lab_linux_20261106 import Watch
ROOT=Path(__file__).resolve().parent
LAB=Path('/mnt/nexus-copilot-mQTssj/endpoint-evaluation-lab-mjuuxsuz')
os.umask(0o077)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
WRITTEN_BYTES=0
def write_bytes(p,raw):
    global WRITTEN_BYTES
    need(WRITTEN_BYTES+len(raw)<=16*1024*1024,'TOTAL_FILE_BYTE_BOUND')
    with p.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    WRITTEN_BYTES+=len(raw)
    return sha(raw)
def save(p,value):
    return write_bytes(p,canonical(value)+b'\n')
def check_sources():
    prep=json.loads((ROOT/'preparation.json').read_bytes())
    for name,digest in prep['source_sha256'].items():
        need(Path(name).name==name,'SOURCE_NAME')
        p=ROOT/name;need(p.is_file() and not p.is_symlink() and sha(p.read_bytes())==digest,'SOURCE_PIN')
    raw=(ROOT/'evaluation-plan.json').read_bytes();need(sha(raw)==prep['plan_sha256'],'PLAN_PIN')
    plan=json.loads(raw)
    need(plan['status']=='PREPARED_NOT_EXECUTED' and plan['proposed_endpoint_round']==prep['approved_candidate_limits'],'PLAN_SCOPE')
    return prep

def run_case(runroot,item,overall_deadline,budget):
    need(time.monotonic()+35<overall_deadline,'INSUFFICIENT_CASE_BUDGET')
    parent=runroot/('run-'+item['case_id']);parent.mkdir(mode=0o700)
    directory=parent/item['simulator_mode'];directory.mkdir(mode=0o700)
    files={}
    for i in range(12):
        name=f'sample-{i:02d}.txt';p=directory/name
        write_bytes(p,('Owned evaluation baseline '+str(i)+'\n'+'A'*128).encode())
        info=p.stat();files[name]=[info.st_dev,info.st_ino]
    nonce=secrets.token_hex(32);save(directory/'baseline.json',dict(files=files,nonce=nonce))
    # The intention ledger is outside the watched directory and frozen before GO.
    save(parent/'intent-private.json',item)
    child=watch=None;events=[];matches=[];failure=None;started=time.monotonic()
    try:
        watch=Watch(directory)
        child=subprocess.Popen([sys.executable,'-B',str(ROOT/'endpoint_lab_simulator_20261106.py'),
            '--case',item['simulator_mode'],'--directory',str(directory)],cwd=directory,
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        need(select.select([child.stdout],[],[],4)[0] and child.stdout.readline().strip()==b'READY','CHILD_READINESS')
        need(not os.path.lexists(LAB/'STOP') and not os.path.lexists(runroot/'STOP'),'STOP_BEFORE_GO')
        child.stdin.write(('GO '+nonce+'\n').encode());child.stdin.flush();child.stdin.close()
        rule=Rule(set(files));deadline=time.monotonic()+10
        while True:
            need(time.monotonic()<=min(deadline,overall_deadline),'CASE_OR_TOTAL_DEADLINE')
            need(not os.path.lexists(LAB/'STOP') and not os.path.lexists(runroot/'STOP'),'OWNER_STOP_NO_NEW_CASES')
            batch=watch.read(.05)
            need(len(events)+len(batch)<=512,'EVENT_BOUND_INCOMPLETE_NO_TRUNCATION')
            for kind,name,cookie in batch:
                observed=time.monotonic()
                need(name in files or name in {Path(n).with_suffix('.review').name for n in files},'FOREIGN_EVENT_NAME')
                event=dict(sequence=len(events),kind=kind,name=name,cookie=cookie,when=observed,
                    received_at_utc=datetime.now(timezone.utc).isoformat())
                budget[0]+=len(canonical(event));need(budget[0]<=16*1024*1024,'TOTAL_EVIDENCE_BYTE_BOUND')
                events.append(event)
                result=rule.feed(kind,name,cookie,observed)
                if result is not None:matches.append(dict(sequence=event['sequence'],decision=result))
            if child.poll() is not None and not batch:break
        need(child.returncode==0,'CHILD_EXIT')
        # Exact replay of all retained events, including the post-match tail.
        replay=Rule(set(files));again=[]
        for e in events:
            result=replay.feed(e['kind'],e['name'],e['cookie'],e['when'])
            if result is not None:again.append(dict(sequence=e['sequence'],decision=result))
        need(again==matches,'REPLAY_MISMATCH')
    except BaseException as e:
        failure=type(e).__name__+':'+(str(e) if type(e)is ValueError else 'PRIVATE_DETAILS_SUPPRESSED')
        raise
    finally:
        # Never signal a process. Existing simulator has its pinned 20-second self-alarm.
        if child is not None:
            if child.stdin is not None and not child.stdin.closed:child.stdin.close()
            if child.poll() is None:
                try:child.wait(timeout=21)
                except subprocess.TimeoutExpired:failure='CHILD_EXIT_UNVERIFIED_NO_SIGNAL'
            if child.stdout is not None:child.stdout.close()
        if watch is not None:watch.close()
        save(parent/'events-private.json',events)
        save(parent/'matches-private.json',matches)
        if failure is not None:save(parent/'incomplete-private.json',dict(status='INCOMPLETE_NOT_NEGATIVE',failure_code=failure,event_count_retained=len(events)))
    need(child is not None and child.returncode==0,'CASE_NOT_COMPLETE')
    report=dict(item,capture_complete=True,event_count=len(events),rule_matches=len(matches),
        child_return_code=child.returncode,controller_signals=0,
        processing_seconds=round(time.monotonic()-started,6),
        first_event_to_match_processing_span_seconds=(events[matches[0]['sequence']]['when']-events[0]['when']) if matches else None,
        original_source_detection_latency_seconds=None,writer_process_attributed=False,
        events_sha256=sha((parent/'events-private.json').read_bytes()),matches_sha256=sha((parent/'matches-private.json').read_bytes()))
    save(parent/'case-summary.json',report)
    return report

def execute():
    prep=check_sources()
    need(sys.platform.startswith('linux') and os.getuid()==os.geteuid()!=0
        and pwd.getpwuid(os.getuid()).pw_name=='saiuser'
        and socket.gethostname().split('.')[0]=='oa-hgx-h100-bu-02','VM_OWNER_SCOPE')
    # The relocated lab is unique to this candidate. Never adopt or overwrite an existing path.
    need(LAB.parent==Path('/mnt/nexus-copilot-mQTssj') and LAB.parent.resolve()==LAB.parent,'LAB_PARENT')
    parent=LAB.parent.stat()
    need(parent.st_uid==os.getuid() and not parent.st_mode&0o022,'LAB_PARENT_OWNER')
    need(shutil.disk_usage(LAB.parent).free>=10*1024**3,'LOW_DISK_BEFORE_LAB_CREATION')
    need(not os.path.lexists(LAB),'FRESH_LAB_REQUIRED_NO_AUTOMATIC_RETRY')
    LAB.mkdir(mode=0o700)
    save(LAB/'.scope.json',dict(schema='owned-endpoint-response-lab-1',agent_id='003',host='oa-hgx-h100-bu-02',
        purpose='controller-created-files-and-simulators-only'))
    with (LAB/'.active.lock').open('xb') as lock:lock.flush();os.fsync(lock.fileno())
    need(LAB.resolve()==LAB and LAB.is_dir() and not os.path.ismount(LAB),'LAB_SCOPE')
    s=LAB.stat();need(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700,'LAB_PRIVATE')
    marker=json.loads((LAB/'.scope.json').read_bytes())
    need(marker==dict(schema='owned-endpoint-response-lab-1',agent_id='003',host='oa-hgx-h100-bu-02',
        purpose='controller-created-files-and-simulators-only'),'LAB_MARKER')
    need(not os.path.lexists(LAB/'STOP') and shutil.disk_usage(LAB).free>=10*1024**3,'STOP_OR_LOW_DISK')
    with (ROOT/'attempt-private.json').open('x') as f:
        json.dump({'started_at_utc':datetime.now(timezone.utc).isoformat()},f);f.flush();os.fsync(f.fileno())
    fd=os.open(LAB/'.active.lock',os.O_RDONLY|os.O_NOFOLLOW)
    s=os.fstat(fd);need(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1
        and stat.S_IMODE(s.st_mode)==0o600,'LAB_LOCK')
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    runroot=Path(tempfile.mkdtemp(prefix='run-evaluation-',dir=LAB))
    print('PRIVATE_EVALUATION_RUN '+str(runroot),flush=True)
    save(runroot/'source-bindings.json',prep['source_sha256'])
    save(runroot/'scenario-ledger.json',schedule())
    rows=[];budget=[0];started=time.monotonic();deadline=started+300
    try:
        for item in schedule():
            need(shutil.disk_usage(LAB).free>=10*1024**3,'LOW_DISK')
            print('CASE '+item['case_id'],flush=True)
            rows.append(run_case(runroot,item,deadline,budget))
        import resource
        own_usage=resource.getrusage(resource.RUSAGE_SELF);child_usage=resource.getrusage(resource.RUSAGE_CHILDREN)
        report=dict(status='ENDPOINT_SCRIPTED_EVALUATION_CAPTURE_COMPLETE',**summarize(rows),
            controller_peak_rss_kib=own_usage.ru_maxrss,children_max_reported_rss_kib=child_usage.ru_maxrss,
            controller_cpu_seconds=own_usage.ru_utime+own_usage.ru_stime,children_cpu_seconds=child_usage.ru_utime+child_usage.ru_stime,
            case_reports=rows,new_baseline_files=180,evidence_event_bytes_accounted=budget[0],
            elapsed_seconds=round(time.monotonic()-started,3),controller_signals=0,model_calls=0,
            production_store_modified=False,service_or_wazuh_config_changed=False,
            source_occurrence_timestamps_measured=False,process_writer_attribution_verified=False)
        save(runroot/'public-summary.json',report)
        (ROOT/'completion-pointer-private.json').write_bytes(canonical(dict(run_directory=str(runroot),summary_sha256=sha((runroot/'public-summary.json').read_bytes()))))
        print(json.dumps(report,indent=2))
    except BaseException as e:
        save(runroot/'stopped-private.json',dict(status='STOPPED_INCOMPLETE_NO_AUTOMATIC_RETRY',completed_cases=len(rows),error_type=type(e).__name__,controller_signals=0))
        print(json.dumps(dict(status='STOP_ENDPOINT_EVALUATION',completed_cases=len(rows),error_type=type(e).__name__,
            preserve_all_evidence=True,no_automatic_retry=True,controller_signals=0)))
        raise SystemExit(1)
    finally:os.close(fd)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--execute-approved-scratch-capture',action='store_true');args=parser.parse_args()
    if args.execute_approved_scratch_capture:
        try:execute()
        except SystemExit:raise
        except Exception as e:
            print(json.dumps(dict(status='STOP_ENDPOINT_EVALUATION_PREFLIGHT',error_type=type(e).__name__,private_details_suppressed=True,no_automatic_retry=True)))
            raise SystemExit(1)
    else:
        check_sources()
        print(json.dumps(dict(status='ENDPOINT_EVALUATION_RUNNER_PREVIEW_ONLY',scenarios=5,repetitions=3,cases=15,
            maximum_baseline_files=180,maximum_seconds=300,maximum_events_per_case=512,
            controller_signals=0,model_calls=0,service_or_config_changes=False,
            stop_behavior='Stop prevents further cases; existing child exits naturally or by its own 20-second alarm; no controller signals',
            actual_capture_started=False,execution_requires_separate_owner_approval=True),indent=2))
