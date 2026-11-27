"""Synthetic ledger/budget migration tests; no GPU, service or live files."""
import hashlib
from contextlib import closing
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
import types
from unittest.mock import Mock, patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('extension',HERE/'dfp_booking_extension_helpers_20261123.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)


class Migration(unittest.TestCase):
    def test_extended_runtime_booking_and_pause_gate(self):
        # Candidate source is provided beside this fixture by the builder.
        source=(HERE/'runtime-v1-input.py').read_text(encoding='utf-8')
        candidate=types.ModuleType('runtime_fixture')
        exec(compile(h.runtime_source(source),'<extended runtime>','exec'),candidate.__dict__)
        self.assertEqual(candidate.gpu_mode(candidate.START+1,12,''),'booking_available')
        self.assertEqual(candidate.gpu_mode(candidate.START+1,108,''),'booking_batch_limit')
        self.assertEqual(candidate.gpu_mode(candidate.END-300,0,''),'outside_booking')
        controller=Mock()
        controller.cycle.return_value={'production_changed':False,'source_database_written':False,'ai_risk':'Not assessed'}
        with patch.object(candidate,'uncertain',return_value=0):
            report=candidate.tick(controller,Mock(),Mock(),{'used':5,'blocked':''},Mock(),Path('/fixture'),Path('/fixture'),candidate.START+1,paused=True)
        self.assertIsNone(controller.cycle.call_args.kwargs['scorer'])
        self.assertEqual(report['gpu_mode'],'activation_hold')

    def test_carries_used_count_without_reset(self):
        self.assertEqual(h.carry_budget({'used':5,'blocked':''}),{'used':5,'blocked':'','previous_limit':12,'maximum':108})

    def test_exhausted_initial_budget_can_migrate(self):
        self.assertEqual(h.carry_budget({'used':12,'blocked':''})['used'],12)

    def test_blocked_and_invalid_budget_refused(self):
        for value in ({'used':5,'blocked':'uncertain'},{'used':True,'blocked':''},{'used':13,'blocked':''},{'used':-1,'blocked':''}):
            with self.assertRaisesRegex(ValueError,'OLD_BUDGET'):h.carry_budget(value)

    def test_exact_unit_only(self):
        value='WorkingDirectory=/old\nExecStart=/old/entry.py\nUMask=0077\n'
        self.assertEqual(h.unit_source(value,'/old','/new'),'WorkingDirectory=/new\nExecStart=/new/entry.py\nUMask=0077\n')
        with self.assertRaises(ValueError):h.unit_source(value+'Environment=EXTRA=/old\n','/old','/new')

    def test_patch_must_be_applied_once(self):
        value="need(self.calls<12,'TRIAL_BATCH_LIMIT')"
        patched=h.backend_source(value)
        self.assertIn('self.calls<108',patched)
        with self.assertRaises(ValueError):h.backend_source(patched)

    def ledger(self,folder,state='committed'):
        path=Path(folder).resolve()/'ledger.sqlite'
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE attempts(state TEXT)')
            db.execute('INSERT INTO attempts VALUES (?)',(state,))
        return path

    def test_idle_fence_blocks_new_reservation_without_content_change(self):
        with tempfile.TemporaryDirectory() as folder:
            path=self.ledger(folder);before=hashlib.sha256(path.read_bytes()).hexdigest()
            db=h.fence(path);self.assertIsNotNone(db)
            try:
                with closing(sqlite3.connect(path,timeout=.01)) as competitor, competitor:
                    with self.assertRaises(sqlite3.OperationalError):competitor.execute('BEGIN IMMEDIATE')
            finally:db.rollback();db.close()
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)
            with closing(sqlite3.connect(path,timeout=.01)) as competitor, competitor:competitor.execute('BEGIN IMMEDIATE');competitor.rollback()

    def test_outstanding_dispatch_never_grants_pause_fence(self):
        with tempfile.TemporaryDirectory() as folder:
            path=self.ledger(folder,'dispatched')
            self.assertIsNone(h.fence(path))
            with closing(sqlite3.connect(path)) as db, db:self.assertEqual(db.execute('SELECT state FROM attempts').fetchone()[0],'dispatched')

    def test_other_ledger_transaction_is_not_interrupted(self):
        with tempfile.TemporaryDirectory() as folder:
            path=self.ledger(folder)
            with closing(sqlite3.connect(path)) as writer, writer:
                writer.execute('BEGIN IMMEDIATE')
                self.assertIsNone(h.fence(path))
                writer.rollback()


if __name__=='__main__':unittest.main()
