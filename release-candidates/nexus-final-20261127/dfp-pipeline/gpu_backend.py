"""Bounded real H100 adapter. Importing this module never loads/allocates a model.

Keeps the prior exact coexist resource guard; a changed warm process blocks work.
No service changes, training, network-enabled container, or live publication.
"""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import xml.etree.ElementTree as ET
import occupancy
import policy

START=datetime.fromisoformat('2026-11-26T15:00:00+00:00').timestamp()
END=datetime.fromisoformat('2026-11-27T15:00:00+00:00').timestamp()
ROOT=Path('/mnt/nexus-risk-work-20261121')
PRIVATE=Path('/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp')
WORKER_PIN='4e2d117c429e69fcc8716a052d9770bd8516f4d0b6cb435ad324c4a5727512d8'
UNITS=('nexus-all-events-prod-3006.service','nexus-endpoint-triage-staging-3192.service','nexus-severity-dev-shadow.service','nexus-severity-warm-scorer.service')
INPUTS=((PRIVATE/'step116-h100-native-results-v1/h100-native-model-private.pkl','/model.pkl',policy.MODEL),
        (PRIVATE/'step116-canary-v1/canary-windows.jsonl','/canary.jsonl','013ebcdadc0c118e9dd6cc042a72745c236e1303ca02a32d61db5c55d144d149'),
        (PRIVATE/'step116-h100-native-results-v1/canary-window-scores-private.jsonl','/expected.jsonl','4da8bff1a402d614debd1dc6606ce1fab0914725455e2ee58495ddcce8a1882d'))
need=policy.need

def command(args,optional=False):
    proc=subprocess.run(args,capture_output=True,text=True,timeout=15)
    if optional and proc.returncode:return None
    need(proc.returncode==0 and len(proc.stdout)<=2*1024*1024,'ADAPTER_METADATA_COMMAND')
    return proc.stdout

def booking(now):
    need(type(now) in (int,float) and START<=now<END-300,'OUTSIDE_CURRENT_BOOKING_OR_TOO_LITTLE_TIME')

def private_file(path,cap):
    need(path.is_file() and not path.is_symlink() and path.resolve()==path and path.stat().st_size<=cap,'ADAPTER_PRIVATE_FILE')
    info=path.stat();need(info.st_uid==os.getuid() and info.st_mode&0o077==0,'ADAPTER_PRIVATE_MODE')
    raw=path.read_bytes();need(len(raw)<=cap,'ADAPTER_PRIVATE_FILE_GREW');return raw

def put(path,raw):
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    with os.fdopen(descriptor,'wb') as file:file.write(raw);file.flush();os.fsync(file.fileno())

def service_contract(name,value):
    need(name in UNITS and value.get('LoadState')=='loaded','PROTECTED_SERVICE_LOAD_STATE')
    active=value.get('ActiveState')=='active' and value.get('SubState')=='running' and str(value.get('MainPID','')).isdigit() and int(value['MainPID'])>0
    if name==UNITS[2]:
        # This independent legacy Severity worker was already failed in the
        # verified 15:18 audit. Preserve/monitor it; do not report it as healthy.
        known_failure=(value.get('ActiveState')=='failed' and value.get('SubState')=='failed'
            and value.get('MainPID')=='0' and value.get('Type')=='simple'
            and value.get('WorkingDirectory')=='/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo')
        need(active or known_failure,'LEGACY_SEVERITY_STATE_OUTSIDE_REVIEWED_BASELINE')
    else:need(active,'REQUIRED_WEB_OR_WARM_SERVICE_NOT_RUNNING')

def protected():
    output={}
    for name in UNITS:
        value=dict(line.split('=',1) for line in command(['systemctl','--user','show',name,'-p','MainPID','-p','ActiveState','-p','SubState','-p','WorkingDirectory','-p','LoadState','-p','Type','-p','Result','-p','ExecMainStatus']).splitlines() if '=' in line)
        service_contract(name,value)
        output[name]=value
    return output

