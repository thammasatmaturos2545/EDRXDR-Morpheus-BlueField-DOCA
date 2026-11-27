"""Pure guards and durable private attempt bookkeeping; no CUDA imports."""
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3

VERSION = 'nexus-dfp-experimental-coexist-v2'
GPU = 'GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11'
WARM_PID = 1044498
WARM_CONTAINER = '2c376c1735c92bb13bc584f120c4a5b591189f03c61b010d13d9351c108989bf'
WARM_IMAGE = 'sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e'
IMAGE = 'sha256:065b16bb1ddbe5eff0214fd295f89b73b73a953eaacfe8612a00873d55cb2bca'
MODEL = 'b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e'
BOOK_START = datetime.fromisoformat('2026-11-21T15:00:00+00:00')
BOOK_END = datetime.fromisoformat('2026-11-21T17:00:00+00:00')
FEATURES = ['ssh_auth_success', 'ssh_auth_failure', 'pam_session_open',
    'pam_session_close', 'pam_auth_failure', 'sudo_invocation']
QUALITY_FLAGS = ('window_closure_approved', 'source_coverage_accepted',
    'source_sync_completeness_validated', 'eligibility_policy_approved',
    'model_scope_approved', 'risk_quality_approved', 'detection_quality_accepted',
    'ai_severity_calibrated', 'production_ready', 'automated_response_allowed',
    'inference_dispatch_allowed')


