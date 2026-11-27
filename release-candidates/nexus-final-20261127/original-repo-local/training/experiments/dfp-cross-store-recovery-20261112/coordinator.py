"""Synthetic-only recovery protocol. Three separate commits, never distributed atomicity.

Callers inject already-open experimental stores; there is no live execution CLI.
Raw cursors are transient arguments, never manifest values or exception messages.
"""
import copy
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = 'dfp-cross-store-synthetic-recovery-1'
HEX = re.compile(r'[a-f0-9]{64}')
STATES = {'PREPARED', 'VAULT_COMMITTED', 'STREAM_COMMITTED', 'RECONCILED',
          'RECOVERY_REQUIRED'}


class Rejected(ValueError):
    """Only fixed codes may leave this boundary."""


def need(ok, code='CONTRACT_REJECTED'):
    if not ok:
        raise Rejected(code)


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


def opaque(fixture, source, ref):
    return digest([SCHEMA, 'fixture-only-cursor-map', fixture, source, ref])


def validate_intent(intent):
    need(type(intent) is dict and set(intent) == {'schema', 'id', 'source', 'fixture', 'payload_hash',
        'start', 'end', 'record_count', 'vault_before', 'vault_after', 'vault_batch', 'vault_payload',
        'vault_rows', 'stream_rows', 'position', 'stream_history'}, 'INTENT_SCHEMA')
    need(intent['schema'] == SCHEMA)
    for key in ('id', 'source', 'fixture', 'payload_hash', 'vault_after', 'vault_batch', 'vault_payload', 'vault_rows', 'stream_rows'):
        need(type(intent[key]) is str and HEX.fullmatch(intent[key]), 'INTENT_REFERENCE')
    need(intent['vault_before'] is None or type(intent['vault_before']) is str and HEX.fullmatch(intent['vault_before']))
    need(all(type(intent[k]) is int for k in ('start', 'end', 'record_count')))
    need(0 <= intent['start'] < intent['end'] <= 2**63-1 and 1 <= intent['record_count'] <= 1000)
    need(intent['end']-intent['start'] == intent['record_count'])
    need((intent['vault_before'] is None) == (intent['start'] == 0))
    p = intent['position']
    need(type(p) is dict and set(p) == {'before_ref', 'after_ref', 'batch_ref', 'start_offset', 'end_offset'})
    need(type(p['batch_ref']) is str and HEX.fullmatch(p['batch_ref']))
    need(p['start_offset'] == intent['start'] and p['end_offset'] == intent['end'])
    need(p['before_ref'] == opaque(intent['fixture'], intent['source'], intent['vault_before']))
    need(p['after_ref'] == opaque(intent['fixture'], intent['source'], intent['vault_after']))
    history = json.loads(intent['stream_history'])
    need(set(history) == {'position', 'input_sha256'} and history['position'] == p)
    need(type(history['input_sha256']) is str and HEX.fullmatch(history['input_sha256']))
    need(canonical(history) == intent['stream_history'])


@contextmanager
def writer_lock(path):
    # Separate SQLite lock rolls back automatically on process death. It does
    # not include Vault/Stream/manifest commits in a shared transaction.
    db = sqlite3.connect(path, timeout=2, isolation_level=None)
    try:
        db.execute('CREATE TABLE IF NOT EXISTS owner(id INTEGER PRIMARY KEY)')
        db.execute('BEGIN IMMEDIATE')
        yield
    finally:
        if db.in_transaction:
            db.execute('ROLLBACK')
        db.close()


