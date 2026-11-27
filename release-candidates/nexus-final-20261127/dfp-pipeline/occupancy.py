"""Passive GPU occupancy attribution. No model, allocation, stop or guard change."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import xml.etree.ElementTree as ET

GPU = 'GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11'
UNITS = ('nexus-severity-warm-scorer.service', 'nexus-severity-dev-shadow.service',
    'nexus-all-events-prod-3006.service', 'nexus-endpoint-triage-staging-3192.service')


def need(ok, code):
    if not ok:
        raise ValueError(code)


def command(args, cap=65536):
    result = subprocess.run(args, capture_output=True, text=True, timeout=20)
    need(result.returncode == 0 and len(result.stdout.encode()) <= cap, 'READ_COMMAND_FAILED_OR_BOUND')
    return result.stdout


def read_process(pid):
    need(type(pid) is int and pid > 0, 'PID')
    folder = Path('/proc') / str(pid)
    try:
        status = (folder / 'status').read_text()
        fields = dict(line.split(':', 1) for line in status.splitlines() if ':' in line)
        owner = int(fields['Uid'].split()[0])
        parent = int(fields['PPid'].strip())
        comm = (folder / 'comm').read_text().strip()[:80]
        groups = (folder / 'cgroup').read_text()
        ids = re.findall(r'(?:/docker/|docker-)([0-9a-f]{64})(?:[./\n]|$)', groups)
        return {'pid': pid, 'parent_pid': parent, 'same_uid_as_checker': owner == os.getuid(),
            'comm': comm, 'container_ids': list(dict.fromkeys(ids)), 'present': True}
    except (OSError, KeyError, ValueError):
        return {'pid': pid, 'present': False}


def descendants(pid):
    seen, pending = set(), [pid]
    for _ in range(12):
        if not pending:
            break
        next_level = []
        for current in pending:
            if current in seen:
                continue
            seen.add(current)
            need(len(seen) <= 128, 'SERVICE_DESCENDANT_BOUND')
            try:
                raw = (Path('/proc') / str(current) / 'task' / str(current) / 'children').read_text()
                next_level.extend(int(value) for value in raw.split())
            except OSError:
                pass
        pending = next_level
    return seen


def observed_container_names(pids):
    names = set()
    for pid in pids:
        info = read_process(pid)
        if not info.get('present') or not info.get('same_uid_as_checker') or info.get('comm') != 'docker':
            continue
        # Inspect only the --name value from an owned Docker CLI; never export args/env.
        try:
            raw = (Path('/proc') / str(pid) / 'cmdline').read_bytes()
            need(len(raw) <= 32768, 'COMMAND_METADATA_BOUND')
            args = [value.decode('utf-8') for value in raw.split(b'\0') if value]
            for index, value in enumerate(args):
                if value == '--name' and index + 1 < len(args):
                    name = args[index + 1]
                elif value.startswith('--name='):
                    name = value.split('=', 1)[1]
                else:
                    continue
                if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', name):
                    names.add(name)
        except (OSError, UnicodeError, ValueError):
            pass
    return names


def container_metadata(identifier):
    need(re.fullmatch(r'[0-9a-f]{64}', identifier), 'CONTAINER_ID')
    fmt = '{"id":{{json .Id}},"name":{{json .Name}},"image_id":{{json .Image}},"compose_project":{{json (index .Config.Labels "com.docker.compose.project")}},"compose_service":{{json (index .Config.Labels "com.docker.compose.service")}}}'
    return json.loads(command(['docker', 'inspect', '--format', fmt, identifier]))


def mib(value):
    match = re.fullmatch(r'(\d+) MiB', value.strip())
    return int(match[1]) if match else None


def main():
    need(socket.gethostname() == 'oa-hgx-h100-bu-02' and Path.home() == Path('/home/saiuser') and os.getuid() != 0, 'VM02_ACCOUNT')
    services, members, names = {}, {}, {}
    for unit in UNITS:
        raw = command(['systemctl', '--user', 'show', unit, '-p', 'MainPID', '-p', 'ActiveState', '-p', 'SubState', '-p', 'ControlGroup'])
        row = dict(line.split('=', 1) for line in raw.splitlines() if '=' in line)
        services[unit] = row
        pid = int(row.get('MainPID', '0'))
        members[unit] = descendants(pid) if pid else set()
        names[unit] = observed_container_names(members[unit])
    raw = command(['nvidia-smi', '-q', '-x', '-i', GPU], 2 * 1024 * 1024)
    root = ET.fromstring(raw)
    devices = root.findall('gpu')
    need(len(devices) == 1 and devices[0].findtext('uuid') == GPU, 'GPU_IDENTITY')
    device = devices[0]
    processes = []
    for entry in device.findall('./processes/process_info'):
        pid = int(entry.findtext('pid'))
        info = read_process(pid)
        chain, current, seen = [], pid, set()
        for _ in range(16):
            if current <= 0 or current in seen:
                break
            seen.add(current)
            point = read_process(current)
            chain.append(current)
            if not point.get('present'):
                break
            current = point['parent_pid']
        matches = [unit for unit, pids in members.items() if set(chain) & pids]
        containers = []
        for identifier in info.get('container_ids', []):
            try:
                metadata = container_metadata(identifier)
                container_name = (metadata.get('name') or '').lstrip('/')
                metadata['named_by_observed_service_docker_cli'] = [unit for unit, values in names.items() if container_name in values]
                containers.append(metadata)
            except Exception as error:
                containers.append({'id': identifier, 'metadata_error_type': type(error).__name__})
        processes.append({'pid': pid, 'process_type': entry.findtext('type'),
            'process_basename': Path(entry.findtext('process_name') or '').name[:120],
            'used_memory_mib': mib(entry.findtext('used_memory') or ''),
            'process_metadata': info, 'observed_service_ancestry_matches': matches,
            'containers': containers})
    used = mib(device.findtext('./fb_memory_usage/used') or '')
    utilization = device.findtext('./utilization/gpu_util')
    report = {'schema': 'nexus-gpu-occupancy-passive-review-1',
        'status': 'GPU_OCCUPANCY_METADATA_COLLECTED_NO_CHANGES',
        'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'gpu_uuid': GPU,
        'memory_total_mib': mib(device.findtext('./fb_memory_usage/total') or ''),
        'memory_used_mib': used, 'memory_free_mib': mib(device.findtext('./fb_memory_usage/free') or ''),
        'utilization': utilization, 'reported_processes': processes,
        'observed_services': services,
        'service_docker_container_name_observations': {unit: sorted(value) for unit, value in names.items()},
        'old_resource_guard_pass': used is not None and used < 1024 and utilization is not None and utilization.strip() == '0 %',
        'guard_changed': False, 'resource_reallocation_authorized_by_checker': False,
        'processes_stopped': 0, 'model_invocations': 0, 'gpu_allocated_by_checker': False,
        'candidate_database_writes': 0, 'services_changed': False, 'raw_logs_exported': False,
        'process_arguments_or_environment_exported': False,
        'limitations': ['PID/container associations are point-in-time observations.',
            'Unknown processes are not approved for stopping.',
            'Free VRAM alone does not establish performance isolation or authorize concurrent inference.']}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'GPU_OCCUPANCY_REVIEW_STOP_NO_CHANGES', 'error_type': type(error).__name__,
            'reason': str(error)[:100] if isinstance(error, ValueError) else 'Passive review stopped.'}))
        raise SystemExit(1)