def need(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def booking(now):
    need(isinstance(now, datetime) and now.tzinfo is not None, 'BOOKING_TIME_ZONE')
    remaining = (BOOK_END - now).total_seconds()
    need(BOOK_START <= now and remaining >= 300, 'OUTSIDE_BOOKING_OR_TOO_LITTLE_TIME')
    return remaining



LUCKY_PID = 1957835
LUCKY_CONTAINER = 'ce866e9a0c20da8d565e604e873d4002c201f1ca1de1b882bc959f5806f1746e'
LUCKY_IMAGE = 'sha256:e3e01bd2e27fba37f18ee96d30929c36d323c50a24913f5add50a88b43564e82'
LUCKY_NAME = 'luckyfive_kafka-morpheus-auth-1'

def warm_identity(row, current_uid):
    return (
        row['pid'] == WARM_PID
        and row['uid'] == current_uid
        and row['container_id'] == WARM_CONTAINER
        and row['container_name'] == 'nexus-severity-warm-scorer'
        and row['image_id'] == WARM_IMAGE
        and row['service_container_name_link_verified'] is True
    )

def lucky_identity(row):
    return (
        row['pid'] == LUCKY_PID
        and row['uid'] == 0
        and row['container_id'] == LUCKY_CONTAINER
        and row['container_name'] == LUCKY_NAME
        and row['image_id'] == LUCKY_IMAGE
    )

def resource(snapshot, current_uid):
    need(snapshot['gpu_uuid'] == GPU
         and 'H100' in snapshot['name'], 'GPU_SCOPE')

    need(type(snapshot['memory_free_mib']) is int
         and snapshot['memory_free_mib'] >= 16384,
         'GPU_FREE_MEMORY_GUARD')

    need(type(snapshot['memory_used_mib']) is int
         and 0 <= snapshot['memory_used_mib'] <= 3072,
         'BASELINE_MEMORY_GUARD')

    need(snapshot['utilization_percent'] == 0,
         'GPU_ACTIVE_BEFORE_JOB')

    rows = snapshot['processes']

    need(len(rows) == 2, 'UNEXPECTED_GPU_PROCESS_COUNT')

    need(sum(warm_identity(row, current_uid)
             for row in rows) == 1,
         'WARM_IDENTITY_MISMATCH')

    need(sum(lucky_identity(row)
             for row in rows) == 1,
         'LUCKYFIVE_IDENTITY_MISMATCH')

    return {
        'policy_version': VERSION,
        'legacy_idle_guard_unchanged': True,
        'baseline_memory_mib': snapshot['memory_used_mib'],
        'minimum_free_mib': 16384,
        'maximum_pytorch_allocator_mib': 4096,
        'maximum_device_memory_increase_watchdog_mib': 6144,
        'maximum_runtime_seconds': 180,
        'maximum_windows': 4,
        'maximum_event_associations': 512,
        'protected_existing_gpu_pid': WARM_PID,
        'protected_coexisting_gpu_pid': LUCKY_PID,
        'hard_gpu_compute_or_vram_isolation_claimed': False
    }


def candidates(rows):
    need(isinstance(rows, list) and 1 <= len(rows) <= 4, 'BATCH_COUNT')
    keys, memberships = set(), set()
    for row in rows:
        need(isinstance(row, dict), 'CANDIDATE_OBJECT')
        key = row['window_key']
        need(isinstance(key, str) and re.fullmatch(r'[0-9a-f]{64}', key) and key not in keys, 'WINDOW_KEY')
        keys.add(key)
        need(type(row['window_revision']) is int and row['window_revision'] >= 1, 'WINDOW_REVISION')
        need(row['feature_order'] == FEATURES and set(row['features']) == set(FEATURES), 'FEATURE_ORDER')
        counts = [row['features'][name] for name in FEATURES]
        need(all(type(value) is int and value >= 0 for value in counts), 'FEATURE_COUNTS')
        members = row['membership_refs']
        need(isinstance(members, list) and members and len(members) == len(set(members)), 'MEMBERSHIP_UNIQUE')
        need(all(isinstance(uid, str) and re.fullmatch(r'[0-9a-f]{64}', uid) for uid in members), 'MEMBERSHIP_UID')
        need(not (memberships & set(members)), 'CROSS_WINDOW_MEMBERSHIP')
        memberships.update(members)
        need(sum(counts) == len(members), 'FEATURE_MEMBERSHIP_COUNT')
        need(row['snapshot_membership_reconciled'] is True and row['model_inference_executed'] is False, 'INPUT_INFERENCE_STATE')
        need(all(row.get(flag) is False for flag in QUALITY_FLAGS), 'INPUT_QUALITY_FLAGS')
    need(len(memberships) <= 512, 'ASSOCIATION_LIMIT')
    return len(memberships)


def validate_results(inputs, scores, summary, result_raw, job_sha):
    candidates(inputs)
    need(summary['status'] == 'DFP_CANDIDATE_EXPERIMENTAL_GPU_PASS', 'GPU_SUMMARY_STATUS')
    need(summary['canary_max_absolute_difference'] == 0.0 and summary['canary_windows'] == 4, 'CANARY_PARITY')
    need(summary['result_sha256'] == sha(result_raw) and summary['experimental_job_scope_sha256'] == job_sha, 'RESULT_PIN')
    need(len(scores) == len(inputs) == summary['new_scored_windows'], 'RESULT_COUNT')
    need(summary['event_associations'] == sum(len(row['membership_refs']) for row in inputs), 'RESULT_ASSOCIATIONS')
    need(summary['training_performed'] is False and summary['scaler_metadata_unchanged'] is True, 'MODEL_STATE_FLAGS')
    immutable = ('window_key', 'window_revision', 'window_start_utc', 'subject_ref',
        'endpoint_ref', 'feature_order', 'features', 'membership_refs', 'snapshot_membership_reconciled')
    for source, row in zip(inputs, scores):
        need(all(row[field] == source[field] for field in immutable), 'RESULT_MEMBERSHIP_OR_IDENTITY')
        need(row['model_sha256'] == MODEL and row['gpu_backend'] == 'native_morpheus_dfp', 'RESULT_MODEL')
        need(row['experimental_job_scope_sha256'] == job_sha and row['model_inference_executed'] is True, 'RESULT_JOB')
        need(row.get('ai_severity') is None, 'NO_CALIBRATED_SEVERITY')
        need(all(row.get(flag) is False for flag in QUALITY_FLAGS), 'RESULT_QUALITY_FLAGS')
        value = row['raw_anomaly_score']
        need(type(value) in (int, float) and math.isfinite(value) and value >= 0, 'RESULT_SCORE')


def job_keys(rows, config_sha):
    candidates(rows)
    return [sha(canonical([MODEL, config_sha, row['window_key'], row['window_revision']]).encode()) for row in rows]


def open_ledger(path):
    need(path.resolve() == path and not path.is_symlink(), 'LEDGER_PATH')
    if not path.exists():
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(descriptor)
    if os.name == 'posix':
        info = path.stat()
        need(info.st_uid == os.getuid() and info.st_mode & 0o077 == 0, 'LEDGER_PERMISSIONS')
    need(path.stat().st_size <= 16 * 1024 * 1024, 'LEDGER_SIZE_BOUND')
    con = sqlite3.connect(path, timeout=5)
    con.execute('PRAGMA synchronous=FULL')
    con.execute('CREATE TABLE IF NOT EXISTS attempts (job_key TEXT PRIMARY KEY, state TEXT NOT NULL, run_directory TEXT NOT NULL, batch_sha TEXT NOT NULL, result_sha TEXT)')
    con.commit()
    return con


def reserve_attempts(con, keys, run_directory, batch_sha):
    need(keys and len(keys) == len(set(keys)), 'JOB_KEYS')
    with con:
        con.execute('BEGIN IMMEDIATE')
        for key in keys:
            need(con.execute('SELECT 1 FROM attempts WHERE job_key=?', (key,)).fetchone() is None, 'PRIOR_DISPATCH_REQUIRES_RECONCILIATION_NO_RETRY')
            con.execute("INSERT INTO attempts VALUES (?,'dispatched',?,?,NULL)", (key, str(run_directory), batch_sha))


def mark_committed(con, keys, run_directory, result_sha):
    with con:
        con.execute('BEGIN IMMEDIATE')
        for key in keys:
            row = con.execute('SELECT state,run_directory FROM attempts WHERE job_key=?', (key,)).fetchone()
            need(row == ('dispatched', str(run_directory)), 'LEDGER_COMMIT_STATE')
            con.execute("UPDATE attempts SET state='committed',result_sha=? WHERE job_key=?", (result_sha, key))


def commit_private_scores(con, inputs, scores, evidence):
    need(len(inputs) == len(scores) and bool(inputs), 'COMMIT_COUNT')
    with con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('CREATE TABLE IF NOT EXISTS score_evidence (window_key TEXT NOT NULL,revision INTEGER NOT NULL,model_sha TEXT NOT NULL,evidence TEXT NOT NULL,PRIMARY KEY(window_key,revision,model_sha))')
        for candidate, score in zip(inputs, scores):
            key, revision = candidate['window_key'], candidate['window_revision']
            need(score['window_key'] == key and score['window_revision'] == revision and score['model_sha256'] == MODEL, 'COMMIT_RESULT_IDENTITY')
            value = score['raw_anomaly_score']
            need(type(value) in (int, float) and math.isfinite(value) and value >= 0, 'COMMIT_SCORE')
            need(con.execute('SELECT revision,status FROM windows WHERE window_key=?', (key,)).fetchone() == (revision, 'pending'), 'ISOLATED_WINDOW_CHANGED')
            members = con.execute('SELECT uid,payload FROM events WHERE window_key=? ORDER BY uid', (key,)).fetchall()
            need([row[0] for row in members] == sorted(candidate['membership_refs']), 'ISOLATED_MEMBERSHIP_CHANGED')
            counts = dict.fromkeys(FEATURES, 0)
            for uid, payload in members:
                event = json.loads(payload)
                need(event['uid'] == uid and event['subject_ref'] == candidate['subject_ref'] and event['endpoint_ref'] == candidate['endpoint_ref'], 'ISOLATED_EVENT_BINDING')
                need(event['kind'] in FEATURES, 'ISOLATED_FEATURE_KIND')
                counts[event['kind']] += 1
            need(counts == candidate['features'], 'ISOLATED_FEATURE_COUNTS')
            need(con.execute('SELECT 1 FROM scores WHERE window_key=? AND revision=? AND model_sha=?', (key, revision, MODEL)).fetchone() is None, 'ISOLATED_SCORE_ALREADY_EXISTS')
            con.execute('INSERT INTO scores VALUES (?,?,?,?)', (key, revision, MODEL, score['raw_anomaly_score']))
            con.execute('INSERT INTO score_evidence VALUES (?,?,?,?)', (key, revision, MODEL, canonical({**evidence, 'score': score})))
            con.execute("UPDATE windows SET status='scored' WHERE window_key=?", (key,))
