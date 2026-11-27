from pathlib import Path
import hashlib,json,math,os,re,time,uuid
MODEL='wazuh-severity-context-v2-balanced-20261008T190719Z-1398863'
def atomic_json(path,data):
    raw=json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    temporary=path.with_name(path.name+'.partial')
    with temporary.open('xb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    # Never overwrite an existing response, request, readiness or dispatch marker.
    os.link(temporary,path)
    temporary.unlink()
def validate_request(raw,folder):
    assert len(raw)<=256*1024
    data=json.loads(raw)
    assert set(data)=={'job_id','model','texts'}
    assert isinstance(data['job_id'],str) and re.fullmatch('[0-9a-f]{32}',data['job_id'])
    assert folder=='job-'+data['job_id'] and data['model']==MODEL
    texts=data['texts']
    assert isinstance(texts,list) and 1<=len(texts)<=8
    assert all(isinstance(x,str) and x.strip() and len(x.encode())<=30000 for x in texts)
    return data
def request_scores(texts,checkpoint,vocab,ipc=Path('/ipc'),timeout=30):
    assert Path(checkpoint).name==MODEL
    assert ipc.is_dir() and not ipc.is_symlink()
    ready=ipc/'ready.json'
    assert ready.is_file() and not ready.is_symlink() and ready.stat().st_size<=65536
    identity=json.loads(ready.read_text())
    assert identity['model']==MODEL
    jobid=uuid.uuid4().hex
    data={'job_id':jobid,'model':MODEL,'texts':texts}
    raw=json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    validate_request(raw,'job-'+jobid)
    job=ipc/('job-'+jobid)
    job.mkdir(mode=0o700)
    atomic_json(job/'request.json',data)
    pin=hashlib.sha256(raw).hexdigest()
    deadline=time.monotonic()+timeout
    response=job/'response.json'
    while not response.exists():
        if time.monotonic()>=deadline:
            raise TimeoutError('Scorer response missing; do not automatically retry dispatched work')
        time.sleep(0.02)
    assert not response.is_symlink() and response.is_file() and response.stat().st_size<=65536
    result=json.loads(response.read_text())
    assert result['job_id']==jobid and result['input_sha256']==pin and result['model']==MODEL
    assert result['artifact_hashes']==identity['artifact_hashes']
    values=result['scores']
    assert isinstance(values,list) and len(values)==len(texts)
    assert all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in values)
    return values
