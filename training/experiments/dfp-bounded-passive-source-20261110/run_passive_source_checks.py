"""Run synthetic suites only, then use worker's execution-disabled preview."""
from pathlib import Path
import hashlib,json,os,re,sys,unittest
def main():
    root=Path(__file__).resolve().parent
    pins=json.loads((root/'candidate-sha256.json').read_bytes());total=0
    for name,digest in pins.items():
        p=root/name;rel=Path(name)
        if rel.is_absolute() or '..' in rel.parts or p.resolve()!=p or p.is_symlink() or not p.is_file():raise ValueError('SOURCE_PATH')
        if not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('PIN_FORMAT')
        raw=p.read_bytes();total+=len(raw)
        if total>3*1024*1024 or hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('SOURCE_PIN')
    if sys.platform.startswith('linux'):
        import resource
        for kind,cap in ((resource.RLIMIT_CPU,60),(resource.RLIMIT_AS,512*1024*1024)):
            _,hard=resource.getrlimit(kind);resource.setrlimit(kind,(cap if hard==resource.RLIM_INFINITY else min(cap,hard),hard))
    os.umask(0o077)
    for directory in (root/'foundation',root/'corrected',root):sys.path.insert(0,str(directory))
    suites=[]
    for directory,pattern in ((root/'foundation','test_*.py'),(root,'test_poll_transaction.py'),
        (root,'test_raw_poll_adapter.py'),(root,'test_acquisition_boundary.py'),(root,'test_passive_source.py')):
        suites.append(unittest.TestLoader().discover(str(directory),pattern=pattern,top_level_dir=str(directory)))
    result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(suites))
    print(json.dumps(dict(status='PASSIVE_SOURCE_OFFLINE_CHECKS_PASS' if result.wasSuccessful() else 'PASSIVE_SOURCE_OFFLINE_CHECKS_FAIL',
        tests_run=result.testsRun,errors=len(result.errors),failures=len(result.failures),skipped=len(result.skipped),
        real_acquisition_started=False,privileged_launch_tested=False,current_private_data_read=False,
        model_calls=0,network_writes=0,runtime_changed=False,execution_authorized=False)))
    return 0 if result.wasSuccessful() else 1
if __name__=='__main__':raise SystemExit(main())
