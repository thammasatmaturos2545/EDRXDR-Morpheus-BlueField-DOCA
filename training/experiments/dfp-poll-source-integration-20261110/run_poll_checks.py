"""Offline synthetic tests only. No execution mode for real sources or models."""
from pathlib import Path
import hashlib,json,os,re,sys,unittest

def main():
    root=Path(__file__).resolve().parent
    pins=json.loads((root/'candidate-sha256.json').read_bytes())
    total=0
    for name,expected in pins.items():
        rel=Path(name)
        if rel.is_absolute() or '..' in rel.parts or not re.fullmatch('[a-f0-9]{64}',expected):raise ValueError('PIN_SCHEMA')
        p=root/rel
        if p.resolve()!=p or not p.is_file() or p.is_symlink():raise ValueError('SOURCE_PATH')
        raw=p.read_bytes();total+=len(raw)
        if total>2*1024*1024 or hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('SOURCE_PIN')
    if sys.platform.startswith('linux'):
        import resource
        for resource_type,limit in ((resource.RLIMIT_CPU,60),(resource.RLIMIT_AS,512*1024*1024)):
            _,hard=resource.getrlimit(resource_type)
            resource.setrlimit(resource_type,(limit if hard==resource.RLIM_INFINITY else min(limit,hard),hard))
    os.umask(0o077)
    sys.path.insert(0,str(root/'foundation'));sys.path.insert(0,str(root))
    suites=[]
    for path,pattern in ((root/'foundation','test_*.py'),(root,'test_poll_transaction.py')):
        suites.append(unittest.TestLoader().discover(str(path),pattern=pattern,top_level_dir=str(path)))
    result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(suites))
    print(json.dumps(dict(status='POLL_ATOMIC_OFFLINE_TEST_PASS' if result.wasSuccessful() else 'POLL_ATOMIC_OFFLINE_TEST_FAIL',
        tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        actual_journal_adapter_implemented=False,real_cursor_mapping_verified=False,
        private_existing_data_read=False,model_calls=0,network_writes=0,service_changed=False,
        execution_authorized=False,production_acceptance=False)))
    return 0 if result.wasSuccessful() else 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:
        print(json.dumps(dict(status='OFFLINE_CHECK_STOP',error_type=type(exc).__name__,private_details_suppressed=True)))
        raise SystemExit(1)