def snapshot():
    gpu=ET.fromstring(command(['nvidia-smi','-q','-x','-i',policy.GPU])).findall('gpu')
    need(len(gpu)==1,'GPU_COUNT');gpu=gpu[0]
    warm=protected()[UNITS[3]]
    names=occupancy.observed_container_names(occupancy.descendants(int(warm['MainPID'])))
    result={'gpu_uuid':gpu.findtext('uuid'),'name':gpu.findtext('product_name'),
        'memory_used_mib':occupancy.mib(gpu.findtext('./fb_memory_usage/used') or ''),
        'memory_free_mib':occupancy.mib(gpu.findtext('./fb_memory_usage/free') or ''),
        'utilization_percent':int((gpu.findtext('./utilization/gpu_util') or '').replace('%','').strip()),'processes':[]}
    for value in gpu.findall('./processes/process_info'):
        pid=int(value.findtext('pid'));info=occupancy.read_process(pid)
        ids=info.get('container_ids',[])
        need(info.get('present') and len(ids)==1,'UNKNOWN_GPU_PROCESS')
        proc_status=(Path('/proc')/str(pid)/'status').read_text()
        fields=dict(line.split(':',1) for line in proc_status.splitlines() if ':' in line)
        owner=int(fields['Uid'].split()[0])
        need(info.get('same_uid_as_checker')==(owner==os.getuid()),'GPU_UID_CHANGED')
        need(owner==os.getuid() or (
            owner==0 and pid==policy.LUCKY_PID
            and ids[0]==policy.LUCKY_CONTAINER
        ),'UNKNOWN_GPU_PROCESS_UID')
        fmt='{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}}}'
        meta=json.loads(command(['docker','inspect','--format',fmt,ids[0]]));name=meta['name'].lstrip('/')
        result['processes'].append({'pid':pid,'uid':owner,'container_id':meta['id'],'container_name':name,
            'image_id':meta['image'],'service_container_name_link_verified':name in names})
    return result

def verify_coexisting_workloads(current,own):
    rows=current['processes']
    need(len({p['pid'] for p in rows})==len(rows),
         'DUPLICATE_GPU_PID')
    warm=0
    lucky=0
    for point in rows:
        if point['pid']==policy.WARM_PID:
            need(policy.warm_identity(point,os.getuid()),
                 'WARM_PROCESS_CHANGED')
            warm+=1
        elif point['pid']==policy.LUCKY_PID:
            need(policy.lucky_identity(point),
                 'LUCKYFIVE_PROCESS_CHANGED')
            lucky+=1
        else:
            need(own is not None
                 and point['container_id']==own['id']
                 and point['uid']==os.getuid()
                 and point['image_id']==policy.IMAGE,
                 'UNKNOWN_GPU_WORKLOAD_DURING_JOB')
    need(warm==1,'WARM_PROCESS_MISSING')
    need(lucky==1,'LUCKYFIVE_PROCESS_MISSING')