class Manifest:
    def __init__(self, path, source, fixture):
        need(all(type(x) is str and HEX.fullmatch(x) for x in (source, fixture)))
        self.path = str(path)
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('PRAGMA journal_mode=DELETE')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS meta(id INTEGER PRIMARY KEY CHECK(id=1), schema TEXT, source TEXT, fixture TEXT);
          CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, intent TEXT NOT NULL, state TEXT NOT NULL,
            vault INTEGER NOT NULL, stream INTEGER NOT NULL, updated TEXT NOT NULL, outcome TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS transitions(seq INTEGER PRIMARY KEY, job TEXT NOT NULL,
            state TEXT NOT NULL, vault INTEGER NOT NULL, stream INTEGER NOT NULL, at TEXT NOT NULL, outcome TEXT NOT NULL);
        ''')
        row = self.db.execute('SELECT schema,source,fixture FROM meta').fetchone()
        if row is None:
            self.db.execute('INSERT INTO meta VALUES(1,?,?,?)', (SCHEMA, source, fixture))
        else:
            if row != (SCHEMA, source, fixture):
                self.db.close()
                raise Rejected('MANIFEST_NAMESPACE_MISMATCH')
        self.source, self.fixture = source, fixture

    def jobs(self):
        rows = self.db.execute('SELECT id,intent,state,vault,stream,outcome FROM jobs').fetchall()
        need(len(rows) <= 1000, 'MANIFEST_LIMIT')
        result = []
        for identity, raw, state, vault, stream, outcome in rows:
            intent = json.loads(raw)
            validate_intent(intent)
            need(intent['source'] == self.source and intent['fixture'] == self.fixture, 'INTENT_NAMESPACE')
            need(canonical(intent) == raw and intent['id'] == identity)
            need(state in STATES and vault in (0, 1) and stream in (0, 1))
            need(not stream or vault)
            expected_flags = {'PREPARED': (0, 0), 'VAULT_COMMITTED': (1, 0),
                              'STREAM_COMMITTED': (1, 1), 'RECONCILED': (1, 1)}
            if state in expected_flags:
                need((vault, stream) == expected_flags[state], 'MANIFEST_STATE_INVALID')
            tail = self.db.execute('SELECT state,vault,stream,outcome FROM transitions WHERE job=? ORDER BY seq DESC LIMIT 1', (identity,)).fetchone()
            need(tail == (state, vault, stream, outcome), 'MANIFEST_AUDIT_MISMATCH')
            result.append((intent, state, bool(vault), bool(stream)))
        return sorted(result, key=lambda x: x[0]['start'])

    def write(self, intent, state, vault, stream, outcome='progress'):
        validate_intent(intent)
        need(intent['source'] == self.source and intent['fixture'] == self.fixture, 'INTENT_NAMESPACE')
        need(state in STATES and outcome in {'progress', 'verified', 'store_failure', 'divergence', 'invalid_history'})
        need(type(vault) is bool and type(stream) is bool and (not stream or vault), 'STATE_FLAGS')
        expected = {'PREPARED': (False, False), 'VAULT_COMMITTED': (True, False),
                    'STREAM_COMMITTED': (True, True), 'RECONCILED': (True, True)}
        need(state not in expected or (vault, stream) == expected[state], 'STATE_FLAGS')
        identity = intent['id']
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            old = self.db.execute('SELECT intent,state FROM jobs WHERE id=?', (identity,)).fetchone()
            need(old is None or old[0] == canonical(intent), 'CHANGED_RETRY')
            need(old is not None or state == 'PREPARED', 'INTENT_REQUIRED')
            allowed = {
                'PREPARED': {'VAULT_COMMITTED', 'RECOVERY_REQUIRED'},
                'VAULT_COMMITTED': {'VAULT_COMMITTED', 'STREAM_COMMITTED', 'RECOVERY_REQUIRED'},
                'STREAM_COMMITTED': {'STREAM_COMMITTED', 'RECONCILED', 'RECOVERY_REQUIRED'},
                'RECONCILED': {'RECOVERY_REQUIRED'},
                'RECOVERY_REQUIRED': {'VAULT_COMMITTED', 'RECOVERY_REQUIRED'},
            }
            need(old is None or state in allowed[old[1]], 'INVALID_TRANSITION')
            self.db.execute('INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?,?,?)',
                            (identity, canonical(intent), state, int(vault), int(stream), stamp(), outcome))
            self.db.execute('INSERT INTO transitions(job,state,vault,stream,at,outcome) VALUES(?,?,?,?,?,?)',
                            (identity, state, int(vault), int(stream), stamp(), outcome))

    def close(self):
        self.db.close()


class StoreProofs:
    """Read-only schema-bound adapter for these pinned experimental versions.

    Vault has no public batch reader. SQL and _decrypt usage are deliberately
    isolated here, not represented as a stable upstream public API.
    """
    def __init__(self, vault, stream):
        self.v, self.s = vault, stream

    def probe(self, intent):
        v, s = self.v.db, self.s.db
        source = intent['source']
        need(v.execute('SELECT source_ref FROM state').fetchone() == (source,), 'SOURCE_MISMATCH')
        need(s.execute('SELECT source FROM meta').fetchone() == (source,), 'SOURCE_MISMATCH')
        vb = v.execute('SELECT payload_sha256,before_ref,after_ref,start_offset,end_offset FROM batches WHERE batch_ref=?',
                       (intent['vault_batch'],)).fetchone()
        sb = s.execute('SELECT payload FROM source_batches WHERE batch_ref=?', (intent['position']['batch_ref'],)).fetchone()
        start, end = intent['start'], intent['end']
        vr = v.execute('SELECT e.offset,e.cursor_ref,e.event_ref,e.payload,p.payload FROM events e JOIN evidence p USING(offset) WHERE e.offset>=? AND e.offset<? ORDER BY e.offset', (start, end)).fetchall()
        sr = s.execute('SELECT d.offset,d.payload,p.payload FROM delivery d JOIN provenance p USING(offset) WHERE d.offset>=? AND d.offset<? ORDER BY d.offset', (start, end)).fetchall()
        if vb:
            need(vb == (intent['vault_payload'], intent['vault_before'], intent['vault_after'], start, end), 'VAULT_BATCH_DIVERGENCE')
            need(len(vr) == end-start and digest(vr) == intent['vault_rows'], 'VAULT_CONTENT_DIVERGENCE')
            cursors = v.execute('SELECT offset,cursor_ref,nonce,ciphertext FROM private_cursors WHERE offset>=? AND offset<? ORDER BY offset', (start, end)).fetchall()
            need(len(cursors) == end-start, 'VAULT_CURSOR_MISSING')
            for offset, ref, nonce, ciphertext in cursors:
                # Authentication includes key metadata and cursor reference.
                self.v._decrypt(ref, offset, nonce, ciphertext)
        else:
            need(not vr and v.execute('SELECT COUNT(*) FROM private_cursors WHERE offset>=? AND offset<?', (start, end)).fetchone()[0] == 0, 'VAULT_PARTIAL_HISTORY')
        if sb:
            need(sb == (intent['stream_history'],), 'STREAM_BATCH_DIVERGENCE')
            need(len(sr) == end-start and digest(sr) == intent['stream_rows'], 'STREAM_CONTENT_DIVERGENCE')
            for offset, raw, proof in sr:
                event = json.loads(raw)
                expected = canonical({k: val for k, val in event.items() if k != 'offset'})
                row = s.execute('SELECT payload,bucket,subject,endpoint,kind,disposition FROM event WHERE id=?', (event['event_ref'],)).fetchone()
                from stream_core import epoch
                metadata = (expected, int(epoch(event['event_time_utc'])//300)*300,
                            event['subject_ref'], event['endpoint_ref'], event['event_kind'])
                need(row is not None and row[:5] == metadata, 'STREAM_EVENT_DIVERGENCE')
                allowed = {'unscored'} if event['status'] == 'unscored' else {'candidate', 'late_not_applied'}
                need(row[5] in allowed, 'STREAM_DISPOSITION_DIVERGENCE')
        else:
            need(not sr, 'STREAM_PARTIAL_HISTORY')
        need(not sb or vb, 'STREAM_AHEAD_OF_VAULT')
        return bool(vb), bool(sb)

    def verify_all(self, jobs):
        vnext = snext = 0
        vref = sref = None
        vc = sc = 0
        previous = None
        for intent, state, claimed_v, claimed_s in jobs:
            need(intent['source'] == self.v.source_ref and intent['start'] == (previous['end'] if previous else 0), 'INTENT_CHAIN_DIVERGENCE')
            if previous:
                need(intent['vault_before'] == previous['vault_after'] and intent['position']['before_ref'] == previous['position']['after_ref'], 'INTENT_CURSOR_DIVERGENCE')
            actual_v, actual_s = self.probe(intent)
            need((not claimed_v or actual_v) and (not claimed_s or actual_s), 'COMMITTED_STORE_MISSING')
            if state == 'RECONCILED':
                need(actual_v and actual_s, 'RECONCILED_STORE_MISSING')
            if actual_v:
                need(vnext == intent['start'], 'VAULT_GAP')
                vnext, vref, vc = intent['end'], intent['vault_after'], vc+1
            if actual_s:
                need(snext == intent['start'], 'STREAM_GAP')
                snext, sref, sc = intent['end'], intent['position']['after_ref'], sc+1
            previous = intent
        v, s = self.v.db, self.s.db
        need(v.execute('SELECT cursor_ref,next_offset FROM state').fetchone() == (vref, vnext), 'VAULT_HEAD_DIVERGENCE')
        need(s.execute('SELECT next_offset FROM meta').fetchone() == (snext,), 'STREAM_HEAD_DIVERGENCE')
        need(s.execute('SELECT cursor_ref,next_offset FROM source_position').fetchone() == ((sref, snext) if sc else None), 'STREAM_CURSOR_DIVERGENCE')
        for table in ('events', 'evidence', 'private_cursors'):
            need(v.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] == vnext, 'VAULT_EXTRA_ROWS')
        for table in ('delivery', 'provenance'):
            need(s.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] == snext, 'STREAM_EXTRA_ROWS')
        need(v.execute('SELECT COUNT(*) FROM batches').fetchone()[0] == vc, 'VAULT_EXTRA_BATCH')
        need(s.execute('SELECT COUNT(*) FROM source_batches').fetchone()[0] == sc, 'STREAM_EXTRA_BATCH')
        need(v.execute('SELECT COUNT(*) FROM cursor_key_metadata').fetchone()[0] == vnext, 'VAULT_EXTRA_KEY_METADATA')
        ids = {json.loads(x[0])['event_ref'] for x in s.execute('SELECT payload FROM delivery')}
        need({x[0] for x in s.execute('SELECT id FROM event')} == ids, 'STREAM_EXTRA_EVENTS')


def prepare(prepared, cursors, before_cursor, fixture):
    """Validate completely before durable intent or either store is modified."""
    from journal_cursor import cursor_ref, validate_cursor
    from encrypted_cursor_vault import canonical as vault_json, sha, EVENT_DOMAIN, BATCH_DOMAIN
    from stream_core import Stream, utc, epoch
    from ordered_adapter import attach_source_position
    need(type(prepared) is dict and set(prepared) == {'schema', 'source_ref', 'batch_ref',
        'projection_sha256', 'records', 'private_evidence', 'offset_semantics',
        'source_coverage_accepted', 'model_binding_verified'}, 'PREPARED_SCHEMA')
    need(prepared['schema'] == 'dfp-prepared-ordered-batch-1' and
         prepared['offset_semantics'] == 'caller_ordered_delivery_sequence_not_kafka_offset')
    need(prepared['source_coverage_accepted'] is False and prepared['model_binding_verified'] is False)
    for x in (fixture, prepared['source_ref'], prepared['batch_ref'], prepared['projection_sha256']):
        need(type(x) is str and HEX.fullmatch(x))
    need(type(cursors) is list and 1 <= len(cursors) <= 1000 and len(cursors) == len(prepared['records']))
    refs = [cursor_ref(validate_cursor(x)) for x in cursors]
    need(len(refs) == len(set(refs)), 'DUPLICATE_CURSOR')
    before = cursor_ref(validate_cursor(before_cursor)) if before_cursor is not None else None
    start = prepared['records'][0]['offset']
    need(type(start) is int and start >= 0 and (before is None) == (start == 0), 'INITIAL_MAPPING')
    need(prepared['batch_ref'] == digest([prepared['source_ref'], start, prepared['projection_sha256']]), 'BATCH_REFERENCE')
    positioned = attach_source_position(copy.deepcopy(prepared), opaque(fixture, prepared['source_ref'], before), opaque(fixture, prepared['source_ref'], refs[-1]))
    trial = Stream(':memory:', prepared['source_ref'], initial_offset=start)
    try:
        from ordered_adapter import apply_batch
        apply_batch(trial, positioned)
    finally:
        trial.close()
    records = []
    vr, sr, envelope_records = [], [], []
    for i, (raw, ref, row, evidence) in enumerate(zip(cursors, refs, prepared['records'], prepared['private_evidence'])):
        payload = dict(row, event_time_utc=utc(epoch(row['event_time_utc'])))
        record = {'cursor': raw, 'payload': payload, 'evidence': evidence}
        records.append(record)
        event_ref = sha(EVENT_DOMAIN + prepared['source_ref'].encode() + ref.encode())
        pr, er = vault_json(payload), vault_json(evidence)
        vr.append([start+i, ref, event_ref, pr, er])
        envelope_records.append({'cursor_ref': ref, 'event_ref': event_ref, 'payload': pr, 'evidence': er})
        sr.append([start+i, canonical(payload), canonical(evidence)])
    envelope = {'source_ref': prepared['source_ref'], 'before_ref': before, 'after_ref': refs[-1], 'records': envelope_records}
    vh = sha(vault_json(envelope).encode())
    intent = {'schema': SCHEMA, 'id': prepared['batch_ref'], 'source': prepared['source_ref'], 'fixture': fixture,
              'payload_hash': digest([prepared, refs, before]), 'start': start, 'end': start+len(refs), 'record_count': len(refs),
              'vault_before': before, 'vault_after': refs[-1], 'vault_batch': sha(BATCH_DOMAIN+vh.encode()),
              'vault_payload': vh, 'vault_rows': digest(vr), 'stream_rows': digest(sr),
              'position': positioned['source_position'],
              'stream_history': canonical({'position': positioned['source_position'], 'input_sha256': digest([prepared['records'], prepared['private_evidence']])})}
    validate_intent(intent)
    return intent, positioned, records


class Coordinator:
    def __init__(self, manifest, vault, stream, hook=None):
        self.m, self.v, self.s = manifest, vault, stream
        self.proofs = StoreProofs(vault, stream)
        self.hook = hook or (lambda stage: None)

    def run(self, prepared, cursors, before_cursor=None):
        from ordered_adapter import apply_batch
        need(not any(db.in_transaction for db in (self.m.db, self.v.db, self.s.db)), 'EXTERNAL_TRANSACTION')
        try:
            intent, positioned, records = prepare(prepared, cursors, before_cursor, self.m.fixture)
            need(intent['source'] == self.m.source, 'SOURCE_MISMATCH')
        except Exception:
            raise Rejected('INPUT_REJECTED') from None
        with writer_lock(self.m.path+'.writer-lock'):
            jobs = self.m.jobs()
            existing = next((x for x in jobs if x[0]['id'] == intent['id']), None)
            need(existing is None or existing[0] == intent, 'CHANGED_RETRY')
            need(all(x[1] == 'RECONCILED' or x[0]['id'] == intent['id'] for x in jobs), 'PENDING_RECOVERY')
            persisted = existing is not None
            try:
                self.proofs.verify_all(jobs)
                if existing is None:
                    need(intent['start'] == (jobs[-1][0]['end'] if jobs else 0), 'OFFSET_CONTINUITY')
                    if jobs:
                        previous = jobs[-1][0]
                        need(intent['vault_before'] == previous['vault_after'], 'CURSOR_CONTINUITY')
                    self.hook('before_prepare')
                    self.m.write(intent, 'PREPARED', False, False)
                    persisted = True
                    self.hook('after_prepare')
                if existing and existing[1] == 'RECONCILED':
                    return self.result(intent, True)
                actual_v, actual_s = self.proofs.probe(intent)
                if not actual_v:
                    self.hook('before_vault')
                    self.v.commit_batch(records, before_cursor)
                    self.hook('after_vault')
                need(self.proofs.probe(intent)[0], 'VAULT_READBACK')
                if not (existing and existing[1] == 'STREAM_COMMITTED'):
                    self.m.write(intent, 'VAULT_COMMITTED', True, False)
                    self.hook('after_vault_manifest')
                if not actual_s:
                    apply_batch(self.s, positioned)
                    self.hook('after_stream')
                need(self.proofs.probe(intent) == (True, True), 'STORE_READBACK')
                self.m.write(intent, 'STREAM_COMMITTED', True, True)
                self.hook('after_stream_manifest')
                self.proofs.verify_all(self.m.jobs())
                self.hook('before_reconcile')
                self.m.write(intent, 'RECONCILED', True, True, 'verified')
                self.hook('after_reconcile')
                return self.result(intent, False)
            except Exception:
                # Never roll back another store or claim that missing proof is
                # success. A failed manifest update can itself fail; durable
                # earlier state remains recoverable by exact caller replay.
                if persisted:
                    try:
                        self.m.write(intent, 'RECOVERY_REQUIRED', bool(existing and existing[2]), bool(existing and existing[3]), 'store_failure')
                    except Exception:
                        pass
                raise Rejected('RECOVERY_REQUIRED' if persisted else 'PREFLIGHT_REJECTED') from None

    @staticmethod
    def result(intent, duplicate):
        return {'schema': SCHEMA, 'state': 'RECONCILED', 'transaction_ref': intent['id'],
                'records': intent['record_count'], 'duplicate': duplicate,
                'cross_store_atomic': False, 'source_coverage_accepted': False,
                'production_ready': False, 'automated_response_allowed': False}
