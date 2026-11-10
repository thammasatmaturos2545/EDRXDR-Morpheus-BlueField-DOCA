"""Offline durable window/outbox foundation. No collector/model/broker entry point."""
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager

FEATURES = ('ssh_auth_success', 'ssh_auth_failure', 'pam_session_open',
            'pam_session_close', 'pam_auth_failure', 'sudo_invocation')
CONTRACT = 'linux-journal-auth-observed-counts-engineering-0'
HEX = re.compile(r'[a-f0-9]{64}')


def need(condition):
    if not condition:
        raise ValueError('STREAM_CONTRACT_REJECTED')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def epoch(value):
    need(type(value) is str and len(value) <= 40)
    d = datetime.fromisoformat(value.replace('Z', '+00:00'))
    need(d.utcoffset() is not None and d.utcoffset().total_seconds() == 0)
    return d.timestamp()


def utc(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


class Stream:
    def __init__(self, path, source_ref, initial_offset=0, limits=None):
        need(type(source_ref) is str and HEX.fullmatch(source_ref))
        need(type(initial_offset) is int and initial_offset >= 0)
        self.limits = limits
        self.commit_guard = None
        if limits is not None:
            need(type(limits) is dict and set(limits) == {'events', 'deliveries', 'outbox', 'pending'})
            need(all(type(v) is int and 1 <= v <= 100000 for v in limits.values()))
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS meta(id INTEGER PRIMARY KEY CHECK(id=1),source TEXT,next_offset INTEGER,watermark REAL);
          CREATE TABLE IF NOT EXISTS delivery(offset INTEGER PRIMARY KEY,payload TEXT);
          CREATE TABLE IF NOT EXISTS event(id TEXT PRIMARY KEY,payload TEXT,bucket INTEGER,subject TEXT,endpoint TEXT,kind TEXT,disposition TEXT);
          CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY,payload TEXT,acknowledged INTEGER NOT NULL DEFAULT 0);
          CREATE TABLE IF NOT EXISTS provenance(offset INTEGER PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS source_position(id INTEGER PRIMARY KEY CHECK(id=1),cursor_ref TEXT,next_offset INTEGER);
          CREATE TABLE IF NOT EXISTS source_batches(batch_ref TEXT PRIMARY KEY,payload TEXT NOT NULL);
        ''')
        row = self.db.execute('SELECT source FROM meta WHERE id=1').fetchone()
        if row:
            if row[0] != source_ref:
                self.db.close()
                need(False)
        else:
            self.db.execute('INSERT INTO meta VALUES(1,?,?,NULL)', (source_ref, initial_offset))
            self.db.commit()

    @contextmanager
    def transaction(self):
        # The outer trusted operation owns commit/rollback. Nested operations
        # propagate exceptions and never commit a partial poll.
        if self.db.in_transaction:
            yield
        else:
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                yield

    def check_limits(self):
        if self.limits is None:
            return
        for key, query in [('events', 'SELECT COUNT(*) FROM event'),
                           ('deliveries', 'SELECT COUNT(*) FROM delivery'),
                           ('outbox', 'SELECT COUNT(*) FROM outbox'),
                           ('pending', 'SELECT COUNT(*) FROM outbox WHERE acknowledged=0')]:
            need(self.db.execute(query).fetchone()[0] <= self.limits[key])

    def before_commit(self):
        self.check_limits()
        if self.commit_guard is not None:
            self.commit_guard()

    def ingest(self, records, evidence=None, source_position=None):
        need(type(records) is list and len(records) <= 1000)
        need(evidence is None or (type(evidence) is list and len(evidence) == len(records)))
        need(len(canonical([records, evidence])) <= 4 * 1024 * 1024)
        # Each source_ref represents ONE ordered transport partition. Offsets are
        # synthetic adapter coordinates here, not a journal cursor or Kafka claim.
        with self.transaction():
            source, next_offset, watermark = self.db.execute(
                'SELECT source,next_offset,watermark FROM meta').fetchone()
            position_payload = None
            known_position = False
            if source_position is not None:
                need(evidence is not None and len(records) > 0)
                need(type(source_position) is dict and set(source_position) == {
                    'batch_ref', 'before_ref', 'after_ref', 'start_offset', 'end_offset'})
                for key in ('batch_ref', 'before_ref', 'after_ref'):
                    need(type(source_position[key]) is str and HEX.fullmatch(source_position[key]))
                need(source_position['before_ref'] != source_position['after_ref'])
                start, end = source_position['start_offset'], source_position['end_offset']
                need(type(start) is int and type(end) is int and start >= 0 and end == start + len(records))
                need(all(type(r) is dict and type(r.get('offset')) is int and r['offset'] == start+i
                         for i, r in enumerate(records)))
                position_payload = canonical({'position': source_position,
                    'input_sha256': digest([records, evidence])}).decode()
                history = self.db.execute('SELECT payload FROM source_batches WHERE batch_ref=?',
                                          (source_position['batch_ref'],)).fetchone()
                if history:
                    need(history[0] == position_payload)
                    known_position = True
                else:
                    previous = self.db.execute('SELECT cursor_ref,next_offset FROM source_position').fetchone()
                    need(next_offset == start)
                    if previous:
                        need(previous == (source_position['before_ref'], start))
                    else:
                        # Explicit initial cursor is a caller-bound experimental
                        # anchor. No proof of source completeness is inferred.
                        need(self.db.execute('SELECT COUNT(*) FROM delivery').fetchone()[0] == 0)
            else:
                # Once cursor tracking starts, legacy ingest cannot bypass it.
                need(self.db.execute('SELECT COUNT(*) FROM source_position').fetchone()[0] == 0)
            for position, r in enumerate(records):
                need(type(r) is dict and set(r) == {'offset', 'event_ref', 'endpoint_ref',
                     'subject_ref', 'event_time_utc', 'event_kind', 'status'})
                need(type(r['offset']) is int and r['offset'] >= 0)
                for field in ('event_ref', 'endpoint_ref'):
                    need(type(r[field]) is str and HEX.fullmatch(r[field]))
                need(r['subject_ref'] is None or (type(r['subject_ref']) is str and HEX.fullmatch(r['subject_ref'])))
                need(r['status'] in ('candidate', 'unscored'))
                need((r['status'] == 'candidate' and r['event_kind'] in FEATURES and r['subject_ref'] is not None)
                     or (r['status'] == 'unscored' and r['event_kind'] is None and r['subject_ref'] is None))
                t = epoch(r['event_time_utc'])
                normalized = dict(r, event_time_utc=utc(t))
                raw = canonical(normalized).decode()
                proof = None
                if evidence is not None:
                    e = evidence[position]
                    need(type(e) is dict and set(e) == {'adapter_offset', 'event_ref', 'projection_sha256',
                         'query_snapshot_sha256', 'query_row', 'disposition_reason'})
                    need(type(e['adapter_offset']) is int and e['adapter_offset'] == r['offset'])
                    need(e['event_ref'] == r['event_ref'])
                    for key in ('projection_sha256', 'query_snapshot_sha256'):
                        need(type(e[key]) is str and HEX.fullmatch(e[key]))
                    need(type(e['query_row']) is int and 1 <= e['query_row'] <= 5000)
                    allowed_reasons = {'candidate_not_scored', 'endpoint_attempt_context_not_account_feature',
                         'subject_not_in_caller_bound_cohort', 'invalid_journal_projection', 'unsupported_message_format',
                         'invalid_source_port', 'pam_service_program_conflict', 'cron_context_not_auth_baseline',
                         'subject_field_missing', 'invalid_projection_or_ip', 'account_outside_reviewed_cohort'}
                    need(type(e['disposition_reason']) is str and e['disposition_reason'] in allowed_reasons)
                    need((e['disposition_reason'] == 'candidate_not_scored') == (r['status'] == 'candidate'))
                    proof = canonical(e).decode()
                old_delivery = self.db.execute('SELECT payload FROM delivery WHERE offset=?', (r['offset'],)).fetchone()
                if old_delivery:
                    need(old_delivery[0] == raw)
                    old_proof = self.db.execute('SELECT payload FROM provenance WHERE offset=?', (r['offset'],)).fetchone()
                    need((old_proof[0] if old_proof else None) == proof)
                    continue
                need(r['offset'] == next_offset)
                event_payload = canonical({k: v for k, v in normalized.items() if k != 'offset'}).decode()
                old = self.db.execute('SELECT payload FROM event WHERE id=?', (r['event_ref'],)).fetchone()
                if old:
                    need(old[0] == event_payload)
                else:
                    bucket = int(t // 300) * 300
                    disposition = ('unscored' if r['status'] == 'unscored' else
                                   'late_not_applied' if watermark is not None and bucket + 300 <= watermark else 'candidate')
                    self.db.execute('INSERT INTO event VALUES(?,?,?,?,?,?,?)',
                                    (r['event_ref'], event_payload, bucket, r['subject_ref'],
                                     r['endpoint_ref'], r['event_kind'], disposition))
                self.db.execute('INSERT INTO delivery VALUES(?,?)', (r['offset'], raw))
                if proof is not None:
                    self.db.execute('INSERT INTO provenance VALUES(?,?)', (r['offset'], proof))
                next_offset += 1
            self.db.execute('UPDATE meta SET next_offset=?', (next_offset,))
            if source_position is not None and not known_position:
                need(next_offset == source_position['end_offset'])
                self.db.execute('INSERT INTO source_batches VALUES(?,?)',
                                (source_position['batch_ref'], position_payload))
                self.db.execute('INSERT OR REPLACE INTO source_position VALUES(1,?,?)',
                                (source_position['after_ref'], next_offset))
            self.before_commit()

    def close_windows(self, watermark_utc):
        boundary = epoch(watermark_utc)
        need(boundary % 300 == 0)
        with self.transaction():
            source, _, old = self.db.execute('SELECT source,next_offset,watermark FROM meta').fetchone()
            need(old is None or boundary >= old)
            groups = self.db.execute('''SELECT endpoint,subject,bucket FROM event
                WHERE disposition='candidate' AND bucket+300<=? GROUP BY endpoint,subject,bucket''', (boundary,)).fetchall()
            for endpoint, subject, bucket in groups:
                rows = self.db.execute('''SELECT id,kind FROM event WHERE disposition='candidate'
                    AND endpoint=? AND subject=? AND bucket=? ORDER BY id''', (endpoint, subject, bucket)).fetchall()
                item = {'schema_version': 'dfp-stream-window-candidate-1', 'feature_contract': CONTRACT,
                        'source_ref': source, 'endpoint_ref': endpoint, 'subject_ref': subject,
                        'window_start_utc': utc(bucket), 'window_end_utc': utc(bucket + 300),
                        'feature_order': list(FEATURES), 'features': {k: sum(kind == k for _, kind in rows) for k in FEATURES},
                        'membership_refs': [ref for ref, _ in rows], 'window_closed_by_adapter_watermark': True,
                        'source_coverage_accepted': False, 'window_complete': False,
                        'score': None, 'threshold_selected': False, 'production_ready': False,
                        'automated_response_allowed': False, 'model_invocations': 0}
                # Stable identity includes scope/window, not mutable feature content.
                identity = digest([CONTRACT, source, endpoint, subject, bucket])
                item['observation_id'] = identity
                raw = canonical(item).decode()
                existing = self.db.execute('SELECT payload FROM outbox WHERE id=?', (identity,)).fetchone()
                if existing:
                    need(existing[0] == raw)
                else:
                    self.db.execute('INSERT INTO outbox(id,payload) VALUES(?,?)', (identity, raw))
            self.db.execute('UPDATE meta SET watermark=?', (boundary,))
            self.before_commit()

    def pending(self):
        return [json.loads(r[0]) for r in self.db.execute(
            'SELECT payload FROM outbox WHERE acknowledged=0 ORDER BY id LIMIT 100')]

    def acknowledge(self, identity, exact_readback_sha256):
        # Caller supplies readback proof. This core does NOT authenticate a real
        # sink receipt or commit a source/broker offset.
        with self.transaction():
            row = self.db.execute('SELECT payload FROM outbox WHERE id=?', (identity,)).fetchone()
            need(row is not None)
            need(hashlib.sha256(row[0].encode()).hexdigest() == exact_readback_sha256)
            self.db.execute('UPDATE outbox SET acknowledged=1 WHERE id=?', (identity,))
            self.before_commit()

    def summary(self):
        return {'durable_input_next_offset': self.db.execute('SELECT next_offset FROM meta').fetchone()[0],
                'dispositions': dict(self.db.execute('SELECT disposition,COUNT(*) FROM event GROUP BY disposition')),
                'outbox_items': self.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0],
                'acknowledged_items': self.db.execute('SELECT COUNT(*) FROM outbox WHERE acknowledged=1').fetchone()[0],
                'durable_provenance_rows': self.db.execute('SELECT COUNT(*) FROM provenance').fetchone()[0],
                'durable_source_batches': self.db.execute('SELECT COUNT(*) FROM source_batches').fetchone()[0],
                'source_position_tracked': bool(self.db.execute('SELECT COUNT(*) FROM source_position').fetchone()[0]),
                'broker_offsets_committed': False, 'model_invocations': 0, 'production_ready': False}

    def close(self):
        self.db.close()
