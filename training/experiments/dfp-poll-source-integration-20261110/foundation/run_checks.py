"""Verify public package pins and run synthetic offline tests only."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True


def main():
    root = Path(__file__).resolve().parent
    pins_path = root / 'SHA256.json'
    pins = json.loads(pins_path.read_text(encoding='utf-8'))
    if type(pins) is not dict or not 10 <= len(pins) <= 30:
        raise ValueError('INVALID_MANIFEST')
    if {p.name for p in root.glob('*.py')} != {n for n in pins if n.endswith('.py')}:
        raise ValueError('UNEXPECTED_PYTHON_SOURCE')
    total = 0
    for name, expected in pins.items():
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', name) or not re.fullmatch('[a-f0-9]{64}', expected):
            raise ValueError('INVALID_PIN')
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('SOURCE_NOT_REGULAR')
        raw = path.read_bytes()
        total += len(raw)
        if total > 1024 * 1024 or hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError('SOURCE_HASH_OR_SIZE_MISMATCH')
    if sys.platform.startswith('linux'):
        import resource
        # Limits apply only to this synthetic test process, not existing services.
        soft, hard = resource.getrlimit(resource.RLIMIT_CPU)
        cap = 60 if hard == resource.RLIM_INFINITY else min(60, hard)
        resource.setrlimit(resource.RLIMIT_CPU, (cap, hard))
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        cap = 512 * 1024 * 1024 if hard == resource.RLIM_INFINITY else min(512 * 1024 * 1024, hard)
        resource.setrlimit(resource.RLIMIT_AS, (cap, hard))
    os.chdir(root)
    sys.path.insert(0, str(root))
    tests = unittest.defaultTestLoader.discover(str(root), pattern='test_*.py', top_level_dir=str(root))
    result = unittest.TextTestRunner(verbosity=1).run(tests)
    print(json.dumps({'status': 'OFFLINE_SYNTHETIC_SUITE_PASS' if result.wasSuccessful() else 'OFFLINE_SYNTHETIC_SUITE_FAIL',
                      'platform': sys.platform, 'tests_run': result.testsRun,
                      'skipped': len(result.skipped), 'failures': len(result.failures), 'errors': len(result.errors),
                      'private_observer_or_models_read': False, 'network_or_gpu_used': False,
                      'existing_services_changed': False, 'production_acceptance': False}, sort_keys=True))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({'status': 'OFFLINE_SUITE_STOP', 'exception_type': type(exc).__name__, 'details_withheld': True}))
        raise SystemExit(1)
