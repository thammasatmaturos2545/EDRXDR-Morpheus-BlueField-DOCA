"""Synthetic suites only; no real collection or model execution entry point."""
from pathlib import Path
import hashlib,json,os,re,sys,unittest

def main():
    root=Path(__file__).resolve().parent
    pins=json.loads((root/'candidate-sha256.json').read_bytes());total=0
    for name,digest in pins.items():
        rel=Path(name);p=root/rel
        if rel.is_absolute() or '..' in rel.parts or p.resolve()!=p or not p.is_file() or p.is_symlink():raise ValueError('PUBLIC_SOURCE_PATH')
        if not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('PUBLIC_SOURCE_PIN_SCHEMA')
        raw=p.read_bytes();total+=len(raw)
        if total>3*1024*1024 or hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('PUBLIC_SOURCE_PIN')
    if sys.platform.startswith('linux'):
        import resource
        for kind,cap in ((resource.RLIMIT_CPU,60),(resource.RLIMIT_AS,512*1024*1024)):
            _,hard=resource.getrlimit(kind);resource.setrlimit(kind,(cap if hard==resource.RLIM_INFINITY else min(cap,hard),hard))
    os.umask(0o077)
    for directory in (root/'foundation',root/'corrected',root):sys.path.insert(0,str(directory))
    suites=[]
    for directory,pattern in ((root/'foundation','test_*.py'),(root,'test_poll_transaction.py'),(root,'test_raw_poll_adapter.py')):
        suites.append(unittest.TestLoader().discover(str(directory),pattern=pattern,top_level_dir=str(directory)))
    result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(suites))
    print(json.dumps(dict(status='RAW_POLL_OFFLINE_SUITE_PASS' if result.wasSuccessful() else 'RAW_POLL_OFFLINE_SUITE_FAIL',
        tests_run=result.testsRun,skipped=len(result.skipped),failures=len(result.failures),errors=len(result.errors),
        full_pinned_normalizer_used=True,real_journal_acquisition_started=False,real_cursor_resume_implemented=False,
        cursor_semantics='logical_poll_checkpoint_not_journal_resume',existing_private_data_read=False,
        model_calls=0,network_writes=0,service_changed=False,execution_authorized=False,production_acceptance=False)))
    return 0 if result.wasSuccessful() else 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:
        print(json.dumps(dict(status='RAW_POLL_OFFLINE_STOP',error_type=type(exc).__name__,details_suppressed=True)))
        raise SystemExit(1)
