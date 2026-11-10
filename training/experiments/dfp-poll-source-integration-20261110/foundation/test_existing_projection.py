import json
import sqlite3
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch
import existing_projection
import unittest
from existing_projection import rows_from_snapshot, prepare_snapshot
from ordered_adapter import apply_batch
from stream_core import Stream
from test_observer_bridge import projection


def snapshot(rows):
    db=sqlite3.connect(':memory:')
    try:
        db.execute('CREATE TABLE records(identity TEXT PRIMARY KEY,projection TEXT)')
        for row in rows:
            db.execute('INSERT INTO records VALUES(?,?)',(row['journal_record_ref'],json.dumps(row)))
        db.commit()
        return db.serialize()
    finally:db.close()


class ExistingProjectionTests(unittest.TestCase):
    def test_in_memory_deserialize_to_stream_not_source_path(self):
        raw=snapshot([projection()]);rows=rows_from_snapshot(raw)
        prepared,subjects=prepare_snapshot(rows,'a'*64)
        self.assertEqual(subjects,['b'*64])
        s=Stream(':memory:',prepared['source_ref'])
        try:
            apply_batch(s,prepared);apply_batch(s,prepared)
            s.close_windows('2026-11-10T00:05:00Z')
            self.assertEqual(s.summary()['durable_input_next_offset'],1)
            self.assertEqual(s.summary()['durable_provenance_rows'],1)
            self.assertEqual(s.pending()[0]['features']['ssh_auth_success'],1)
        finally:s.close()

    def test_snapshot_byte_limits(self):
        for raw in (b'',b'x'*(8*1024*1024+1)):
            with self.assertRaises(ValueError):rows_from_snapshot(raw)

    def test_empty_snapshot_not_promoted(self):
        with self.assertRaises(ValueError):rows_from_snapshot(snapshot([]))

    def test_row_identity_mismatch_rejected(self):
        db=sqlite3.connect(':memory:')
        try:
            db.execute('CREATE TABLE records(identity TEXT,projection TEXT)')
            db.execute('INSERT INTO records VALUES(?,?)',('f'*64,json.dumps(projection())))
            db.commit();raw=db.serialize()
        finally:db.close()
        with self.assertRaises(ValueError):rows_from_snapshot(raw)

    def test_unknown_schema_and_raw_field_rejected(self):
        with self.assertRaises(ValueError):rows_from_snapshot(snapshot([projection(schema_version='foreign')]))
        rows=rows_from_snapshot(snapshot([projection(full_log='PRIVATE')]))
        with self.assertRaises(ValueError):prepare_snapshot(rows,'a'*64)

    def test_unknown_and_candidate_accounting_not_labels(self):
        rows=rows_from_snapshot(snapshot([projection(),projection(journal_record_ref='3'*64,
            status='unscored',reason='unsupported_message_format',event_kind=None,subject_role=None,
            subject_ref=None,target_ref=None)]))
        prepared,_=prepare_snapshot(rows,'a'*64)
        self.assertEqual([x['status'] for x in prepared['records']],['candidate','unscored'])
        self.assertFalse(prepared['source_coverage_accepted'])

    def test_real_checkpointed_wal_snapshot_memory_copy_only(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            p=Path(tmp)/'wal.sqlite';db=sqlite3.connect(str(p))
            try:
                self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone()[0],'wal')
                db.execute('CREATE TABLE records(identity TEXT,projection TEXT)')
                row=projection();db.execute('INSERT INTO records VALUES(?,?)',(row['journal_record_ref'],json.dumps(row)))
                db.commit();db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            finally:db.close()
            raw=p.read_bytes();before=hashlib.sha256(raw).hexdigest()
            self.assertEqual(raw[18:20],b'\x02\x02')
            self.assertEqual(rows_from_snapshot(raw,wal_snapshot_verified=True),[row])
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)
            self.assertEqual(hashlib.sha256(raw).hexdigest(),before)

    def test_wal_requires_explicit_verified_snapshot(self):
        raw=snapshot([projection()]);wal=raw[:18]+b'\x02\x02'+raw[20:]
        with self.assertRaises(ValueError):rows_from_snapshot(wal)

    def test_unknown_or_mixed_header_modes_rejected(self):
        raw=snapshot([projection()])
        for versions in (b'\x01\x02',b'\x03\x03'):
            with self.assertRaises(ValueError):rows_from_snapshot(raw[:18]+versions+raw[20:],wal_snapshot_verified=True)

    def test_nonempty_wal_still_blocks_source_read(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            (Path(tmp)/'observations-private.sqlite-wal').write_bytes(b'PENDING')
            with patch.object(existing_projection,'ROOT',Path(tmp)), patch.object(existing_projection,'metadata_ok'), patch.object(existing_projection.os,'getuid',return_value=0,create=True):
                with self.assertRaises(ValueError):existing_projection.sidecars()

    def test_empty_wal_and_retained_shm_size_guard(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            (Path(tmp)/'observations-private.sqlite-wal').write_bytes(b'')
            shm=Path(tmp)/'observations-private.sqlite-shm';shm.write_bytes(b'x'*32768)
            with patch.object(existing_projection,'ROOT',Path(tmp)), patch.object(existing_projection,'metadata_ok'), patch.object(existing_projection.os,'getuid',return_value=0,create=True):
                existing_projection.sidecars()
                shm.write_bytes(b'x'*32769)
                with self.assertRaises(ValueError):existing_projection.sidecars()


if __name__=='__main__':unittest.main(verbosity=2)
