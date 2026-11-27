"""Prepare private reconciled DFP snapshots. No polling, model load or dispatch.

This is a separately reviewed implementation; the exporter mentioned in the
incoming handoff was not available in this workspace or on the server.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import tempfile
import time

BASE = Path('/mnt/nexus-risk-work-20261121')
MAX_SNAPSHOT_TEXT_BYTES = 32 * 1024 * 1024
DEPENDENCY_PINS = {
    'dfp_intake_candidate.py': '0cdd9768bfc6e79c781e4330a5c359d6a2e8b2b4fa47eb0c4df87b55bb5c4d4b',
    'step120_intake.py': 'f022179353ead16b5f0a2cc6bf6e0844d3a7440aa638c09dda7e41416aec35bc',
    'step120_window_store.py': 'd03c07e24e379099efee14279a1afd4d3c32a4dd0df0dcf5824d8726b34a5b00',
    'dfp_ready_preview.py': '14b1699a6d28efade3adab0cb7e630503352ec0734a128387523c147363be2b5'
}
MODEL_PINS_EXPECTED = {
    'model_sha256': 'b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e',
    'canary_input_sha256': '013ebcdadc0c118e9dd6cc042a72745c236e1303ca02a32d61db5c55d144d149',
    'canary_expected_sha256': '4da8bff1a402d614debd1dc6606ce1fab0914725455e2ee58495ddcce8a1882d'
}
FALSE_FLAGS = {
    'window_closure_approved': False, 'source_coverage_accepted': False,
    'source_sync_completeness_validated': False, 'eligibility_policy_approved': False,
    'model_scope_approved': False, 'risk_quality_approved': False,
    'detection_quality_accepted': False, 'ai_severity_calibrated': False,
    'production_ready': False, 'automated_response_allowed': False,
    'model_inference_executed': False, 'inference_dispatch_allowed': False
}


def need(ok, code):
    if not ok:
        raise ValueError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dependencies():
    folder = Path(__file__).resolve().parent
    for name, pin in DEPENDENCY_PINS.items():
        path = folder / name
        need(path.is_file() and not path.is_symlink() and path.resolve() == path, 'DEPENDENCY_PATH')
        need(sha(path.read_bytes()) == pin, 'DEPENDENCY_PIN_CHANGED')
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    modules = {}
    for name in ('step120_intake', 'step120_window_store', 'dfp_intake_candidate', 'dfp_ready_preview'):
        module = importlib.import_module(name)
        need(Path(module.__file__).resolve() == folder / (name + '.py'), 'FOREIGN_DEPENDENCY_MODULE')
        modules[name] = module
    return modules


def safe_path(path, directory=False, private=False):
    need(path.resolve() == path and not path.is_symlink(), 'UNSAFE_PATH')
    need(path.is_dir() if directory else path.is_file(), 'MISSING_PATH')
    if os.name == 'posix':
        info = path.stat()
        need(info.st_uid == os.getuid(), 'FOREIGN_FILE_OWNER')
        if private:
            need(info.st_mode & 0o077 == 0, 'PRIVATE_PATH_PERMISSIONS')


@contextmanager
def poll_lock(state):
    path = state / '.poll.lock'
    safe_path(path, private=True)
    flags = os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    fd = os.open(path, flags)
    acquired = False
    try:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif os.name == 'nt':
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            raise ValueError('UNSUPPORTED_LOCK_PLATFORM')
        acquired = True
        yield
    finally:
        if acquired:
            if os.name == 'posix':
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        os.close(fd)


def readonly(path):
    safe_path(path, private=True)
    connection = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)
    connection.execute('PRAGMA query_only=ON')
    connection.execute('BEGIN')
    return connection


def bounded_rows(connection, query, parameters, cap):
    rows, size = [], 0
    for row in connection.execute(query, parameters):
        need(len(rows) < cap, 'SNAPSHOT_ROW_BUDGET')
        size += sum(len(value.encode('utf-8')) if isinstance(value, str) else len(value)
            if isinstance(value, bytes) else 0 for value in row)
        need(size <= MAX_SNAPSHOT_TEXT_BYTES, 'SNAPSHOT_TEXT_BUDGET')
        rows.append(row)
    return rows


def validate_pending_source(row):
    payload = json.loads(row[5])
    need(payload.get('agent', {}).get('id') == str(row[4]), 'RAW_AGENT_MISMATCH')
    need(str(payload.get('rule', {}).get('id')) == str(row[3]), 'RAW_RULE_MISMATCH')
    def timestamp(value):
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        need(result.tzinfo is not None, 'RAW_TIME_ZONE')
        return result
    need(timestamp(payload['timestamp']) == timestamp(row[2]), 'RAW_TIME_MISMATCH')


def validate_inbox(origin, inbox, store, config, high, cursor, classify):
    baseline = config['baseline_rowid']
    need(type(baseline) is int and type(cursor) is int and 0 <= baseline <= cursor <= high, 'CURSOR_REGRESSION')
    saved = inbox.execute('SELECT config FROM metadata WHERE id=1').fetchone()
    need(saved == (canonical(config),), 'INBOX_CONFIG_MISMATCH')
    projection = sha(canonical(config).encode())
    checkpoints = store.execute('SELECT source,last_rowid FROM checkpoints').fetchall()
    need(len(checkpoints) <= 1 and all(row[0] == projection for row in checkpoints), 'PROJECTION_IDENTITY')
    projected = checkpoints[0][1] if checkpoints else 0
    need(type(projected) is int and 0 <= projected <= cursor, 'PROJECTION_CURSOR')
    pending_projection = inbox.execute('SELECT count(*) FROM inbox WHERE rowid>?', (projected,)).fetchone()[0]
    if high != cursor or pending_projection:
        return {'blocked': 'candidate_catchup_required', 'source_backlog_rows': high - cursor,
            'projection_backlog_rows': pending_projection}, None
    rows = bounded_rows(origin, 'SELECT rowid,event_uid,timestamp_utc,rule_id,agent_id,raw_json FROM events WHERE rowid>? AND rowid<=? ORDER BY rowid', (baseline, cursor), 50000)
    accepted = bounded_rows(inbox, 'SELECT rowid,uid,digest,decision FROM inbox ORDER BY rowid', (), 50000)
    need(len(rows) == len(accepted), 'INBOX_SOURCE_MEMBERSHIP')
    seen, events, error_records = {}, {}, 0
    for source_row, saved_row in zip(rows, accepted):
        need(source_row[0] == saved_row[0], 'INBOX_SOURCE_ROWID')
        digest = sha(canonical(list(source_row[1:])).encode())
        decision = classify(source_row, config['source_plan'], config['first_window_epoch'])
        uid = decision['uid']
        if uid in seen:
            need(seen[uid] == digest, 'SOURCE_UID_CONFLICT')
            decision = {'uid': uid, 'status': 'duplicate', 'reason': 'same_source_content', 'event': None}
        seen[uid] = digest
        need(saved_row[1] == uid and saved_row[2] == digest and json.loads(saved_row[3]) == decision, 'INBOX_SOURCE_DIGEST_OR_DECISION')
        if decision['status'] == 'error':
            error_records += 1
        if decision['status'] == 'pending':
            validate_pending_source(source_row)
            events[uid] = decision['event']
    stored = bounded_rows(store, 'SELECT uid,payload,window_key FROM events ORDER BY uid', (), 50000)
    need(len(stored) == len(events), 'PROJECTION_EVENT_MEMBERSHIP')
    for uid, payload, key in stored:
        need(uid in events and json.loads(payload) == events[uid], 'PROJECTION_EVENT_PAYLOAD')
        event = events[uid]
        expected_key = sha(canonical([event['subject_ref'], event['endpoint_ref'], event['timestamp'] // 300 * 300]).encode())
        need(key == expected_key, 'PROJECTION_WINDOW_KEY')
    if error_records:
        return {'blocked': 'mapping_error_review_required', 'mapping_error_records': error_records}, None
    return None, events


def write_private(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def publish(output_root, jsonl, manifest):
    safe_path(output_root, directory=True)
    if os.name == 'posix':
        need(output_root.stat().st_mode & 0o022 == 0, 'OUTPUT_ROOT_WRITABLE_BY_OTHERS')
    stage = Path(tempfile.mkdtemp(prefix='.dfp-snapshot-export-', dir=output_root))
    final = output_root / ('dfp-snapshot-batch-' + secrets.token_hex(12))
    published = False
    try:
        write_private(stage / 'candidate-windows-private.jsonl', jsonl)
        write_private(stage / 'manifest-private.json', (canonical(manifest) + '\n').encode())
        safe_path(stage, directory=True, private=True)
        for name in ('candidate-windows-private.jsonl', 'manifest-private.json'):
            safe_path(stage / name, private=True)
        need(not os.path.lexists(final), 'OUTPUT_ALREADY_EXISTS')
        os.rename(stage, final)
        published = True
        if os.name == 'posix':
            fd = os.open(output_root, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        return final
    finally:
        if not published:
            # Only this invocation's two files in its freshly allocated directory.
            for name in ('candidate-windows-private.jsonl', 'manifest-private.json'):
                path = stage / name
                if os.path.lexists(path):
                    path.unlink()
            stage.rmdir()


def prepare_batch(state, output_root, now=None, limit=32):
    need(type(limit) is int and 1 <= limit <= 32, 'BATCH_WINDOW_LIMIT')
    now = time.time() if now is None else now
    need(type(now) in (int, float) and math.isfinite(now) and now >= 0, 'SNAPSHOT_TIME')
    safe_path(state, directory=True, private=True)
    safe_path(output_root, directory=True)
    need(not output_root.is_relative_to(state), 'OUTPUT_STATE_SCOPE')
    modules = dependencies()
    intake = modules['dfp_intake_candidate']
    ready = modules['dfp_ready_preview']
    features = modules['step120_window_store'].FEATURES
    classify = modules['step120_intake'].classify
    report = {'status': 'DFP_SNAPSHOT_BATCH_WAITING', 'reason': None, 'windows_exported': 0,
        'event_associations': 0, 'candidate_databases_written': False, 'source_database_written': False,
        'candidate_poll_executed': False, 'model_calls': 0, 'gpu_started': False,
        'continuous_service_installed': False, **FALSE_FLAGS}
    with poll_lock(state):
        config = intake.load_state(state)
        need(config.get('window_closure_approved') is False, 'CONFIG_CLOSURE_FLAG_CHANGED')
        config_raw = (state / 'config-private.json').read_bytes()
        need(sum(path.stat().st_size for path in state.iterdir() if path.is_file()) <= 64 * 1024 * 1024, 'STATE_SIZE_CAP')
        connections = []
        try:
            inbox = readonly(state / 'inbox.sqlite'); connections.append(inbox)
            store = readonly(state / 'windows.sqlite'); connections.append(store)
            origin = intake.source(config['source_plan']); connections.append(origin)
            meta = inbox.execute('SELECT cursor FROM metadata WHERE id=1').fetchone()
            need(meta is not None, 'INBOX_METADATA_MISSING')
            cursor = meta[0]
            high = origin.execute('SELECT COALESCE(MAX(rowid),0) FROM events').fetchone()[0]
            blocked, accepted_events = validate_inbox(origin, inbox, store, config, high, cursor, classify)
            report.update(source_snapshot_high_rowid=high, inbox_cursor=cursor,
                baseline_rowid=config['baseline_rowid'], binding_agent_id=config['source_plan']['binding']['agent_id'])
            if blocked:
                report.update(status='DFP_SNAPSHOT_BATCH_BLOCKED', reason=blocked.pop('blocked'), **blocked)
                return report
            windows = bounded_rows(store, 'SELECT window_key,revision,status FROM windows ORDER BY window_key', (), 1000)
            all_keys = {row[0] for row in windows}
            expected_keys = {sha(canonical([event['subject_ref'], event['endpoint_ref'], event['timestamp'] // 300 * 300]).encode()) for event in accepted_events.values()}
            need(all_keys == expected_keys, 'WINDOW_EVENT_MEMBERSHIP')
            pending, waiting = [], 0
            for key, revision, status in windows:
                need(type(revision) is int and revision >= 1 and status in ('pending', 'scored'), 'WINDOW_STATE')
                if status == 'scored':
                    continue
                events = [json.loads(row[0]) for row in store.execute('SELECT payload FROM events WHERE window_key=? ORDER BY uid', (key,))]
                need(events and revision == len(events), 'WINDOW_REVISION_MEMBERSHIP')
                start = events[0]['timestamp'] // 300 * 300
                need(start >= config['first_window_epoch'], 'WINDOW_BEFORE_ACTIVATION')
                if now < start + 300 + ready.GRACE:
                    waiting += 1
                else:
                    pending.append((start, key, revision, events))
            pending.sort(key=lambda row: (row[0], row[1]))
            report.update(waiting_grace_windows=waiting, ready_window_candidates=len(pending),
                additional_ready_windows=max(0, len(pending) - limit))
            if not pending:
                report.update(status='DFP_SNAPSHOT_BATCH_EMPTY' if not windows else 'DFP_SNAPSHOT_BATCH_WAITING',
                    reason='no_pending_eligible_windows' if not windows else 'no_pending_window_past_grace')
                return report
            plan = config['source_plan']; rules = sorted(plan['feature_rules'])
            source_rows = bounded_rows(origin,
                'SELECT rowid,event_uid,timestamp_utc,rule_id,agent_id,raw_json FROM events WHERE rowid<=? AND CAST(agent_id AS TEXT)=? AND CAST(rule_id AS TEXT) IN (' + ','.join('?' for _ in rules) + ') ORDER BY rowid',
                (high, plan['binding']['agent_id'], *rules), 100000)
            candidates = []
            for start, key, revision, events in pending[:limit]:
                result = ready.reconcile(events, source_rows, plan, now)
                if result['status'] != 'reconciled_snapshot':
                    report.update(status='DFP_SNAPSHOT_BATCH_BLOCKED', reason='source_window_membership_not_reconciled')
                    return report
                counts = result['features']; members = result['membership_refs']
                need(tuple(result['feature_order']) == features and sum(counts.values()) == len(members), 'FEATURE_MEMBERSHIP_COUNT')
                candidates.append({'window_key': key, 'window_revision': revision,
                    'window_start_utc': datetime.fromtimestamp(start, timezone.utc).isoformat(),
                    'subject_ref': plan['binding']['subject_ref'], 'endpoint_ref': plan['binding']['endpoint_ref'],
                    'feature_order': list(features), 'features': counts, 'membership_refs': members,
                    'snapshot_membership_reconciled': True, **FALSE_FLAGS})
            source_path = Path(plan['source']['path']); source_stat = source_path.stat()
            need((source_stat.st_dev, source_stat.st_ino) == (plan['source']['device'], plan['source']['inode']), 'SOURCE_REPLACED_DURING_EXPORT')
            need((state / 'config-private.json').read_bytes() == config_raw, 'CONFIG_CHANGED_DURING_EXPORT')
            raw = ''.join(canonical(row) + '\n' for row in candidates).encode()
            need(len(raw) <= 4 * 1024 * 1024, 'BATCH_BYTES_LIMIT')
            code_pins = {**DEPENDENCY_PINS, 'prepare_dfp_snapshot_batch.py': sha(Path(__file__).read_bytes())}
            manifest = {'schema': 'nexus-dfp-private-snapshot-batch-v1',
                'created_at_utc': datetime.fromtimestamp(now, timezone.utc).isoformat(),
                'candidate_sha256': sha(raw), 'candidate_filename': 'candidate-windows-private.jsonl',
                'windows': len(candidates), 'event_associations': sum(len(row['membership_refs']) for row in candidates),
                'state_directory': str(state), 'state_config_file_sha256': sha(config_raw),
                'config_sha256': sha(canonical(config).encode()), 'plan_sha256': config['plan_sha256'],
                'source_identity': {'path': str(source_path), 'device': source_stat.st_dev, 'inode': source_stat.st_ino,
                    'snapshot_high_rowid': high, 'baseline_rowid': config['baseline_rowid'], 'inbox_cursor': cursor},
                'code_sha256': code_pins, 'expected_model_artifact_pins': MODEL_PINS_EXPECTED,
                'model_artifact_files_rehashed_by_exporter': False,
                'windows_pins': [{'window_key': row['window_key'], 'revision': row['window_revision'],
                    'window_payload_sha256': sha(canonical(row).encode()),
                    'membership_sha256': sha(canonical(row['membership_refs']).encode())} for row in candidates],
                'requires_pre_dispatch_reconciliation': True, 'legacy_score_batch_must_not_be_used_directly': True,
                'candidate_databases_written': False, 'source_database_written': False, **FALSE_FLAGS}
            folder = publish(output_root, raw, manifest)
            report.update(status='DFP_PRIVATE_SNAPSHOT_BATCH_PREPARED_NO_INFERENCE', reason='snapshot_only_not_closure_or_quality_approval',
                private_batch_directory=str(folder), candidate_sha256=sha(raw),
                manifest_sha256=sha((folder / 'manifest-private.json').read_bytes()),
                windows_exported=len(candidates), event_associations=manifest['event_associations'],
                private_permissions_verified=os.name == 'posix')
            return report
        finally:
            for connection in reversed(connections):
                connection.close()


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--state', required=True)
    parser.add_argument('--output-root', default=str(BASE))
    parser.add_argument('--limit', type=int, default=32)
    args = parser.parse_args()
    state, output = Path(args.state), Path(args.output_root)
    need(state.parent == BASE and state.name.startswith('dfp-intake-only-state-'), 'ONLY_EXISTING_CANDIDATE_STATE')
    need(output == BASE, 'ONLY_PRIVATE_MNT_OUTPUT_ROOT')
    print(json.dumps(prepare_batch(state, output, limit=args.limit), indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'DFP_SNAPSHOT_EXPORT_STOP', 'error_type': type(error).__name__,
            'reason': str(error)[:100] if isinstance(error, ValueError) else 'Export stopped; inspect any private artifact before retry.'}))
        raise SystemExit(1)
