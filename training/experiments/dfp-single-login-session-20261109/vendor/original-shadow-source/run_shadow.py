"""Explicit operator-run one-shot auth snapshot and saved-model CPU shadow; never a service."""
from datetime import datetime, timedelta, timezone
import argparse
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from adapter_core import need, FEATURES, stamp
from binding_contract import validate_binding, IMAGE, ADAPTER, WORK, CODE
from inspect_account_binding import (BINDING, BINDING_SHA, KEY, OBSERVER, CODE_PINS,
    canonical, sha, derive_reference, read_file, state)
from shadow_contract import (schedule, journal_command, project_window, validate_input, verify_result,
                             MAX_RAW_BYTES)

STORE = Path('/mnt/nexus-copilot-mQTssj')
PARSER_SHA = 'f9c9727a1b13e89cdad86dbe0675086d2c9de73404947a8b1a36694e1f984e9e'
OLD_OBSERVER = 'edrxdr-dfp-auth-prospective-pysjui5a.service'
BOOT_FILE = Path('/proc/sys/kernel/random/boot_id')


def preview():
    return dict(status='PREVIEW_ONLY_NO_VM_READS_OR_WRITES', explicit_action='--run-one-window',
        endpoint='003; current VM; current OS principal only',
        capture='One future UTC-aligned 300-second system-journal auth interval; no automatic repeat',
        timing=dict(maximum_boundary_wait_seconds=310, observation_seconds=300,
                    journal_settle_seconds=10, cpu_container_timeout_seconds=180,
                    overall_expected_limit_seconds=900),
        resources=dict(cpu=2, memory_gib=4, gpu=False, container_network=False),
        privileged_operation='sudo -n journalctl only; metadata access probe plus one bounded auth query',
        source_reference_key='Existing HMAC source-reference key, memory only; never SSH credentials',
        outputs='New private evidence directory under /mnt; stopped CPU container retained',
        source_coverage_accepted=False, semantic_account_mapping_accepted=False,
        training=False, threshold_selection=False, response=False, simulator=False,
        live_dashboard_or_catalog_changes=False, original_observer_restarted_or_extended=False)


