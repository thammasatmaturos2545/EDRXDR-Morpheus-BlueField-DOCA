"""Operator-started bounded lab only. Does not install a service or alter Wazuh/FIM config."""
import argparse
import fcntl
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import select
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from endpoint_lab_rule_20261106 import Rule, may_respond, need, RULE_ID, MIN_DISTINCT_FILES, WINDOW_SECONDS
from endpoint_lab_linux_20261106 import Watch, BoundChild

LAB = Path('/var/tmp/edrxdr-response-lab')
REPO = Path('/home/saiuser/EDRXDR-Morpheus')
NAMES = ('endpoint_lab_controller_20261106.py', 'endpoint_lab_rule_20261106.py',
         'endpoint_lab_linux_20261106.py', 'endpoint_lab_simulator_20261106.py',
         'test_endpoint_lab_20261106.py')
ENV = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0', 'PYTHONDONTWRITEBYTECODE': '1'}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def read_command(args, cwd=None):
    result = subprocess.run(args, cwd=cwd, env=ENV, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=False)
    need(result.returncode == 0 and len(result.stdout) <= 2 * 1024 * 1024, 'METADATA_READ_FAILED')
    return result.stdout

def original_state():
    result = {}
    for index, command in enumerate((['git', 'rev-parse', 'HEAD'],
            ['git', 'status', '--porcelain=v1', '-z'],
            ['git', 'diff', '--cached', '--raw', '--no-abbrev', '-z'])):
        result['git_' + str(index)] = sha(read_command(command, REPO))
    for unit in ('nexus-all-events-prod-3006.service', 'nexus-live-indexer.service'):
        result[unit] = sha(read_command(['systemctl', '--user', 'show', unit, '--no-pager',
            '-p', 'ActiveState', '-p', 'SubState', '-p', 'MainPID', '-p', 'WorkingDirectory']))
    result['local_agent'] = sha(read_command(['systemctl', 'show', 'wazuh-agent.service', '--no-pager',
        '-p', 'ActiveState', '-p', 'SubState', '-p', 'MainPID']))
    return result

def endpoint_context():
    lines = read_command(['docker', 'exec', 'wazuh-wazuh.manager-1',
                          '/var/ossec/bin/agent_control', '-i', '003']).decode(errors='replace').splitlines()
    fields = {}
    for line in lines:
        key, colon, value = line.partition(':')
        if colon:
            fields[key.strip().lower()] = value.strip()
    need(fields.get('agent id') == '003' and fields.get('agent name') == socket.gethostname()
         and fields.get('status') == 'Active' and fields.get('operating system', '').startswith('Linux'),
         'AGENT003_LOCAL_CONTEXT_CHANGED')

def check_root():
    need(LAB.parent.resolve() == LAB.parent, 'LAB_PARENT_SYMLINK')
    if not os.path.lexists(LAB):
        return False
    info = LAB.lstat()
    need(stat.S_ISDIR(info.st_mode) and LAB.resolve() == LAB and not os.path.ismount(LAB)
         and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700, 'LAB_ROOT_NOT_PRIVATE_OWNED_DIRECTORY')
    marker = LAB / '.scope.json'
    if not os.path.lexists(marker):
        need(not list(LAB.iterdir()), 'EXISTING_UNMARKED_LAB_NOT_EMPTY')
    else:
        need(marker.is_file() and not marker.is_symlink() and marker.stat().st_size <= 1024,
             'LAB_MARKER_PATH')
        need(json.loads(marker.read_bytes()) == scope_marker(), 'LAB_MARKER_MISMATCH')
    return True

def scope_marker():
    return dict(schema='owned-endpoint-response-lab-1', agent_id='003',
                host='oa-hgx-h100-bu-02', purpose='controller-created-files-and-simulators-only')

