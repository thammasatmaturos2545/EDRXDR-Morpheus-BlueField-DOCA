"""Opt-in bounded CPU inference on exactly the already reviewed historical capture."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from binding_readiness import inspect, BINDING, BINDING_SHA, ADAPTER, MANIFEST_SHA, IMAGE, checked_code, validate_metadata
from existing_projection import ROOT, DB_SHA, RECEIPT_SHA, OUTPUT_PARENT, checked_file, sidecars, rows_from_snapshot, prepare_snapshot, pairs
from stream_core import Stream, canonical, epoch, need, utc
from ordered_adapter import apply_batch
from frozen_cpu_contract import validate_plan, validate_report

PYTHON='/opt/conda/envs/morpheus/bin/python'
PURPOSE='dfp-frozen-observer-cpu-20261110'


def command(args, timeout=30):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=timeout)
    need(p.returncode==0 and len(p.stdout)<=1024*1024)
    return p.stdout


def source_state():
    repo='/home/saiuser/EDRXDR-Morpheus'
    head=command(['git','--no-optional-locks','-C',repo,'rev-parse','HEAD']).decode().strip()
    need(head=='b134f9992a91059b41a04ae60cc851166dc09a40')
    state=[head.encode(),command(['git','--no-optional-locks','-C',repo,'status','--porcelain=v1','-z','--untracked-files=all'])]
    for unit in ('nexus-all-events-prod-3006.service','nexus-live-indexer.service'):
        state.append(command(['systemctl','--user','show',unit,'--no-pager','-p','MainPID','-p','ActiveState','-p','SubState']))
    return [hashlib.sha256(raw).hexdigest() for raw in state]


def write(path, raw):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw)


def container(cid, name, binds):
    fmt='{"id":{{json .Id}},"image":{{json .Image}},"name":{{json .Name}},"purpose":{{json (index .Config.Labels "edrxdr.purpose")}},"user":{{json .Config.User}},"host":{{json .HostConfig}},"state":{{json .State}}}'
    obj=json.loads(command(['docker','inspect','--type','container','--format',fmt,cid]))
    need(obj['id']==cid and obj['name']=='/'+name and obj['image']==IMAGE and obj['purpose']==PURPOSE)
    need(obj['user']=='%d:%d'%(os.getuid(),os.getgid()))
    h=obj['host']
    need(h['Runtime']=='runc' and h['NetworkMode']=='none' and h['ReadonlyRootfs'] is True)
    need(not h.get('DeviceRequests') and not h.get('Devices') and not h.get('Privileged'))
    need(h['Memory']==4*1024**3 and h['NanoCpus']==2*10**9 and h['PidsLimit']==128)
    need(set(h.get('Binds') or [])==set(binds) and set(h.get('CapDrop') or [])=={'ALL'})
    return obj


def run():
    need(sys.platform.startswith('linux') and os.getuid()==os.geteuid()!=0)
    os.umask(0o077)
    before=source_state()
    readiness=inspect();need(readiness['matching_observed_model_pairs']==2 and readiness['unmatched_observed_subjects']==0)
    binding_raw=checked_file(BINDING,BINDING_SHA,2*1024*1024)
    binding=json.loads(binding_raw,object_pairs_hook=pairs)
    sidecars();raw=checked_file(ROOT/'observations-private.sqlite',DB_SHA,8*1024*1024)
    rows=rows_from_snapshot(raw,wal_snapshot_verified=True)
    prepared,subjects=prepare_snapshot(rows,DB_SHA)
    validate_metadata(binding,set(subjects))
    s=Stream(':memory:',prepared['source_ref'])
    try:
        apply_batch(s,prepared)
        boundary=(int(max(epoch(r['event_time_utc']) for r in prepared['records']))//300+1)*300
        s.close_windows(utc(boundary));windows=s.pending()
    finally:s.close()
    need(len(windows)==62)
    need(command(['docker','image','inspect','--format','{{.Id}}',IMAGE]).decode().strip()==IMAGE)
    fs=os.statvfs(OUTPUT_PARENT);need(fs.f_bavail*fs.f_frsize>=10*1024**3+512*1024**2)
    out=Path(tempfile.mkdtemp(prefix='dfp-frozen-observer-cpu-',dir=OUTPUT_PARENT))
    print('PRIVATE_OUTPUT',str(out),flush=True)
    for folder in ('code','inputs','models','result'):(out/folder).mkdir(mode=0o700)
    manifest_raw=checked_code(Path(str(ADAPTER/'source-manifest.json')),MANIFEST_SHA)
    manifest=json.loads(manifest_raw)
    need(type(manifest.get('adapted_sha256')) is dict and 1<=len(manifest['adapted_sha256'])<=100)
    write(out/'code/source-manifest.json',manifest_raw)
    for name,expected in manifest['adapted_sha256'].items():
        rel=Path(name);need(not rel.is_absolute() and '..' not in rel.parts and rel.suffix=='.py')
        write(out/'code/dfencoder_cpu'/rel,checked_code(Path(str(ADAPTER/'dfencoder_cpu'))/rel,expected))
    models=[]
    for i,m in enumerate(binding['models']):
        model_raw=checked_file(Path(m['model_path']),m['model_sha256'],128*1024*1024)
        need(len(model_raw)==m['bytes'])
        write(out/('models/model-%d.pkl'%i),model_raw)
        models.append(dict(subject_ref=m['subject_ref'],sha256=m['model_sha256'],path='/models/model-%d.pkl'%i))
    input_raw=canonical(windows);write(out/'inputs/windows-private.json',input_raw)
    base=Path(__file__).resolve().parent
    package_pins=json.loads((base/'SHA256.json').read_text(encoding='utf-8'))
    for name,expected in package_pins.items():
        need(Path(name).name==name and hashlib.sha256((base/name).read_bytes()).hexdigest()==expected)
    plan=dict(schema='dfp-frozen-observer-cpu-plan-1',mode='frozen_cpu_score_only_no_fit',
        feature_contract=binding['feature_contract'],feature_order=binding['ordered_features'],
        models=models,max_seconds=600,max_score_api_calls=6,training_allowed=False,gpu_allowed=False,
        threshold_selection_allowed=False,automated_response_allowed=False,
        source_db_sha256=DB_SHA,binding_sha256=BINDING_SHA,cpu_source_manifest_sha256=MANIFEST_SHA,
        input_sha256=hashlib.sha256(input_raw).hexdigest(),
        worker_sources={n:h for n,h in package_pins.items() if n.endswith('.py')})
    validate_plan(plan,windows)
    plan_raw=canonical(plan);write(out/'inputs/plan.json',plan_raw)
    name='edrxdr-frozen-observer-cpu-'+out.name.rsplit('-',1)[-1]
    binds=[str(base)+':/candidate:ro',str(out/'code')+':/code:ro',str(out/'inputs')+':/inputs:ro',
           str(out/'models')+':/models:ro',str(out/'result')+':/result:rw']
    args=['docker','create','--pull=never','--name',name,'--label','edrxdr.purpose='+PURPOSE,
        '--runtime','runc','--network','none','--read-only','--user','%d:%d'%(os.getuid(),os.getgid()),
        '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','2','--memory','4g','--pids-limit','128',
        '--ulimit','cpu=600:600','--tmpfs','/tmp:rw,nosuid,nodev,size=128m',
        '-e','NVIDIA_VISIBLE_DEVICES=void','-e','CUDA_VISIBLE_DEVICES=-1',
        '-e','PYTHONDONTWRITEBYTECODE=1','-e','OMP_NUM_THREADS=2','-e','MKL_NUM_THREADS=2',
        '-e','XDG_CACHE_HOME=/tmp/cache','-e','HOME=/tmp','-e','DFP_PLAN_SHA256='+hashlib.sha256(plan_raw).hexdigest()]
    for bind in binds:args+=['-v',bind]
    args+=['--entrypoint',PYTHON,IMAGE,'-B','/candidate/frozen_cpu_worker.py']
    cid=command(args).decode().strip();need(re.fullmatch('[a-f0-9]{64}',cid))
    write(out/'owned-container.json',canonical({'id':cid,'name':name,'image':IMAGE}))
    container(cid,name,binds)
    print('FROZEN_CPU_RUNNING models=2 windows=62 max_seconds=600 network=none GPU=off',flush=True)
    with (out/'worker-private.log').open('xb') as log:
        process=subprocess.Popen(['docker','start','--attach',cid],stdout=log,stderr=subprocess.STDOUT)
        start=time.monotonic()
        while True:
            try:
                code=process.wait(timeout=30);break
            except subprocess.TimeoutExpired:
                if time.monotonic()-start>=660:
                    container(cid,name,binds)
                    command(['docker','stop','--time','10',cid]);process.wait(timeout=30)
                    raise ValueError('OWN_CPU_CONTAINER_TIMED_OUT')
                print('CPU_PROGRESS elapsed_seconds=%d'%int(time.monotonic()-start),flush=True)
    state=container(cid,name,binds)['state']
    need(code==0 and state['Status']=='exited' and state['ExitCode']==0 and not state['OOMKilled'])
    report=json.loads((out/'result/aggregate-report.json').read_bytes())
    validate_report(report,plan)
    for m in binding['models']:checked_file(Path(m['model_path']),m['model_sha256'],128*1024*1024)
    sidecars();checked_file(ROOT/'observations-private.sqlite',DB_SHA,8*1024*1024)
    checked_file(ROOT/'receipt.json',RECEIPT_SHA,16384);checked_file(BINDING,BINDING_SHA,2*1024*1024)
    need(source_state()==before)
    hashes={n:hashlib.sha256((out/'result'/n).read_bytes()).hexdigest()
            for n in ('aggregate-report.json','scores-private.jsonl','scaler-state-private-1.json','scaler-state-private-2.json')}
    write(out/'result-SHA256.json',canonical(hashes))
    print(json.dumps(report,sort_keys=True),flush=True)
    print('REPORT_SHA256',hashes['aggregate-report.json'],flush=True)
    print('FROZEN_CPU_COMPLETE; source/models/WIP/services unchanged; no threshold/live cutover',flush=True)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--run-frozen-cpu-scoring',action='store_true');a=p.parse_args()
    try:
        if a.run_frozen_cpu_scoring:run()
        else:print('PREVIEW_ONLY; no model/source reads or execution')
    except Exception as e:
        print(json.dumps({'status':'FROZEN_CPU_STOP','exception_type':type(e).__name__,
                          'details_withheld':True,'automatic_retry':False,
                          'instruction':'Retain private output/logs/container; do not weaken guards or rerun automatically.'}))
        raise SystemExit(1)
