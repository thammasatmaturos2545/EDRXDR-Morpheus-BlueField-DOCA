"""Only offline synthetic suites. No real journal/GPU/service execution mode."""
from pathlib import Path
import hashlib,json,os,re,sys,unittest

def main():
    root=Path(__file__).resolve().parent
    pins=json.loads((root/'candidate-sha256.json').read_bytes());total=0
    for name,digest in pins.items():
        p=root/name;rel=Path(name)
        if rel.is_absolute() or '..' in rel.parts or p.resolve()!=p or p.is_symlink() or not p.is_file():raise ValueError('SOURCE_PATH')
        if not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('SOURCE_PIN_FORMAT')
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
            (root,'test_raw_poll_adapter.py'),(root,'test_acquisition_boundary.py')):
        suites.append(unittest.TestLoader().discover(str(directory),pattern=pattern,top_level_dir=str(directory)))
    result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(suites))
    print(json.dumps(dict(status='ACQUISITION_BOUNDARY_OFFLINE_PASS' if result.wasSuccessful() else 'ACQUISITION_BOUNDARY_OFFLINE_FAIL',
        tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
        real_journal_query_executed=False,real_cursor_resume_implemented=False,
        current_private_data_or_keys_read=False,model_calls=0,network_writes=0,
        service_changed=False,execution_authorized=False,production_acceptance=False)))
    return 0 if result.wasSuccessful() else 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:
        print(json.dumps(dict(status='ACQUISITION_OFFLINE_STOP',error_type=type(exc).__name__,private_details_suppressed=True)))
        raise SystemExit(1)