def save_json(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n')

def run_case(runroot, case, simulator, simulator_sha, audit, *, operator_prearmed=False):
    need(operator_prearmed is True, 'EXPLICIT_LAB_PREARM_REQUIRED')
    directory = runroot / case
    directory.mkdir(mode=0o700)
    files = {}
    nonce = secrets.token_hex(32)
    for index in range(12):
        name = f'sample-{index:02d}.txt'
        path = directory / name
        with path.open('xb') as stream:
            stream.write(('New helper-owned baseline file ' + str(index) + '\n' + 'A' * 128).encode())
        info = path.stat()
        files[name] = [info.st_dev, info.st_ino]
    save_json(directory / 'baseline.json', {'files': files, 'nonce': nonce})
    detector = Rule(set(files))
    responses = cleanup_signals = decisions = 0
    child = bound = watch = None
    error = None
    started = time.monotonic()
    try:
        watch = Watch(directory)
        args = [sys.executable, '-B', str(simulator), '--case', case, '--directory', str(directory)]
        child = subprocess.Popen(args, cwd=directory, env=ENV, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        need(select.select([child.stdout], [], [], 4)[0]
             and child.stdout.readline().strip() == b'READY', 'CHILD_READINESS_FAILED')
        bound = BoundChild(child, args, directory, Path(sys.executable).resolve())
        audit('child_enrolled', case=case, identity_contract='boot-pidstart-parent-uid-exe-cwd-argv-pidns-pidfd-1',
              child_identity=dict(pid=child.pid, start_ticks=bound.initial['start_ticks'],
                  parent_pid=bound.initial['parent_pid'], uids=bound.initial['uids'],
                  cwd=bound.initial['cwd'], executable=bound.initial['executable'],
                  pid_namespace=bound.initial['pid_namespace'], boot_id=bound.initial['boot_id'],
                  command_sha256=sha(bound.initial['command']), simulator_sha256=simulator_sha,
                  pidfd_held=True))
        from guarded_lab_response import GuardedResponse
        initial = dict(bound.initial)
        initial['command'] = initial['command'].hex()
        issued = time.monotonic()
        grant = dict(
            contract='enrolled-simulator-response-grant-1',
            run_ref=sha(nonce.encode()),
            child_ref=sha(json.dumps(initial, sort_keys=True).encode()),
            rule_sha256=sha(Path(__file__).with_name(
                'endpoint_lab_rule_20261106.py').read_bytes()),
            issued_at=issued, expires_at=min(bound.deadline, issued+12),
            scope='controller-created-child-only',
            action='SIGTERM', operator_prearmed=True)
        guarded = GuardedResponse(bound, grant, time.monotonic,
            lambda: (runroot/'STOP').exists() or (LAB/'STOP').exists()
            or sha(simulator.read_bytes()) != simulator_sha)
        audit('lab_response_prearmed', run_ref=grant['run_ref'],
              child_ref=grant['child_ref'], rule_sha256=grant['rule_sha256'])
        child.stdin.write(('GO ' + nonce + '\n').encode())
        child.stdin.flush()
        child.stdin.close()
        deadline = time.monotonic() + 9
        while True:
            events = watch.read(0.05)
            for kind, name, cookie in events:
                observed = time.monotonic()
                decision = detector.feed(kind, name, cookie, observed)
                audit('file_event', case=case, kind=kind, helper_file_name=name,
                      rename_cookie=cookie, observed_monotonic=observed,
                      source='local-inotify', writer_process_attributed=False)
                if decision is None:
                    continue
                decisions += 1
                audit('lab_rule_match', case=case, rule=decision)
                switch_off = (runroot / 'STOP').exists() or (LAB / 'STOP').exists()
                fresh = time.monotonic() - observed <= 0.5
                identity_matches = bound.matches() and sha(simulator.read_bytes()) == simulator_sha
                if may_respond(decision, identity_matches, switch_off, bool(responses), fresh):
                    guarded.respond(dict(
                        run_ref=grant['run_ref'], child_ref=grant['child_ref'],
                        rule_sha256=grant['rule_sha256'],
                        evidence_ref=decision['evidence_sha256'],
                        observed_at=observed, source_mode='controlled-test',
                        rule_matched=True), audit)
                    responses += 1
                else:
                    audit('response_held', case=case, kill_switch=switch_off,
                          identity_matches=identity_matches, fresh=fresh)
            if child.poll() is not None and not events:
                break
            need(time.monotonic() <= deadline, 'LAB_CASE_DEADLINE')
        changed_extensions = sum((directory / name).with_suffix('.review').exists() for name in files)
        result = dict(case=case, decisions=decisions, rule_response_count=responses,
            child_return_code=child.returncode, renamed_helper_files=changed_extensions,
            processing_seconds=round(time.monotonic() - started, 3), cleanup_signal_count=0,
            filesystem_source='local-inotify-scratch-only', writer_process_attribution_verified=False,
            target='registered-simulator-child-only')
        if case == 'rewrite-rename':
            need(responses == 1 and decisions == 1 and child.returncode == -signal.SIGTERM
                 and MIN_DISTINCT_FILES <= changed_extensions < 12, 'CONTROLLED_RESPONSE_POSTCONDITION_FAILED')
            result['stopped_before_all_helper_files_processed'] = True
        else:
            need(responses == 0 and decisions == 0 and child.returncode == 0,
                 'NORMAL_CASE_WAS_INTERRUPTED_OR_MATCHED')
        return result
    except BaseException as exc:
        error = exc
        raise
    finally:
        if child is not None:
            if child.stdin is not None and not child.stdin.closed:
                child.stdin.close()
            if child.poll() is None and bound is not None and not bound.signalled and bound.matches():
                try:
                    bound.stop_once(audit, 'failed_test_cleanup')
                    cleanup_signals += 1
                except Exception:
                    audit('cleanup_requires_review', case=case, child_alarm_seconds=20)
            if child.poll() is None:
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    audit('child_completion_unverified', case=case, child_alarm_seconds=20)
            if child.stdout is not None:
                child.stdout.close()
        if bound is not None:
            bound.close()
        if watch is not None:
            watch.close()
        if error is not None:
            audit('case_stopped', case=case, cleanup_signal_count=cleanup_signals,
                  child_exited=(child is None or child.poll() is not None))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-lab-test', action='store_true')
    args = parser.parse_args()
    need(socket.gethostname().split('.')[0] == 'oa-hgx-h100-bu-02'
         and pwd.getpwuid(os.getuid()).pw_name == 'saiuser' and os.geteuid() != 0,
         'EXPECTED_HOST_AND_SAIUSER_WITHOUT_SUDO')
    need(hasattr(os, 'pidfd_open') and hasattr(signal, 'pidfd_send_signal'), 'PIDFD_UNAVAILABLE')
    endpoint_context()
    before = original_state()
    exists = check_root()
    need(not (LAB / 'STOP').exists(), 'LAB_KILL_SWITCH_PRESENT')
    with zipfile.ZipFile(sys.argv[0]) as package:
        manifest = json.loads(package.read('SHA256.json'))
        payload = {name: package.read(name) for name in NAMES}
    need(all(sha(raw) == manifest[name] for name, raw in payload.items()), 'PACKAGE_SOURCE_DIGEST')
    print('MODE=' + ('BOUNDED_LAB_FILE_RULE_AND_REGISTERED_CHILD_RESPONSE' if args.run_lab_test else 'READ_ONLY_PREVIEW'))
    print('AGENT=003; HOST=oa-hgx-h100-bu-02; LAB=/var/tmp/edrxdr-response-lab')
    print(f'RULE={RULE_ID}; DISTINCT_FILES={MIN_DISTINCT_FILES}; PROCESSING_WINDOW_SECONDS={WINDOW_SECONDS}')
    print('CASES=quiet,bulk,rename,rewrite-rename; MAX_FILES_PER_CASE=12; ACTION=SIGTERM_TO_ENROLLED_CHILD_ONLY')
    print('NO_ENCRYPTION=True; NO_EXISTING_FILE_DELETION=True; NO_WAZUH_CONFIG_OR_SERVICE_CHANGES=True')
    if not args.run_lab_test:
        print('RESULT=ENDPOINT_LAB_RESPONSE_PREVIEW_PASS; FILES_WRITTEN=False; CHILD_STARTED=False')
        return
    os.umask(0o077)
    os.nice(10)
    if not exists:
        LAB.mkdir(mode=0o700)
    check_root()
    marker = LAB / '.scope.json'
    if not marker.exists():
        save_json(marker, scope_marker())
    lock_fd = os.open(LAB / '.active.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    lock_info = os.fstat(lock_fd)
    need(stat.S_ISREG(lock_info.st_mode) and lock_info.st_nlink == 1
         and lock_info.st_uid == os.getuid() and stat.S_IMODE(lock_info.st_mode) == 0o600,
         'LAB_LOCK_SCOPE')
    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # Held until this operator process exits.
    runroot = Path(tempfile.mkdtemp(prefix='run-', dir=LAB))
    print('LAB_RUN_DIRECTORY=' + str(runroot), flush=True)
    for name, raw in payload.items():
        with (runroot / name).open('xb') as stream:
            stream.write(raw)
    print('CHECK=synthetic_policy_identity_and_native_primitive_tests', flush=True)
    subprocess.run([sys.executable, '-B', str(runroot / 'test_endpoint_lab_20261106.py')],
                   check=True, timeout=60, env=ENV)
    simulator = runroot / 'endpoint_lab_simulator_20261106.py'
    results = []
    with (runroot / 'audit-private.jsonl').open('x', encoding='utf-8') as stream:
        def audit(event, **details):
            stream.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(), event=event, **details)) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        audit('lab_started', agent_id='003', general_response_enabled=False)
        for case in ('quiet', 'bulk', 'rename', 'rewrite-rename'):
            need(not (LAB / 'STOP').exists() and not (runroot / 'STOP').exists(), 'KILL_SWITCH_STOP')
            print('CASE=' + case, flush=True)
            result = run_case(runroot, case, simulator, manifest[simulator.name], audit)
            results.append(result)
            audit('case_passed', **result)
        need(original_state() == before, 'GIT_OR_SELECTED_SERVICES_CHANGED')
        need(sum(r['rule_response_count'] for r in results) == 1
             and all(r['cleanup_signal_count'] == 0 for r in results), 'ACTION_ACCOUNTING_FAILED')
        summary = dict(status='ENDPOINT_LAB_FILE_RULE_RESPONSE_PASS_NOT_DEPLOYED',
            lab_run_directory=str(runroot), agent_id='003', cases=results,
            registered_simulator_response_count=1, unrelated_process_targets=0,
            real_malware_or_encryption_used=False, existing_project_files_modified=False,
            git_and_selected_services_preserved=True, wazuh_config_changed=False,
            new_global_collector_or_service_installed=False, model_or_gpu_invoked_by_helper=False,
            dfp_connected_to_this_lab_rule=False, nexus_alert_published=False,
            general_detection_quality_accepted=False, production_automated_response_enabled=False,
            other_agents_enabled=False, lab_auto_response_tested=True,
            native_pidfd_unit_check_also_stops_one_own_test_child=True,
            inotify_is_not_writer_process_attribution=True)
        audit('lab_complete', response_count=1, deployed=False)
    summary['private_audit_sha256'] = sha((runroot / 'audit-private.jsonl').read_bytes())
    summary['controller_source_sha256'] = manifest['endpoint_lab_controller_20261106.py']
    summary['rule_source_sha256'] = manifest['endpoint_lab_rule_20261106.py']
    save_json(runroot / 'public-summary.json', summary)
    print(json.dumps(summary, indent=2))

if __name__ == '__main__':
    raise SystemExit('CANDIDATE_ONLY: use a separately reviewed lab runner')
