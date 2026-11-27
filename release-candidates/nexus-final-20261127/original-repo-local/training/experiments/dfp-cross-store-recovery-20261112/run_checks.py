"""Offline tests on pinned public source copies; no live store CLI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reference-root', type=Path, required=True,
                        help='Root containing training/experiments public source, not data')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    pins = json.loads((root/'SOURCE-PINS.json').read_text(encoding='utf-8'))
    candidate = json.loads((root/'CANDIDATE-SHA256.json').read_text(encoding='utf-8'))
    if {x.name for x in root.iterdir() if x.is_file()} != set(candidate) | {'CANDIDATE-SHA256.json'}:
        raise ValueError('CANDIDATE_FILE_SET')
    for name, expected in candidate.items():
        if Path(name).name != name or hashlib.sha256((root/name).read_bytes()).hexdigest() != expected:
            raise ValueError('CANDIDATE_PIN')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='dfp-cross-store-synthetic-') as tmp:
        copies = Path(tmp)
        for name, expected in pins['files'].items():
            source = args.reference_root/name
            raw = source.read_bytes()
            if source.is_symlink() or hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError('REFERENCE_PIN')
            target = copies/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        stream = copies/'training/experiments/dfp-stream-foundation-20261110'
        vault = copies/'training/experiments/dfp-journal-cursor-adapter-20261111'
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (root, vault, stream))), PYTHONDONTWRITEBYTECODE='1')
        reports = []
        # Standard discovery runs the same test modules. The old run_checks.py
        # requires a SHA256.json not included in the source export; independent
        # SOURCE-PINS above bind every exported original byte instead.
        harness = '''import json,sys,unittest
suite=unittest.defaultTestLoader.discover(sys.argv[1],pattern=sys.argv[2])
result=unittest.TextTestRunner(verbosity=1).run(suite)
print(json.dumps(dict(tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),passed=result.testsRun-len(result.skipped)-len(result.failures)-len(result.errors))))
raise SystemExit(0 if result.wasSuccessful() else 1)
'''
        for label, directory, pattern in [('coordinator', root, 'test_coordinator.py'),
                                           ('vault_regression', vault, 'test_*.py'),
                                           ('stream_regression', stream, 'test_*.py')]:
            if sys.platform == 'win32' and label == 'vault_regression':
                reports.append({'suite': label, 'not_run': 'POSIX permissions require Linux'})
                continue
            child = subprocess.run([sys.executable, '-B', '-c', harness, str(directory), pattern],
                                   env=env, cwd=copies, capture_output=True, text=True, timeout=180)
            lines = [x for x in child.stdout.splitlines() if x.startswith('{')]
            if child.returncode or not lines:
                sys.stderr.write(child.stderr)
                raise ValueError('SYNTHETIC_SUITE_FAILED_'+label.upper())
            report = json.loads(lines[-1]); report['suite'] = label; reports.append(report)
        print(json.dumps({'status': 'OFFLINE_CROSS_STORE_SYNTHETIC_PASS', 'platform': sys.platform,
            'posix_permissions_tested': sys.platform.startswith('linux'), 'suites': reports,
            'reference_files_verified': len(pins['files']), 'live_data_or_keys_used': False,
            'production_changes': False, 'model_training_gpu_calls': 0,
            'cross_store_atomic': False, 'production_acceptance': False}, sort_keys=True))


if __name__ == '__main__':
    main()