def bounded_command(args, timeout=20, maximum=2*1024*1024, *, tolerate_exit=False):
    """Bound both pipes in memory. Never save or display a subprocess stderr/raw journal."""
    process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env={**os.environ, 'GIT_OPTIONAL_LOCKS':'0', 'LC_ALL':'C'})
    selector = selectors.DefaultSelector()
    output, errors = bytearray(), bytearray()
    for stream, target, cap in ((process.stdout,output,maximum),(process.stderr,errors,65536)):
        os.set_blocking(stream.fileno(), False)
        selector.register(stream, selectors.EVENT_READ, (target,cap))
    deadline = time.monotonic()+timeout
    try:
        while selector.get_map():
            need(time.monotonic() < deadline, 'SUBPROCESS_TIME_LIMIT')
            for event, _ in selector.select(min(.2,max(0,deadline-time.monotonic()))):
                chunk = os.read(event.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(event.fileobj)
                    continue
                target, cap = event.data
                need(len(target)+len(chunk) <= cap, 'SUBPROCESS_OUTPUT_LIMIT')
                target.extend(chunk)
        code = process.wait(timeout=max(.1,deadline-time.monotonic()))
        need(tolerate_exit or code == 0, 'SUBPROCESS_FAILED_NO_PRIVATE_STDERR_PRINTED')
        return code, bytes(output)
    finally:
        selector.close()
        if process.poll() is None:
            process.kill()  # Only our client process; CPU workload has its own container timeout.
            process.wait(timeout=5)
        process.stdout.close()
        process.stderr.close()


def write_new(path, value):
    raw = value if type(value) is bytes else canonical(value)+b'\n'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return sha(raw)


def boot_id():
    value = BOOT_FILE.read_text().strip().replace('-','')
    need(re.fullmatch('[0-9a-f]{32}',value) is not None, 'BOOT_ID_SHAPE')
    return value


def verify_artifacts(binding):
    need(sha(read_file(BINDING, 2*1024*1024, private=True)) == BINDING_SHA, 'BINDING_CHANGED')
    for name, expected in binding['checked_files'].items():
        need(sha(read_file(Path(name), 2*1024*1024)) == expected, 'ORIGINAL_MODEL_OR_SOURCE_CHANGED')
    for name, expected in {**CODE_PINS,'journal_adapter.py':PARSER_SHA}.items():
        need(sha(read_file(OBSERVER/name, 1024*1024)) == expected, 'ORIGINAL_OBSERVER_SOURCE_CHANGED')


def container_command(root, name, runtime_sha, uid, gid):
    args = ['docker','run','--name',name,'--pull=never','--network','none','--read-only',
            '--no-healthcheck','--log-driver','none','--cap-drop=ALL','--security-opt','no-new-privileges',
            '--user',f'{uid}:{gid}','--cpus','2','--memory','4g','--pids-limit','256',
            '--shm-size','128m','--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=128m',
            '--label','edrxdr.scope=one-window-auth-shadow-no-response',
            '-e','HOME=/tmp','-e','CUDA_VISIBLE_DEVICES=','-e','NVIDIA_VISIBLE_DEVICES=void',
            '-e','OMP_NUM_THREADS=2','-e','MKL_NUM_THREADS=2','-e','OPENBLAS_NUM_THREADS=2',
            '-e','PYTHONDONTWRITEBYTECODE=1','-e','PYTHONNOUSERSITE=1',
            '-e','RUNTIME_PLAN_SHA256='+runtime_sha]
    for source, destination, writable in (
        (root/'payload','/candidate',False), (root/'model-source','/code',False),
        (root/'plan','/run-plan',False), (root/'input','/run-input',False),
        (root/'model','/models',False), (root/'results','/results',True)):
        need(',' not in str(source), 'MOUNT_SEPARATOR')
        args += ['--mount',f'type=bind,src={source},dst={destination}'+('' if writable else ',readonly')]
    return args + ['--entrypoint','/usr/bin/timeout',IMAGE,'--signal=TERM','--kill-after=5s','180s',
        '/opt/conda/envs/morpheus/bin/python','-B','/candidate/shadow_worker.py']


def await_time(target, started_wall, started_mono, expected_boot, phase):
    while True:
        now = datetime.now(timezone.utc)
        elapsed = time.monotonic()-started_mono
        need(elapsed < 700 and abs((now-started_wall).total_seconds()-elapsed) <= 3,
             'CLOCK_DIVERGENCE_OR_WAIT_LIMIT')
        need(boot_id() == expected_boot, 'BOOT_CHANGED_DURING_WINDOW')
        if now >= target:
            return
        print(f'STAGE={phase}; SECONDS_REMAINING={int((target-now).total_seconds())+1}', flush=True)
        time.sleep(min(30,(target-now).total_seconds()))


def check_container(info):
    need(info['image'] == IMAGE and info['status'] == 'exited' and info['exit_code'] == 0
         and info['oom'] is False and info['network'] == 'none' and info['readonly'] is True
         and not info['device_requests'] and not info['devices'] and info['privileged'] is False,
         'CPU_CONTAINER_SCOPE_OR_EXIT_FAILED')


def run():
    import fcntl
    import pwd
    need(sys.platform.startswith('linux') and socket.gethostname().split('.')[0] == 'oa-hgx-h100-bu-02'
         and os.getuid() == os.geteuid() != 0, 'EXPECTED_VM_ORDINARY_USER_REQUIRED')
    principal = pwd.getpwuid(os.getuid()).pw_name
    need(principal == 'saiuser', 'EXPECTED_SAIUSER_WITHOUT_SUDO')
    os.umask(0o077)
    need(STORE.is_dir() and STORE.resolve() == STORE and shutil.disk_usage(STORE).free >= 10*1024**3,
         'EVIDENCE_ROOT_OR_DISK_SPACE')
    lock_fd = os.open(STORE/'.dfp-single-window-shadow.lock', os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW, 0o600)
    lock = os.fstat(lock_fd)
    need(stat.S_ISREG(lock.st_mode) and lock.st_uid == os.getuid() and lock.st_nlink == 1
         and stat.S_IMODE(lock.st_mode) == 0o600, 'LOCK_IDENTITY')
    fcntl.flock(lock_fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
    try:
        return run_locked(principal)
    finally:
        os.close(lock_fd)


def run_locked(principal):
    before = state()
    _, old_state = bounded_command(['systemctl','show',OLD_OBSERVER,'--no-pager','-p','LoadState',
                                   '-p','ActiveState','-p','SubState'], tolerate_exit=True)
    properties = dict(line.split('=',1) for line in old_state.decode().splitlines() if '=' in line)
    need(properties.get('ActiveState') in ('inactive','failed')
         or properties.get('LoadState') == 'not-found', 'OLD_OBSERVER_ACTIVE_OR_STATE_UNKNOWN')
    binding = json.loads(read_file(BINDING, 2*1024*1024, private=True))
    validate_binding(binding)
    need(binding.get('ordered_features') == list(FEATURES)
         and binding.get('feature_contract') == 'linux-journal-auth-observed-counts-engineering-0',
         'BOUND_FEATURE_ORDER_CHANGED')
    verify_artifacts(binding)
    key = read_file(KEY, 32, private=True, exact_size=32)
    subject = derive_reference(key, principal)
    matching = [m for m in binding['models'] if m['subject_ref'] == subject]
    need(len(matching) == 1, 'CURRENT_PRINCIPAL_MUST_MATCH_ONE_MODEL')
    model = matching[0]
    _, image = bounded_command(['docker','image','inspect','--format','{{.Id}}',IMAGE])
    need(image.decode().strip() == IMAGE, 'EXISTING_LOCAL_IMAGE_REQUIRED_NO_PULL')
    boot = boot_id()
    now = datetime.now(timezone.utc)
    # Small timestamp-only access probe. No journal MESSAGE requested or persisted.
    _, probe = bounded_command(journal_command(now-timedelta(seconds=300),now,boot,metadata_only=True))
    need(bool(probe.strip()), 'SYSTEM_JOURNAL_ACCESS_NOT_VERIFIED')
    del probe
    with zipfile.ZipFile(__loader__.archive) as archive:
        manifest = json.loads(archive.read('MANIFEST.json'))['files']
        payload = {name:archive.read(name) for name in manifest}
    need(all(sha(raw) == manifest[name] for name,raw in payload.items()), 'PACKAGE_CHANGED')
    directory = Path(tempfile.mkdtemp(prefix='dfp-single-window-shadow-',dir=STORE))
    print('EVIDENCE_DIRECTORY='+str(directory), flush=True)
    receipt = {'status':'ROUND_STARTED_NOT_SCORED','private_values_printed':False,
        'training_performed':False,'gpu_used':False,'response_executed':False,
        'holdout_opened':False,'raw_journal_messages_saved':False,
        'reference_key_read_in_memory_only':True,
        'source_coverage_accepted':False,'threshold_selected':False,'detection_quality_accepted':False,
        'semantic_account_mapping_accepted':False,'bert_replaced':False,'live_deployed':False,
        'original_observer_restarted_or_extended':False}
    write_new(directory/'started.json',receipt)
    try:
        for folder in ('payload','model-source','plan','input','model','results'):
            (directory/folder).mkdir(mode=0o700)
        for name, raw in payload.items():
            write_new(directory/'payload'/name,raw)
        sources = []
        for name, digest in binding['checked_files'].items():
            source = Path(name)
            if source.is_relative_to(ADAPTER/'dfencoder_cpu'):
                relative = source.relative_to(ADAPTER)
                destination = directory/'model-source'/relative
                destination.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                raw = read_file(source,2*1024*1024)
                need(sha(raw) == digest, 'ADAPTER_SOURCE_CHANGED')
                write_new(destination,raw)
                sources.append({'path':'/code/'+relative.as_posix(),'sha256':digest})
        need(any(s['path'] == '/code/dfencoder_cpu/__init__.py' for s in sources)
             and any(s['path'] == '/code/dfencoder_cpu/autoencoder.py' for s in sources), 'CPU_ADAPTER_MISSING')
        model_raw = read_file(Path(model['model_path']),2*1024*1024)
        need(sha(model_raw) == model['model_sha256'], 'MODEL_COPY_HASH')
        write_new(directory/'model/selected.pkl',model_raw)
        del model_raw
        started_wall, started_mono = datetime.now(timezone.utc), time.monotonic()
        left, right = schedule(started_wall)
        run_ref = sha(os.urandom(32))
        write_new(directory/'schedule.json', {'run_ref':run_ref,'window_start_utc':left.isoformat(),
            'window_end_utc':right.isoformat(),'settle_seconds':10,'one_round_only':True,
            'source_coverage_accepted':False})
        print('WINDOW_START_UTC='+left.isoformat(), flush=True)
        print('WINDOW_END_UTC='+right.isoformat(), flush=True)
        await_time(left,started_wall,started_mono,boot,'WAITING_FOR_WINDOW_START')
        print('STAGE=WINDOW_OPEN; OPTIONAL_NORMAL_SECOND_SSH_LOGIN_NOW; NO_ATTACK_OR_SIMULATOR',flush=True)
        await_time(right+timedelta(seconds=10),started_wall,started_mono,boot,'OBSERVING_ONE_WINDOW')
        need(state() == before,'GIT_OR_SELECTED_SERVICE_CHANGED_DURING_WAIT')
        _, raw = bounded_command(journal_command(left,right,boot),timeout=25,maximum=MAX_RAW_BYTES)
        projection = project_window(raw,key,principal,boot,left,right,run_ref)
        del raw, key, principal
        need(boot_id() == boot,'BOOT_CHANGED_AFTER_CAPTURE')
        public_counts = {k:v for k,v in projection.items() if k not in ('window','records')}
        write_new(directory/'capture-summary.json',public_counts)
        receipt.update(public_counts)
        print('CAPTURE_COUNTS='+json.dumps(public_counts),flush=True)
        if projection['window'] is None:
            verify_artifacts(binding)
            need(state() == before,'GIT_OR_SERVICE_CHANGED')
            receipt.update(status='NO_ELIGIBLE_CURRENT_ACCOUNT_RECORDS_NO_MODEL_RUN',
                           model_executed=False,git_and_selected_services_unchanged=True)
            write_new(directory/'receipt.json',receipt)
            print(json.dumps(receipt,indent=2),flush=True)
            return
        entry = {'path':'/models/selected.pkl','sha256':model['model_sha256'],'subject_ref':subject}
        bundle = dict(schema='dfp-single-window-shadow-input-1',run_ref=run_ref,
            window=projection['window'],records=projection['records'],captured_at_utc=datetime.now(timezone.utc).isoformat(),
            closed_window_observed_not_coverage_accepted=True,boot_unchanged=True,
            binding_sha256=BINDING_SHA,model_sha256=entry['sha256'],source_coverage_accepted=False)
        row = validate_input(bundle,entry,datetime.now(timezone.utc))
        input_sha = write_new(directory/'input/window-private.json',bundle)
        plan = dict(schema='dfp-single-window-shadow-plan-1',ordered_features=list(FEATURES),models=[entry],
            input_sha256=input_sha,source_files=sources,
            payload_files=[{'path':'/candidate/'+n,'sha256':sha(r)} for n,r in payload.items()])
        plan_sha = write_new(directory/'plan/runtime.json',plan)
        verify_artifacts(binding)
        need(state() == before,'GIT_OR_SERVICE_CHANGED_BEFORE_MODEL')
        name = 'edrxdr-dfp-shadow-'+directory.name.rsplit('-',1)[-1]
        print('CONTAINER='+name,flush=True)
        write_new(directory/'container.json',{'name':name,'image':IMAGE,'worker_deadline_seconds':180,
                                             'retained':True,'response_allowed':False})
        code, console = bounded_command(container_command(directory,name,plan_sha,os.getuid(),os.getgid()),
                                        timeout=220,maximum=4*1024*1024,tolerate_exit=True)
        # Model/library output is not printed or stored. Only the exact aggregate protocol line is parsed.
        lines = [line[len(b'RESULT_JSON='):] for line in console.splitlines() if line.startswith(b'RESULT_JSON=')]
        del console
        fmt = ('{"image":{{json .Image}},"status":{{json .State.Status}},"exit_code":{{json .State.ExitCode}},'
            '"oom":{{json .State.OOMKilled}},"network":{{json .HostConfig.NetworkMode}},'
            '"readonly":{{json .HostConfig.ReadonlyRootfs}},"privileged":{{json .HostConfig.Privileged}},'
            '"devices":{{json .HostConfig.Devices}},"device_requests":{{json .HostConfig.DeviceRequests}}}')
        _, container_raw = bounded_command(['docker','inspect','--format',fmt,name])
        container = json.loads(container_raw)
        write_new(directory/'container-closure.json',container)
        check_container(container)
        need(code == 0 and len(lines) == 1,'WORKER_RESULT_OR_CLIENT_EXIT')
        summary = json.loads(lines[0])
        need(summary.get('status') == 'NATIVE_CPU_FRESH_SHADOW_WORKER_COMPLETE','WORKER_RESULT_STATUS')
        result_raw = read_file(directory/'results/score-private.json',2*1024*1024,private=True)
        need(sha(result_raw) == summary.get('score_file_sha256'),'SCORE_FILE_PIN')
        result = json.loads(result_raw)
        scored_at = verify_result(result,bundle,entry,input_sha,BINDING_SHA,datetime.now(timezone.utc))
        need(summary.get('native_reconstruction_error') == result['score']['score']
             and summary.get('actual_morpheus_pipeline_executed') is True,
             'AGGREGATE_RESULT_DISAGREES_WITH_PRIVATE_SCORE')
        need(sha(read_file(directory/'input/window-private.json',2*1024*1024,private=True)) == input_sha,
             'NEW_INPUT_CHANGED_DURING_INFERENCE')
        verify_artifacts(binding)
        need(state() == before and boot_id() == boot,'GIT_SERVICE_OR_BOOT_CHANGED_AFTER_MODEL')
        receipt.update(status='ONE_NEW_AUTH_WINDOW_NATIVE_MORPHEUS_CPU_SHADOW_VERIFIED',
            window_start_utc=left.isoformat(),window_end_utc=right.isoformat(),
            scored_at_utc=scored_at.isoformat(),model_executed=True,
            actual_morpheus_pipeline_executed=True,model_inference_calls=2,
            native_reconstruction_error=result['score']['score'],
            score_is_not_probability_severity_or_attack_verdict=True,
            direct_vs_pipeline_absolute_delta=result['direct_vs_pipeline_absolute_delta'],
            source_coverage_accepted=False,current_account_reference_consistent_not_semantically_accepted=True,
            writer_process_attribution_verified=False,current_finding_linked=False,
            original_artifacts_unchanged=True,git_and_selected_services_unchanged=True,
            private_score_file_hash_verified=True,container_retained=True)
        write_new(directory/'receipt.json',receipt)
        print(json.dumps(receipt,indent=2),flush=True)
        print('RESULT=ONE_NEW_AUTH_WINDOW_NATIVE_MORPHEUS_CPU_SHADOW_VERIFIED',flush=True)
    except BaseException as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch('[A-Z0-9_]+',str(exc)) else type(exc).__name__
        write_new(directory/'stopped.json',dict(status='STOPPED_KEEP_EVIDENCE_NO_AUTOMATIC_RETRY',code=code,
            cpu_worker_has_180_second_internal_deadline=True,private_values_printed=False))
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-one-window',action='store_true')
    args = parser.parse_args()
    if args.run_one_window:
        run()
    else:
        print(json.dumps(preview(),indent=2))
