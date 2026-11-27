"""Bounded, read-only, evidence-verified severity lookup. No inference."""
from pathlib import Path
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import sys
import time

MODEL = 'wazuh-severity-context-v2-balanced-20261008T190719Z-1398863'
MODES = ('isolated_historical_check', 'new_event_shadow')
DB = Path('/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/severity-dynamic-store-0u1b2w8d/scores.sqlite')
HEX = re.compile(r'[0-9a-f]{64}\Z')
MAX_DB_BYTES = 256 * 1024 * 1024
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_REQUEST_EVIDENCE_BYTES = 32 * 1024 * 1024


def need(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def check_file(path, limit):
    need(path.is_absolute() and path.resolve() == path and not path.is_symlink(), 'Unsafe path')
    info = path.stat()
    need(stat.S_ISREG(info.st_mode), 'Not a regular file')
    need(info.st_uid == os.getuid() and not info.st_mode & 0o077, 'Unsafe ownership or permissions')
    need(info.st_size <= limit, 'File exceeds limit')
    return info


def read_private(path):
    check_file(path, MAX_FILE_BYTES)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid(), 'Unsafe open file')
        need(not info.st_mode & 0o077 and info.st_size <= MAX_FILE_BYTES, 'Unsafe open file')
        raw = source.read(MAX_FILE_BYTES + 1)
    need(len(raw) <= MAX_FILE_BYTES, 'Evidence exceeds limit')
    return raw


def validate_score(row, uid, model, mode):
    need(isinstance(row, dict), 'Invalid score object')
    need(row.get('event_uid') == uid and row.get('model_name') == model == MODEL, 'Score identity mismatch')
    need(mode in MODES, 'Unsupported mode')
    need(row.get('processing_mode', mode) == mode, 'Score mode mismatch')
    need(row.get('production_ready', False) is False, 'Invalid readiness flag')
    need(row.get('automated_response_allowed', False) is False, 'Invalid response flag')
    value = row.get('high_severity_score')
    need(type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1, 'Invalid score')
    need(type(row.get('threshold')) in (int, float) and row['threshold'] == 0.5, 'Invalid threshold')
    need(row.get('predicted_label') == ('high_severity' if value >= 0.5 else 'low_severity'), 'Invalid label')
    need(isinstance(row.get('scored_at_utc'), str) and row['scored_at_utc'], 'Missing score time')


def read_scores(database, ids, metrics=None):
    need(isinstance(ids, list) and 1 <= len(ids) <= 100, 'Invalid ID count')
    need(all(isinstance(uid, str) and HEX.fullmatch(uid) for uid in ids), 'Invalid UID')
    need(len(set(ids)) == len(ids), 'Duplicate UID')
    database = Path(database)
    check_file(database, MAX_DB_BYTES)
    deadline = time.monotonic() + 3.5
    groups = {uid: [] for uid in ids}
    con = sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=2)
    opened = total_bytes = 0
    try:
        con.execute('PRAGMA query_only=ON')
        con.execute('PRAGMA trusted_schema=OFF')
        con.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        con.execute('BEGIN')
        placeholders = ','.join('?' for _ in ids)
        rows = con.execute(
            'SELECT event_uid,model_name,mode,payload,source_sha256 FROM scores '
            'WHERE event_uid IN (' + placeholders + ') LIMIT 201', ids
        ).fetchall()
        need(len(rows) <= 200, 'Too many score rows')
        pins = sorted({row[4] for row in rows})
        need(all(isinstance(pin, str) and HEX.fullmatch(pin) for pin in pins), 'Invalid evidence hash')
        evidence = {}
        for pin in pins:
            need(time.monotonic() <= deadline, 'Lookup deadline exceeded')
            metadata = con.execute(
                'SELECT e.path,e.record_count,s.mode FROM evidence_files e '
                'JOIN sources s ON s.sha256=e.sha256 WHERE e.sha256=?', (pin,)
            ).fetchall()
            need(len(metadata) == 1, 'Missing evidence registration')
            name, count, mode = metadata[0]
            need(isinstance(name, str) and mode in MODES, 'Invalid evidence registration')
            need(type(count) is int and 1 <= count <= 4096, 'Invalid evidence count')
            path = Path(name)
            info = check_file(path, MAX_FILE_BYTES)
            need(total_bytes + info.st_size <= MAX_REQUEST_EVIDENCE_BYTES, 'Evidence budget exceeded')
            raw = read_private(path)
            total_bytes += len(raw)
            need(total_bytes <= MAX_REQUEST_EVIDENCE_BYTES, 'Evidence budget exceeded')
            opened += 1
            need(hashlib.sha256(raw).hexdigest() == pin, 'Evidence hash mismatch')
            data = json.loads(raw)
            need(isinstance(data, dict) and data.get('processing_mode') == mode, 'Evidence mode mismatch')
            members = data.get('scores')
            need(isinstance(members, list) and len(members) == count, 'Evidence count mismatch')
            expected = {}
            for member in members:
                need(isinstance(member, dict), 'Invalid evidence member')
                key = (member.get('event_uid'), member.get('model_name'), mode)
                need(isinstance(key[0], str) and HEX.fullmatch(key[0]), 'Invalid member UID')
                need(isinstance(key[1], str), 'Invalid member model')
                expected.setdefault(key, set()).add(canonical(member))
            evidence[pin] = (mode, expected)
        for uid, model, mode, payload, pin in rows:
            need(model == MODEL and mode in MODES, 'Unsupported score identity')
            registered_mode, expected = evidence[pin]
            need(registered_mode == mode, 'Registered mode mismatch')
            need(payload in expected.get((uid, model, mode), set()), 'Score not bound to evidence')
            row = json.loads(payload)
            validate_score(row, uid, model, mode)
            groups[uid].append({
                'event_uid': uid, 'high_severity_score': row['high_severity_score'],
                'predicted_label': row['predicted_label'], 'model_name': model,
                'scored_at_utc': row['scored_at_utc'], 'score_origin': mode,
            })
        need(time.monotonic() <= deadline, 'Lookup deadline exceeded')
    finally:
        con.close()
    scores, statuses = [], []
    for uid in ids:
        members = groups[uid]
        if not members:
            status = 'not_in_store'
        elif len(members) > 1 and (
            len({r['predicted_label'] for r in members}) != 1 or
            max(r['high_severity_score'] for r in members) -
            min(r['high_severity_score'] for r in members) > 1e-5
        ):
            status = 'conflict'
        else:
            scores.append(next((r for r in members if r['score_origin'] == 'new_event_shadow'), members[0]))
            status = 'scored'
        statuses.append({'event_uid': uid, 'status': status})
    if metrics is not None:
        metrics.update(evidence_files_opened=opened, evidence_bytes=total_bytes)
    return {
        'source': 'verified_severity_score_store', 'processing_mode': 'mixed_verified_checks',
        'production_ready': False, 'automated_response_allowed': False,
        'scores': scores, 'statuses': statuses,
    }


def main():
    need(len(sys.argv) == 2 and len(sys.argv[1]) <= 8000, 'Invalid arguments')
    print(json.dumps(read_scores(DB, json.loads(sys.argv[1])), allow_nan=False))


if __name__ == '__main__':
    main()
