"""Prepare/run one historical DFP document delivery to a dedicated index only."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, os, stat, subprocess, sys, tempfile
BASE=Path('/mnt/nexus-copilot-mQTssj')
WORK=BASE/'dfp-result-adapter-candidate-wx4123jg'
SESSION=BASE/'dfp-single-login-session-rls4d7nu'
CONTAINER='edrxdr-opensearch'
INDEX='edrxdr-dfp-shadow-v1'
EXPECTED_DOC='cd32b42c1eea48f055f53f78fdfb31bc168c09bc6de2b86c187998b7ca20aeeb'
INPUT_SHA='8e0750e9d1909d2ee27e8fc81702e06a577eb321164b43fd5064d47707e3c177'
RESULT_SHA='f5c556a6d672c896c0ed0138614389460c305ff61589560fd28eeb778e5c6fe9'
BINDING_SHA='81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d'
os.umask(0o077)
def need(ok,code):
    if not ok:raise ValueError(code)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def read(p,pin=None):
    need(p.resolve()==p,'REDIRECTED_PATH')
    a=p.lstat();need(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and a.st_uid==os.getuid()
        and stat.S_IMODE(a.st_mode)==0o600 and a.st_size<=2*1024*1024,'PRIVATE_FILE_SCOPE')
    raw=p.read_bytes();b=p.lstat()
    need((a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns)==(b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns),'FILE_CHANGED')
    need(pin is None or sha(raw)==pin,'HASH_CHANGED');return raw

def source_checks():
    prep=json.loads((WORK/'preparation.json').read_bytes())
    hashes={**prep['source_sha256'],**json.loads((WORK/'transport-source-sha256.json').read_bytes())}
    for name,digest in hashes.items():
        need(Path(name).name==name,'SOURCE_PATH')
        p=WORK/name;need(p.is_file() and not p.is_symlink() and sha(p.read_bytes())==digest,'SOURCE_CHANGED')
    sys.path.insert(0,str(WORK))
    return hashes

def mapping():
    keyword=lambda:{'type':'keyword'}
    boolean=lambda:{'type':'boolean'}
    props={k:keyword() for k in ('schema_version','pipeline_id','endpoint_id','source_mode','delivery_class',
        'input_sha256','result_sha256','binding_sha256','model_sha256')}
    props.update({k:{'type':'date'} for k in ('received_at_utc','scored_at_utc')})
    props.update({k:boolean() for k in ('source_coverage_accepted','detection_quality_accepted','threshold_selected',
        'automated_response_allowed','semantic_account_mapping_accepted','physical_endpoint_identity_verified',
        'writer_process_attribution_verified','bert_replaced','production_ready')})
    props['identity']={'type':'object','dynamic':'strict','properties':{k:keyword() for k in
        ('contract','run_ref','window_ref','subject_ref','model_sha256','input_sha256','result_sha256')}}
    obs={k:keyword() for k in ('window_ref','subject_ref','endpoint_id','feature_contract','source_mode',
        'record_refs','score_semantics','verdict')}
    obs.update({k:{'type':'date'} for k in ('window_start_utc','window_end_utc')})
    obs['score']={'type':'double'}
    obs.update({k:boolean() for k in ('threshold_selected','coverage_accepted','detection_quality_accepted','automated_response_allowed')})
    props['observation']={'type':'object','dynamic':'strict','properties':obs}
    return {'settings':{'number_of_shards':1,'number_of_replicas':0},'mappings':{'dynamic':'strict',
        '_meta':{'contract':'dfp-shadow-observation-1','purpose':'isolated-engineering-shadow-not-production'},'properties':props}}

def request(method,path,body=None):
    need(path.startswith('/'+INDEX) and '\n' not in path,'TARGET_SCOPE')
    args=['docker','exec','-i',CONTAINER,'curl','--silent','--show-error','--max-time','20',
        '--request',method,'--write-out','\n%{http_code}']
    if method=='HEAD':args+=['--head']
    if body is not None:args+=['--header','Content-Type: application/json','--data-binary','@-']
    args+=['http://127.0.0.1:9200'+path]
    r=subprocess.run(args,input=body,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=25)
    need(r.returncode==0 and len(r.stdout)<=2*1024*1024,'HTTP_TRANSPORT_FAILED')
    data,status=r.stdout.rsplit(b'\n',1)
    return int(status),data

parser=argparse.ArgumentParser()
parser.add_argument('--execute-plan',type=Path)
parser.add_argument('--plan-sha256')
args=parser.parse_args()
phase='source_checks'
try:
    hashes=source_checks()
    from dfp_result_adapter import adapt,parse
    from dfp_shadow_transport import validate,deliver
    if args.execute_plan is None:
        phase='prepare_pinned_existing_result'
        activity=parse(read(SESSION/'case-2-activity-private.json','d51774e22518321e9ccbe9936f886d4561c300af98f8ca4e907a1dd2193fc40b'))
        root=Path(activity['original_evidence_directory'])
        need(root.resolve()==root and any(root.is_relative_to(p) and root!=p for p in
            (BASE,Path('/home/saiuser/edrxdr-nvidia-lab-znmqaTGL'))),'EVIDENCE_ROOT')
        input_raw=read(root/'input/window-private.json',INPUT_SHA)
        result_raw=read(root/'results/score-private.json',RESULT_SHA)
        bundle=parse(input_raw)
        binding=parse(read(BASE/'dfp-model-binding-ypgy8kyc/binding-private.json',BINDING_SHA))
        matches=[m for m in binding['models'] if m['subject_ref']==bundle['window']['subject_ref']]
        need(len(matches)==1,'ACCOUNT_MODEL_BINDING')
        model=dict(subject_ref=matches[0]['subject_ref'],sha256=matches[0]['model_sha256'])
        now=datetime.now(timezone.utc).isoformat()
        event=adapt(input_raw,result_raw,expected_input_sha=INPUT_SHA,expected_result_sha=RESULT_SHA,
            expected_binding_sha=BINDING_SHA,model=model,received_at_utc=now)
        need(event['document_id']==EXPECTED_DOC and event['document']['delivery_class']=='historical-shadow','DOCUMENT_BINDING')
        trusted_models={model['subject_ref']:model['sha256']}
        validate(event,trusted_models=trusted_models,trusted_binding_sha=BINDING_SHA,now_utc=now)
        out=Path(tempfile.mkdtemp(prefix='dfp-shadow-delivery-plan-',dir=BASE))
        plan=dict(schema='dfp-one-document-delivery-plan-1',index=INDEX,container=CONTAINER,
            source_sha256=hashes,event=event,trusted_models=trusted_models,trusted_binding_sha=BINDING_SHA,mapping=mapping())
        raw=canonical(plan)
        with (out/'plan-private.json').open('xb') as f:f.write(raw)
        report=dict(status='DFP_ONE_DOCUMENT_DELIVERY_PREPARED',plan_directory=str(out),plan_sha256=sha(raw),
            document_id=EXPECTED_DOC,index=INDEX,delivery_class='historical-shadow',maximum_documents=1,
            new_model_calls=0,network_writes=0,runtime_changed=False,
            runner_sha256=sha(Path(__file__).read_bytes()))
        (out/'preparation.json').write_bytes(canonical(report))
        print(json.dumps(report,indent=2))
    else:
        phase='verify_plan'
        path=args.execute_plan
        need(path.is_absolute() and path.parent.parent==BASE and path.parent.name.startswith('dfp-shadow-delivery-plan-')
            and path.name=='plan-private.json','PLAN_SCOPE')
        plan=parse(read(path,args.plan_sha256))
        need(args.plan_sha256 is not None and len(args.plan_sha256)==64,'PLAN_PIN_REQUIRED')
        need(plan['schema']=='dfp-one-document-delivery-plan-1' and plan['index']==INDEX
            and plan['container']==CONTAINER and plan['mapping']==mapping() and plan['source_sha256']==hashes,'PLAN_BINDING')
        event=plan['event'];need(event['document_id']==EXPECTED_DOC and event['document']['delivery_class']=='historical-shadow','DOCUMENT_SCOPE')
        validate(event,trusted_models=plan['trusted_models'],trusted_binding_sha=BINDING_SHA,
            now_utc=datetime.now(timezone.utc).isoformat())
        info=json.loads(subprocess.check_output(['docker','inspect',CONTAINER],timeout=20))[0]
        need(info['State']['Running'] is True and
            (info['Config'].get('Labels') or {}).get('com.docker.compose.project')=='edrxdr-morpheus','TARGET_PROJECT')
        out=path.parent
        # Consumed before first network operation. Preserve on uncertainty; never auto-retry.
        with (out/'attempt-private.json').open('x') as f:
            json.dump({'plan_sha256':args.plan_sha256,'started_at_utc':datetime.now(timezone.utc).isoformat()},f)
            f.flush();os.fsync(f.fileno())
        phase='target_must_be_absent'
        status,_=request('HEAD','/'+INDEX)
        need(status==404,'TARGET_INDEX_ALREADY_EXISTS_OR_UNAVAILABLE')
        phase='create_dedicated_strict_index'
        status,raw=request('PUT','/'+INDEX,canonical(plan['mapping']))
        ack=parse(raw)
        need(status==200 and ack.get('acknowledged') is True and ack.get('shards_acknowledged') is True
            and ack.get('index')==INDEX,'INDEX_CREATION_ACK_FAILED')
        phase='document_delivery'
        local_ack=[]
        deliver(event,request,lambda:local_ack.append(True),trusted_models=plan['trusted_models'],
            trusted_binding_sha=BINDING_SHA,now_utc=datetime.now(timezone.utc).isoformat())
        need(local_ack==[True],'DOCUMENT_ACK_MISSING')
        phase='readback'
        status,raw=request('GET',f'/{INDEX}/_doc/{EXPECTED_DOC}')
        saved=parse(raw)
        need(status==200 and saved.get('found') is True and saved.get('_index')==INDEX
            and saved.get('_id')==EXPECTED_DOC and saved.get('_source')==event['document'],'READBACK_MISMATCH')
        status,raw=request('GET',f'/{INDEX}/_count')
        need(status==200 and parse(raw)['count']==1,'DOCUMENT_COUNT_MISMATCH')
        report=dict(status='DFP_HISTORICAL_SHADOW_DOCUMENT_DELIVERY_PASS',index=INDEX,document_id=EXPECTED_DOC,
            documents_verified=1,acknowledged_and_exact_readback=True,delivery_class='historical-shadow',
            native_score_exported=False,new_model_calls=0,kafka_commits=0,
            service_changed=False,bert_index_modified=False,production_ready=False,automated_response_enabled=False)
        with (out/'delivery-summary.json').open('x') as f:json.dump(report,f,indent=2);f.write('\n')
        print(json.dumps(report,indent=2))
except Exception as e:
    print(json.dumps(dict(status='STOP_DFP_SHADOW_DELIVERY',phase=phase,error_type=type(e).__name__,
        private_details_suppressed=True,no_automatic_retry=True,no_automatic_index_deletion=True)))
    raise SystemExit(1)
