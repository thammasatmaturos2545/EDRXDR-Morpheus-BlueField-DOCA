"""Explicit frozen observer dry-run. No live DB connection, collector or inference."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
from observer_bridge import SCHEMA
from ordered_adapter import prepare_batch, apply_batch, attach_source_position
from stream_core import digest, epoch, need, utc
from private_store import PrivateStore, metadata_ok

ROOT = Path('/mnt/nexus-copilot-mQTssj/dfp-prospective-data/dfp-prospective-observation-pysjui5a')
DB_SHA = '0bae994ea6eac1a6b5eb82d155fc67e5bc47cf879a3127adf4f96e5634d6bdb6'
RECEIPT_SHA = '453b15cdfaad4a2738b6606ecc4530c47897c36eb5e62e3abc749c92c4ab590e'
OUTPUT_PARENT = Path('/mnt/nexus-copilot-mQTssj')


def pairs(items):
    out = {}
    for key, value in items:
        need(key not in out)
        out[key] = value
    return out


def rows_from_snapshot(raw, *, wal_snapshot_verified=False):
    need(type(raw) is bytes and 0 < len(raw) <= 8*1024*1024)
    need(len(raw) >= 100 and raw[:16] == b'SQLite format 3\0')
    need(raw[18:20] in (b'\x01\x01', b'\x02\x02'))
    memory_image = raw
    if raw[18:20] == b'\x02\x02':
        # SQLite documents this deserialize limitation and workaround:
        # https://www.sqlite.org/c3ref/deserialize.html
        # Only a fresh in-memory copy changes; pinned on-disk bytes never do.
        # Caller must first verify the frozen DB pin and absence of pending WAL.
        need(wal_snapshot_verified is True)
        memory_image = raw[:18] + b'\x01\x01' + raw[20:]
    db = sqlite3.connect(':memory:')
    try:
        need(hasattr(db, 'deserialize'))
        db.deserialize(memory_image)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        def authorizer(action, arg1, arg2, database, trigger):
            if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ):
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_PRAGMA and arg1 == 'quick_check':
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        db.set_authorizer(authorizer)
        need(db.execute('PRAGMA quick_check').fetchall() == [('ok',)])
        rows = db.execute('SELECT identity,projection FROM records ORDER BY identity LIMIT 1001').fetchall()
        need(0 < len(rows) <= 1000)
        result = []
        for identity, text in rows:
            need(type(text) is str and len(text.encode()) <= 16384)
            def reject(_): raise ValueError('NONFINITE_SOURCE_JSON')
            row = json.loads(text, object_pairs_hook=pairs, parse_constant=reject)
            need(type(row) is dict and row.get('journal_record_ref') == identity and row.get('schema_version') == SCHEMA)
            result.append(row)
        return result
    finally:
        db.close()


def prepare_snapshot(rows, db_sha):
    subjects = sorted({r['subject_ref'] for r in rows
                       if r.get('status') == 'candidate_mapping_only_not_scored' and r.get('subject_ref') is not None})
    # Observed reference scope is NOT model enrollment or owner acceptance.
    endpoint = digest(['existing-observer-artifact-scope-not-physical-device', db_sha])
    prepared = prepare_batch(rows, digest(rows), digest(['frozen-observer-only', db_sha]), endpoint, subjects, 0)
    prepared = attach_source_position(prepared, digest(['snapshot-start', db_sha]), digest(['snapshot-end', db_sha]))
    return prepared, subjects


def checked_file(path, expected, cap):
    flags = os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(path, flags)
    try:
        before = os.fstat(fd)
        metadata_ok(before, os.getuid())
        need(0 < before.st_size <= cap)
        with os.fdopen(os.dup(fd), 'rb') as f:
            raw = f.read(cap+1)
        after = os.fstat(fd)
        need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) ==
             (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns))
        need(hashlib.sha256(raw).hexdigest() == expected)
        return raw
    finally:
        os.close(fd)


def sidecars():
    for suffix in ('-journal', '-wal', '-shm'):
        p = ROOT / ('observations-private.sqlite' + suffix)
        try:
            meta = p.lstat()
        except FileNotFoundError:
            continue
        metadata_ok(meta, os.getuid())
        need(meta.st_size <= 32768 if suffix == '-shm' else meta.st_size == 0)


def run_existing():
    need(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'))
    # Reject symlink components without printing source paths/values.
    for p in [ROOT, *ROOT.parents, OUTPUT_PARENT]:
        need(not p.is_symlink())
    sidecars()
    raw = checked_file(ROOT/'observations-private.sqlite', DB_SHA, 8*1024*1024)
    checked_file(ROOT/'receipt.json', RECEIPT_SHA, 16384)
    rows = rows_from_snapshot(raw, wal_snapshot_verified=True)
    need(len(rows) == 348)
    prepared, subjects = prepare_snapshot(rows, DB_SHA)
    need(len(subjects) == 2)
    need(sum(r['status'] == 'candidate' for r in prepared['records']) == 219)
    # Free-space validation before creating any private output directory.
    fs = os.statvfs(OUTPUT_PARENT)
    need(fs.f_bavail*fs.f_frsize >= 10*1024**3 + 64*1024**2)
    output = Path(tempfile.mkdtemp(prefix='dfp-existing-projection-dryrun-', dir=OUTPUT_PARENT))
    owner = None
    try:
        owner = PrivateStore(str(output), prepared['source_ref'],
            limits=dict(events=1000, deliveries=1000, outbox=1000, pending=1000),
            max_state_bytes=32*1024**2, min_free_bytes=10*1024**3)
        owner.apply(prepared)
        owner.apply(prepared)  # Exact recovery retry, not a second source round.
        boundary = (int(max(epoch(r['event_time_utc']) for r in prepared['records'])) // 300 + 1) * 300
        owner.close_windows(utc(boundary))
        summary = owner.store.summary()
        owner.close(); owner = None
        owner = PrivateStore(str(output), prepared['source_ref'],
            limits=dict(events=1000, deliveries=1000, outbox=1000, pending=1000),
            max_state_bytes=32*1024**2, min_free_bytes=10*1024**3)
        owner.apply(prepared)
        need(owner.store.summary() == summary)
        sidecars()
        checked_file(ROOT/'observations-private.sqlite', DB_SHA, 8*1024*1024)
        checked_file(ROOT/'receipt.json', RECEIPT_SHA, 16384)
        report = {'status': 'FROZEN_OBSERVER_STREAM_DRYRUN_PASS_NOT_MODEL_OR_QUALITY_ACCEPTANCE',
                  'source_db_sha256': DB_SHA, 'source_receipt_sha256': RECEIPT_SHA,
                  'source_unchanged': True, 'source_sqlite_opened_by_path': False,
                  'wal_deserialize_copy_only_normalized': raw[18:20] == b'\x02\x02',
                  'source_rows': len(rows), 'observed_reference_count': len(subjects),
                  'model_or_identity_binding_verified': False, 'summary': summary,
                  'repeated_batch_and_reopen_parity': True, 'new_observer_started': False,
                  'raw_logs_keys_weights_read': False, 'model_invocations': 0,
                  'production_ready': False, 'automated_response_allowed': False,
                  'private_output': str(output)}
        with (output/'aggregate-report.json').open('x', encoding='utf-8') as f:
            json.dump(report, f, sort_keys=True, indent=2)
        os.chmod(output/'aggregate-report.json', 0o600)
        return report
    finally:
        if owner is not None:
            owner.close()