class NativeScorer:
    fixture_only=False
    def __init__(self,state):
        self.state=state;self.calls=0;self.baseline=None;self.resource_policy=None
    def preflight(self,now):
        booking(now)
        current=protected()
        if self.baseline is None:self.baseline=current
        need(current==self.baseline,'PROTECTED_SERVICE_CHANGED')
        for path,_,pin in INPUTS:
            need(path.is_file() and not path.is_symlink() and path.resolve()==path and path.stat().st_size<=256*1024*1024,'MODEL_INPUT_PATH')
            need(policy.sha(path.read_bytes())==pin,'MODEL_CANARY_PIN')
        need(json.loads(command(['docker','image','inspect','--format','{{json .Id}}',policy.IMAGE]))==policy.IMAGE,'LOCAL_RUNTIME_IMAGE')
        self.resource_policy=policy.resource(snapshot(),os.getuid())
        need(self.calls<108,'TRIAL_BATCH_LIMIT')
        return self.resource_policy
    def own_container(self,name,job):
        fmt='{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},"job":{{json (index .Config.Labels "nexus.dfp.experimental-job")}}}'
        raw=command(['docker','inspect','--format',fmt,name],optional=True)
        if raw is None:return None
        row=json.loads(raw);need(row['name']=='/'+name and row['image']==policy.IMAGE and row['job']==job,'OWN_JOB_IDENTITY');return row
    def dispatch(self,rows,folder,batch):
        self.preflight(time.time());policy.candidates(rows)
        worker=Path(__file__).resolve().with_name('gpu_worker.py')
        need(policy.sha(private_file(worker,256*1024))==WORKER_PIN,'FROZEN_GPU_WORKER_CODE_PIN')
        config=private_file(self.state/'config-private.json',1024*1024)
        job={'schema':'nexus-dfp-experimental-job-scope-v1','experimental_only':True,'explicit_coexist_mode_selected':True,
            'policy':self.resource_policy,'gpu_uuid':policy.GPU,'image_id':policy.IMAGE,'model_sha256':policy.MODEL,
            'booking_start_epoch':START,'booking_end_epoch':END,'maximum_windows':4,'maximum_runtime_seconds':180,
            'candidate_sha256':batch['candidate_sha256'],'candidate_config_sha256':policy.sha(config),
            'candidate_manifest_sha256':batch['manifest_sha256'],'quality_approved':False,'production_publication_allowed':False}
        raw=(policy.canonical(job)+'\n').encode();job_sha=policy.sha(raw);put(folder/'job.json',raw)
        output=folder/'results';output.mkdir(mode=0o700)
        name='nexus-dfp-shadow22-'+secrets.token_hex(8)
        put(folder/'dispatch-private.json',(policy.canonical({'container_name':name,'job_sha256':job_sha,'state':'dispatch_recorded_outcome_unknown'})+'\n').encode())
        mounts=[(worker,'/worker.py',True),(folder/'job.json','/job.json',True),
            (folder/'candidate-windows-private.jsonl','/candidate.jsonl',True),(output,'/out',False)]
        mounts.extend((path,destination,True) for path,destination,_ in INPUTS)
        args=['docker','run','--pull=never','--name',name,'--label','nexus.dfp.experimental-job='+job_sha,
            '--gpus','device='+policy.GPU,'--user',str(os.getuid())+':'+str(os.getgid()),'--network=none','--read-only',
            '--cap-drop=ALL','--security-opt=no-new-privileges','--memory=4g','--cpus=2','--pids-limit=256',
            '--tmpfs','/tmp:rw,nosuid,nodev,size=512m,mode=1777','-e','HOME=/tmp','-e','PYTHONDONTWRITEBYTECODE=1',
            '-e','PYTHONOPTIMIZE=0','-e','CUDA_CACHE_PATH=/tmp/cuda-cache']
        for path,destination,ro in mounts:args+=['--mount','type=bind,src='+str(path)+',dst='+destination+(',readonly' if ro else '')]
        args+=['--entrypoint','/opt/conda/envs/morpheus/bin/python',policy.IMAGE,'-B','/worker.py',batch['candidate_sha256'],job_sha]
        process=None
        launch_policy=policy.resource(snapshot(),os.getuid())
        need(launch_policy==self.resource_policy,'GPU_RESOURCE_CHANGED_BEFORE_LAUNCH')
        started=time.monotonic()
        used=launch_policy['baseline_memory_mib']
        self.calls+=1
        try:
            with (folder/'worker-stdout-private.log').open('xb') as stdout,(folder/'worker-stderr-private.log').open('xb') as stderr:
                process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr)
                while process.poll() is None:
                    need(time.monotonic()-started<180 and time.time()<END-30,'GPU_JOB_TIMEOUT_OR_BOOKING_END')
                    need(protected()==self.baseline,'PROTECTED_SERVICE_CHANGED_DURING_JOB')
                    current=snapshot();need(current['memory_used_mib']<=used+6144,'GPU_MEMORY_WATCHDOG')
                    own=self.own_container(name,job_sha)
                    verify_coexisting_workloads(current,own)
                    time.sleep(.5)
            need(process.returncode==0,'GPU_JOB_FAILED_RECONCILE_ATTEMPTS')
        except BaseException:
            try:
                own=self.own_container(name,job_sha)
                if own:command(['docker','rm','-f',own['id']])
            finally:
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
            raise
        result_raw=private_file(output/'window-scores.jsonl',4*1024*1024)
        scores=[json.loads(line) for line in result_raw.splitlines() if line.strip()]
        summary=json.loads(private_file(output/'summary.json',256*1024))
        policy.validate_results(rows,scores,summary,result_raw,job_sha)
        need(protected()==self.baseline,'PROTECTED_SERVICE_CHANGED_AFTER_JOB')
        for path,_,pin in INPUTS:need(policy.sha(path.read_bytes())==pin,'MODEL_CANARY_CHANGED_AFTER_JOB')
        own=self.own_container(name,job_sha)
        if own:command(['docker','rm',own['id']])
        return {'scores':scores,'summary':summary,'raw':result_raw,'job_sha256':job_sha}
