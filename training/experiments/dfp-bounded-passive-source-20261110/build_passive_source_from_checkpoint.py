"""Build a NEW public-source candidate only. Never starts collection or a model."""
from pathlib import Path
import hashlib,json,os,subprocess,tempfile

BASE_COMMIT='fbff3b2fd64fdf78da002eac8f86f30c161dbeee'
BASE_REL='training/experiments/dfp-poll-source-integration-20261110'
NAMES=('acquisition_boundary.py','test_acquisition_boundary.py','run_acquisition_checks.py','ACQUISITION-README.md',
    'passive_source.py','passive_source_contract.py','passive_source_loop.py','test_passive_source.py',
    'run_passive_source_checks.py','PASSIVE-SOURCE-README.md')

def main():
    os.umask(0o077);here=Path(__file__).resolve().parent
    repo=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=here,text=True).strip())
    def git(*args):return subprocess.check_output(['git',*args],cwd=repo)
    pins=json.loads((here/'public-source-sha256.json').read_bytes())
    payload={};total=0
    for name in filter(None,git('ls-tree','-r','--name-only','-z',BASE_COMMIT,'--',BASE_REL).decode().split('\0')):
        rel=Path(name).relative_to(BASE_REL);assert not rel.is_absolute() and '..' not in rel.parts
        raw=git('show',BASE_COMMIT+':'+name);total+=len(raw);assert total<=3*1024*1024
        payload[rel.as_posix()]=raw
    assert len(payload)>=40
    for name in NAMES:
        p=here/name;assert p.is_file() and not p.is_symlink() and p.stat().st_size<=128*1024
        raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==pins[name]
        if name.endswith('.py'):compile(raw,name,'exec')
        payload[name]=raw
    payload['checkpoint-upstream-manifest.json']=payload.pop('candidate-sha256.json')
    payload['rebuild-info.json']=(json.dumps(dict(base_commit=BASE_COMMIT,
        executed_candidate_manifest_sha256='ae66d449fec6c1572e1d35aa65b84ed22b2c14007588d8624a9a07fdf9eeee00',
        reconstructed_manifest_may_differ=True,execution_authorized=False,collector_started=False),indent=2)+'\n').encode()
    work=Path(tempfile.mkdtemp(prefix='dfp-passive-rebuilt-',dir='/mnt/nexus-copilot-mQTssj'))
    for name,raw in payload.items():
        p=work/name;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(raw)
    manifest={name:hashlib.sha256(raw).hexdigest() for name,raw in sorted(payload.items())}
    (work/'candidate-sha256.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(status='PASSIVE_SOURCE_REBUILT_PUBLIC_SOURCE_ONLY',candidate=str(work),
        base_commit=BASE_COMMIT,collector_started=False,current_journal_key_or_models_read=False,
        network_writes=0,runtime_changed=False,execution_authorized=False),indent=2))

if __name__=='__main__':main()
