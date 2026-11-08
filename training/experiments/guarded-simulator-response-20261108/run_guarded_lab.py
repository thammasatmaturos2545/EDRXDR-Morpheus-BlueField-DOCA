"""One operator-started round; enrolled simulator children only."""
from pathlib import Path
import argparse, fcntl, hashlib, json, os, shutil, stat, sys, tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import endpoint_lab_controller_20261106 as c

parser = argparse.ArgumentParser()
parser.add_argument('--run-controlled-lab', action='store_true')
args = parser.parse_args()
os.umask(0o077)

manifest = json.loads((ROOT/'source-sha256.json').read_text())
for name, digest in manifest.items():
    assert Path(name).name == name
    p = ROOT/name
    assert p.is_file() and not p.is_symlink()
    assert hashlib.sha256(p.read_bytes()).hexdigest() == digest

assert c.check_root(), 'Existing marked lab required'
assert not os.path.lexists(c.LAB/'STOP'), 'Lab STOP present'
assert os.geteuid() != 0
assert c.pwd.getpwuid(os.getuid()).pw_name == 'saiuser'
assert c.socket.gethostname().split('.')[0] == 'oa-hgx-h100-bu-02'
assert hasattr(os, 'pidfd_open') and hasattr(c.signal, 'pidfd_send_signal')

if not args.run_controlled_lab:
    print(json.dumps({
        'status': 'GUARDED_LAB_RUNNER_PREVIEW_PASS',
        'cases': ['quiet','bulk','rename','rewrite-rename'],
        'maximum_new_baseline_files': 48,
        'response_target': 'new controller-created enrolled child only',
        'rule_response_expected': 1,
        'grant_maximum_seconds': 12,
        'evidence_maximum_age_seconds': 0.5,
        'child_started': False,
        'signals_sent': 0,
        'production_runtime_changed': False
    }, indent=2))
    raise SystemExit(0)

# One invocation only; no automatic retry of uncertain outcomes.
consumed = ROOT/'controlled-run-consumed.json'
fd = os.open(consumed, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w') as f:
    json.dump({'started_utc': datetime.now(timezone.utc).isoformat()}, f)
    f.flush()
    os.fsync(f.fileno())

lock = os.open(c.LAB/'.active.lock', os.O_RDWR | os.O_NOFOLLOW)
info = os.fstat(lock)
assert stat.S_ISREG(info.st_mode) and info.st_nlink == 1
assert info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

c.endpoint_context()
before = c.original_state()
runroot = Path(tempfile.mkdtemp(prefix='run-guarded-', dir=c.LAB))
for name in manifest:
    shutil.copy2(ROOT/name, runroot/name)

print('PRIVATE_RUN', runroot, flush=True)
simulator = runroot/'endpoint_lab_simulator_20261106.py'
sim_sha = manifest[simulator.name]
results = []

try:
    with (runroot/'audit-private.jsonl').open('x') as stream:
        def audit(event, **details):
            stream.write(json.dumps({
                'utc': datetime.now(timezone.utc).isoformat(),
                'event': event, **details
            }, allow_nan=False)+'\n')
            stream.flush()
            os.fsync(stream.fileno())

        audit('guarded_lab_started', production_response_enabled=False)
        for case in ('quiet','bulk','rename','rewrite-rename'):
            assert not os.path.lexists(c.LAB/'STOP')
            assert not os.path.lexists(runroot/'STOP')
            result = c.run_case(runroot, case, simulator, sim_sha,
                                audit, operator_prearmed=True)
            results.append(result)
            audit('case_passed', **result)

        assert c.original_state() == before, 'Selected services or Git changed'
        assert sum(r['rule_response_count'] for r in results) == 1
        assert sum(r['cleanup_signal_count'] for r in results) == 0
        audit('guarded_lab_completed', rule_response_count=1)

    report = dict(
        status='GUARDED_ENROLLED_SIMULATOR_RESPONSE_PASS',
        cases=results,
        rule_response_count=1,
        cleanup_signal_count=0,
        git_and_selected_services_preserved=True,
        production_response_enabled=False,
        reviewer_decision_used_as_action_grant=False,
        dfp_or_model_invoked=False,
        general_detection_quality_accepted=False,
        audit_sha256=hashlib.sha256(
            (runroot/'audit-private.jsonl').read_bytes()).hexdigest())
    c.save_json(runroot/'public-summary.json', report)
    print(json.dumps(report, indent=2))
except BaseException:
    print('STOP_GUARDED_LAB; retain private audit; no automatic retry',
          flush=True)
    raise
finally:
    os.close(lock)
