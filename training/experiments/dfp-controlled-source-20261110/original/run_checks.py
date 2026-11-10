import hashlib,json,sys,unittest
from pathlib import Path
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent
try:
    pins=json.loads((base/'SHA256.json').read_bytes())
    assert {p.name for p in base.glob('*.py')}=={n for n in pins if n.endswith('.py')}
    for name,expected in pins.items():
        p=base/name
        assert Path(name).name==name and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==expected
    suite=unittest.defaultTestLoader.discover(str(base),'test_*.py',top_level_dir=str(base))
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    print(json.dumps({'status':'CONTROLLED20_SYNTHETIC_PASS' if result.wasSuccessful() else 'CONTROLLED20_SYNTHETIC_FAIL',
        'tests_run':result.testsRun,'skipped':len(result.skipped),'new_collection_started':False,
        'keys_or_real_logs_read':False,'model_invocations':0,'runtime_changes':False},sort_keys=True))
    raise SystemExit(0 if result.wasSuccessful() else 1)
except Exception as e:
    print(json.dumps({'status':'CONTROLLED20_CHECKS_STOP','exception_type':type(e).__name__}));raise SystemExit(1)
