import copy
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from coordinator import Coordinator, Manifest, Rejected, digest, opaque, prepare
from synthetic_fixtures import batch, stores, close, windows_test_shim

windows_test_shim()


class Crash(BaseException):
    pass


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.c, self.provider = stores(self.root)

    def tearDown(self):
        close(self.c)
        self.tmp.cleanup()

    def run_batch(self, start=0, n=2):
        p, cursors, before = batch(start, n)
        return self.c.run(p, cursors, before)

    def reopen(self):
        close(self.c)
        self.c, self.provider = stores(self.root)

    def counts(self):
        return (self.c.v.summary()['events'], self.c.s.summary()['durable_input_next_offset'])

    def test_success_all_states_and_exact_retry(self):
        result = self.run_batch()
        self.assertEqual(result['state'], 'RECONCILED')
        self.assertFalse(result['cross_store_atomic'])
        self.assertFalse(result['source_coverage_accepted'])
        self.assertEqual([r[0] for r in self.c.m.db.execute('SELECT state FROM transitions')],
                         ['PREPARED', 'VAULT_COMMITTED', 'STREAM_COMMITTED', 'RECONCILED'])
        self.assertTrue(self.run_batch()['duplicate'])
        self.assertEqual(self.counts(), (2, 2))

    def test_older_retry_does_not_rewind(self):
        self.run_batch(); self.run_batch(2)
        self.assertTrue(self.run_batch()['duplicate'])
        self.assertEqual(self.counts(), (4, 4))

    def test_changed_payload_same_batch_rejected_no_history_mutation(self):
        self.run_batch()
        p, cursors, before = batch()
        p['records'][0]['event_kind'] = 'ssh_auth_failure'
        old = self.c.m.db.execute('SELECT * FROM transitions').fetchall()
        with self.assertRaises(Rejected): self.c.run(p, cursors, before)
        self.assertEqual(old, self.c.m.db.execute('SELECT * FROM transitions').fetchall())
        self.assertEqual(self.counts(), (2, 2))

    def test_cursor_continuity_mismatch(self):
        self.run_batch()
        p, cursors, _ = batch(2)
        with self.assertRaises(Rejected): self.c.run(p, cursors, 'wrong-synthetic-before')
        self.assertEqual(self.counts(), (2, 2))

    def test_foreign_source(self):
        p, cursors, before = batch()
        p['source_ref'] = 'e'*64
        with self.assertRaises(Rejected): self.c.run(p, cursors, before)
        self.assertEqual(self.counts(), (0, 0))

    def test_namespace_reopen_rejected(self):
        with self.assertRaises(Rejected): Manifest(self.root/'manifest.sqlite', 'e'*64, 'd'*64)

    def test_input_not_mutated(self):
        args = batch(); old = copy.deepcopy(args)
        self.c.run(*args)
        self.assertEqual(args, old)

    def test_first_anchor_is_fixture_bound_not_completeness(self):
        args = batch(); intent, _, _ = prepare(*args, 'd'*64)
        self.assertIsNone(intent['vault_before'])
        self.assertEqual(intent['position']['before_ref'], opaque('d'*64, intent['source'], None))
        self.assertNotEqual(intent['position']['before_ref'], opaque('e'*64, intent['source'], None))

    def test_raw_field_rejected_before_intent(self):
        p, cursors, before = batch(); p['records'][0]['raw_cursor'] = cursors[0]
        with self.assertRaises(Rejected): self.c.run(p, cursors, before)
        self.assertEqual(self.c.m.jobs(), [])

    def test_empty_duplicate_cursor_and_bad_initial_mapping(self):
        p, cursors, _ = batch()
        for cs, before in [([], None), ([cursors[0]]*2, None), (cursors, 'unexpected')]:
            with self.assertRaises(Rejected): self.c.run(p, cs, before)
        self.assertEqual(self.counts(), (0, 0))

    def test_recovery_required_on_store_failure_then_exact_recovery(self):
        self.c.s.commit_guard = lambda: (_ for _ in ()).throw(ValueError('never echo private data'))
        with self.assertRaisesRegex(Rejected, '^RECOVERY_REQUIRED$'): self.run_batch()
        self.assertEqual(self.counts(), (2, 0))
        self.assertEqual(self.c.m.jobs()[0][1], 'RECOVERY_REQUIRED')
        self.c.s.commit_guard = None
        self.run_batch()
        self.assertEqual(self.counts(), (2, 2))

    def test_pending_batch_blocks_new_batch(self):
        self.c.hook = lambda point: (_ for _ in ()).throw(Crash()) if point == 'after_prepare' else None
        with self.assertRaises(Crash): self.run_batch()
        with self.assertRaisesRegex(Rejected, 'PENDING_RECOVERY'): self.run_batch(2)

    def test_manifest_write_failure_before_intent_no_store_writes(self):
        self.c.m.db.execute("CREATE TRIGGER fail BEFORE INSERT ON jobs BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(Rejected): self.run_batch()
        self.assertEqual(self.counts(), (0, 0)); self.assertEqual(self.c.m.jobs(), [])

    def test_manifest_write_failure_after_vault_commit_restarts(self):
        original = self.c.m.write
        def fail(intent, state, *args):
            if state != 'PREPARED': raise sqlite3.OperationalError('fixture')
            return original(intent, state, *args)
        with patch.object(self.c.m, 'write', fail):
            with self.assertRaises(Rejected): self.run_batch()
        self.assertEqual(self.counts(), (2, 0))
        self.reopen(); self.run_batch()
        self.assertEqual(self.counts(), (2, 2))

    def test_vault_content_divergence_no_repair(self):
        self.run_batch()
        self.c.v.db.execute("UPDATE events SET payload='{}' WHERE offset=0")
        with self.assertRaises(Rejected): self.run_batch()
        self.assertEqual(self.c.v.db.execute('SELECT payload FROM events WHERE offset=0').fetchone()[0], '{}')

    def test_stream_content_divergence_no_repair(self):
        self.run_batch()
        self.c.s.db.execute("UPDATE delivery SET payload='{}' WHERE offset=0"); self.c.s.db.commit()
        with self.assertRaises(Rejected): self.run_batch()
        self.assertEqual(self.counts(), (2, 2))

    def test_stream_denormalized_event_metadata_divergence(self):
        self.run_batch()
        self.c.s.db.execute("UPDATE event SET kind='sudo_invocation' WHERE kind='ssh_auth_success'")
        self.c.s.db.commit()
        with self.assertRaises(Rejected): self.run_batch()

    def test_stream_all_derived_columns_and_disposition_guard(self):
        for column, value in [('bucket', 0), ('subject', 'f'*64), ('endpoint', 'f'*64),
                              ('kind', 'sudo_invocation'), ('disposition', 'unscored')]:
            with self.subTest(column=column), tempfile.TemporaryDirectory() as root:
                c, _ = stores(root)
                try:
                    c.run(*batch())
                    c.s.db.execute('UPDATE event SET '+column+'=?', (value,)); c.s.db.commit()
                    with self.assertRaises(Rejected): c.run(*batch())
                finally: close(c)

    def test_head_divergence(self):
        self.run_batch()
        self.c.s.db.execute("UPDATE source_position SET cursor_ref=?", ('f'*64,)); self.c.s.db.commit()
        with self.assertRaises(Rejected): self.run_batch()

    def test_vault_head_divergence_remains_blocked_on_retry(self):
        self.run_batch()
        self.c.v.db.execute('UPDATE state SET cursor_ref=?', ('f'*64,))
        for _ in range(2):
            with self.assertRaises(Rejected): self.run_batch()
        self.assertEqual(self.counts(), (2, 2))

    def test_failure_after_stream_manifest_recovers_both_stores(self):
        def fail(point):
            if point == 'before_reconcile': raise ValueError('synthetic failure')
        self.c.hook = fail
        with self.assertRaises(Rejected): self.run_batch()
        self.assertEqual(self.c.m.jobs()[0][1], 'RECOVERY_REQUIRED')
        self.reopen(); self.run_batch()
        self.assertEqual(self.counts(), (2, 2))

    def test_unmanifested_store_batch_not_adopted(self):
        p, cursors, before = batch(); intent, _, records = prepare(p, cursors, before, 'd'*64)
        self.c.v.commit_batch(records)
        with self.assertRaises(Rejected): self.run_batch()
        self.assertEqual(self.c.m.jobs(), [])

    def test_missing_committed_store_rejected(self):
        self.run_batch()
        self.c.s.db.execute('DELETE FROM source_batches'); self.c.s.db.commit()
        with self.assertRaises(Rejected): self.run_batch()

    def test_ciphertext_tampering_historical_cursor_detected(self):
        self.run_batch(); self.run_batch(2)
        self.c.v.db.execute('UPDATE private_cursors SET ciphertext=? WHERE offset=0', (b'broken',))
        with self.assertRaises(Rejected): self.run_batch(2)

    def test_unknown_key_metadata_rejected(self):
        self.run_batch()
        self.c.v.db.execute('UPDATE cursor_key_metadata SET key_version=999 WHERE offset=0')
        with self.assertRaises(Rejected): self.run_batch()

    def test_rotation_recovery_reads_old_key(self):
        self.run_batch()
        self.provider.activate('synthetic-new', 2)
        self.run_batch(2)
        self.reopen()
        self.run_batch(); self.run_batch(2)
        self.assertEqual(self.counts(), (4, 4))
        self.assertEqual(self.c.v.db.execute('SELECT DISTINCT key_version FROM cursor_key_metadata ORDER BY key_version').fetchall(), [(1,), (2,)])

    def test_old_key_required_even_after_rotation(self):
        self.run_batch()
        self.provider.activate('synthetic-new', 2); self.run_batch(2)
        from key_provider import KeyProvider
        self.c.v.key_provider = KeyProvider({('synthetic-new', 2): b'N'*32}, ('synthetic-new', 2))
        with self.assertRaises(Rejected): self.run_batch(2)

    def test_crash_recovery_of_rotated_batch_with_old_history(self):
        self.run_batch(); self.provider.activate('synthetic-new', 2)
        def crash(point):
            if point == 'after_vault': raise Crash()
        self.c.hook = crash
        with self.assertRaises(Crash): self.run_batch(2)
        self.assertEqual(self.counts(), (4, 2))
        self.reopen(); self.run_batch(2)
        self.assertEqual(self.counts(), (4, 4))

    def test_no_raw_cursor_key_or_private_exception_in_manifest_logs(self):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            result = self.run_batch()
            self.c.s.commit_guard = lambda: (_ for _ in ()).throw(ValueError('SYNTHETIC-PRIVATE-SECRET'))
            with self.assertRaises(Rejected) as err: self.run_batch(2)
        material = (self.root/'manifest.sqlite').read_bytes()+output.getvalue().encode()+str(err.exception).encode()+json.dumps(result).encode()
        for token in [b'SYNTHETIC-PRIVATE-CURSOR-', b'O'*32, b'N'*32, b'SYNTHETIC-PRIVATE-SECRET']:
            self.assertNotIn(token, material)

    def test_state_machine_invalid_transition_rolls_back(self):
        intent, _, _ = prepare(*batch(), 'd'*64)
        self.c.m.write(intent, 'PREPARED', False, False)
        with self.assertRaises(Rejected): self.c.m.write(intent, 'RECONCILED', True, True)
        self.assertEqual(self.c.m.jobs()[0][1], 'PREPARED')

    def test_manifest_state_tamper_fails_closed(self):
        self.run_batch()
        self.c.m.db.execute("UPDATE jobs SET state='PREPARED'")
        with self.assertRaises(Rejected): self.run_batch()

    def test_external_transaction_not_committed(self):
        self.c.s.db.execute('BEGIN')
        with self.assertRaisesRegex(Rejected, 'EXTERNAL_TRANSACTION'): self.run_batch()
        self.assertTrue(self.c.s.db.in_transaction)
        self.c.s.db.rollback()
        self.assertEqual(self.c.m.jobs(), [])

    def test_extra_orphan_stream_event_rejected(self):
        self.run_batch()
        row = self.c.s.db.execute('SELECT * FROM event LIMIT 1').fetchone()
        self.c.s.db.execute('INSERT INTO event VALUES(?,?,?,?,?,?,?)', ('f'*64, *row[1:])); self.c.s.db.commit()
        with self.assertRaises(Rejected): self.run_batch()

    def test_illegal_manifest_fields_never_written(self):
        intent, _, _ = prepare(*batch(), 'd'*64)
        intent['raw_cursor'] = 'SYNTHETIC-PRIVATE-CURSOR-0'
        with self.assertRaises(Rejected): self.c.m.write(intent, 'PREPARED', False, False)
        self.assertEqual(self.c.m.jobs(), [])

    def test_two_processes_exact_retry_serialized(self):
        command = [sys.executable, '-B', str(Path(__file__).with_name('synthetic_fixtures.py')), str(self.root), 'no-crash']
        first = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        second = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for child in (first, second):
            out, err = child.communicate(timeout=30)
            self.assertEqual(child.returncode, 0, err.decode(errors='replace')[:1000])
        self.assertEqual(self.counts(), (2, 2))
        self.assertEqual(len(self.c.m.jobs()), 1)

    def test_restart_crash_boundaries(self):
        for point, expected in [('before_prepare', (0, 0)), ('after_prepare', (0, 0)),
                ('before_vault', (0, 0)), ('after_vault', (2, 0)),
                ('after_vault_manifest', (2, 0)), ('after_stream', (2, 2)),
                ('after_stream_manifest', (2, 2)), ('before_reconcile', (2, 2)), ('after_reconcile', (2, 2))]:
            with self.subTest(point=point), tempfile.TemporaryDirectory() as root:
                def crash(stage):
                    if stage == point: raise Crash()
                c, _ = stores(root, crash)
                try:
                    with self.assertRaises(Crash): c.run(*batch())
                    self.assertEqual((c.v.summary()['events'], c.s.summary()['durable_input_next_offset']), expected)
                finally: close(c)
                c, _ = stores(root)
                try:
                    self.assertEqual(c.run(*batch())['state'], 'RECONCILED')
                    self.assertEqual((c.v.summary()['events'], c.s.summary()['durable_input_next_offset']), (2, 2))
                finally: close(c)

    def test_actual_process_exit_each_boundary(self):
        for point in ('before_prepare', 'after_prepare', 'before_vault', 'after_vault',
                      'after_vault_manifest', 'after_stream', 'after_stream_manifest', 'before_reconcile', 'after_reconcile',
                      'inside_vault_transaction', 'inside_stream_transaction', 'inside_manifest_transaction'):
            with self.subTest(point=point), tempfile.TemporaryDirectory() as root:
                child = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('synthetic_fixtures.py')), root, point], capture_output=True, timeout=30)
                self.assertEqual(child.returncode, 19, child.stderr.decode(errors='replace')[:1000])
                c, _ = stores(root)
                try:
                    self.assertEqual(c.run(*batch())['state'], 'RECONCILED')
                finally: close(c)


if __name__ == '__main__':
    unittest.main(verbosity=2)
