"""Lifecycle fixtures: synthetic controller/scorer; never use a GPU or live DB."""
import importlib.util
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('lifecycle', Path(__file__).with_name('dfp_continuous_service_20261123.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Lifecycle(unittest.TestCase):
    def report(self):
        return dict(production_changed=False, source_database_written=False, ai_risk='Not assessed')

    def cycle(self, now, budget=None, error=None, pending=0):
        budget = budget if budget is not None else {'used': 0, 'blocked': ''}
        controller = Mock()
        controller.cycle.side_effect = [error, self.report()] if error else [self.report()]
        scorer, persist = Mock(), Mock()
        with patch.object(m, 'uncertain', return_value=pending):
            result = m.tick(controller, Mock(), scorer, budget, persist, Path('/fixture'), Path('/fixture'), now)
        return result, controller, budget, persist, scorer

    def test_booking_start(self):
        self.assertEqual(m.gpu_mode(m.START, 0, ''), 'booking_available')

    def test_before_start_cpu(self):
        result, control, *_ = self.cycle(m.START-1)
        self.assertEqual(result['gpu_mode'], 'outside_booking')
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])

    def test_cutoff_cpu(self):
        result, control, *_ = self.cycle(m.END-300)
        self.assertEqual(result['gpu_mode'], 'outside_booking')
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])

    def test_next_day_cpu(self):
        result, control, *_ = self.cycle(m.END+86400)
        self.assertEqual(result['gpu_mode'], 'outside_booking')
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])

    def test_ready_booking_passes_scorer(self):
        _, control, _, _, scorer = self.cycle(m.START+1)
        self.assertIs(control.cycle.call_args.kwargs['scorer'], scorer)

    def test_durable_limit_keeps_intake(self):
        result, control, *_ = self.cycle(m.START+1, {'used':m.MAX_BATCHES,'blocked':''})
        self.assertEqual(result['gpu_mode'], 'booking_batch_limit')
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])

    def test_uncertain_never_dispatches(self):
        result, control, budget, persist, _ = self.cycle(m.START+1, pending=1)
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])
        self.assertEqual(result['gpu_mode'], 'review_required')
        self.assertTrue(budget['blocked'])
        persist.assert_called_once()

    def test_review_latch_survives_restart(self):
        _, control, *_ = self.cycle(m.START+1, {'used':1,'blocked':'previous_failure'})
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])

    def test_busy_resource_deferred_without_retrying_dispatch(self):
        result, control, budget, _, _ = self.cycle(m.START+1, error=ValueError('GPU_ACTIVE_BEFORE_JOB'))
        self.assertEqual(result['gpu_mode'], 'resource_wait')
        self.assertEqual(budget['blocked'], '')
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])

    def test_unknown_failure_latches_gpu_and_continues_cpu(self):
        result, control, budget, _, _ = self.cycle(m.START+1, error=RuntimeError('private contents'))
        self.assertEqual(budget['blocked'], 'RuntimeError')
        self.assertNotIn('private contents', str(result))
        self.assertIsNone(control.cycle.call_args.kwargs['scorer'])

    def test_quality_flags_cannot_change(self):
        controller = Mock()
        controller.cycle.return_value = {**self.report(), 'ai_risk':'High'}
        with patch.object(m, 'uncertain', return_value=0), self.assertRaisesRegex(ValueError,'REPORT_SCOPE'):
            m.tick(controller, Mock(), Mock(), {'used':0,'blocked':''}, Mock(), Path('/fixture'), Path('/fixture'), m.START)

    def test_budget_written_before_dispatch_and_retained_on_error(self):
        budget={'used':0,'blocked':''}
        native=Mock()
        def dispatch(*args):
            self.assertEqual(budget['used'],1)
            persist.assert_called_once()
            raise RuntimeError('unknown')
        native.dispatch.side_effect=dispatch
        persist=Mock()
        scorer=m.DurableScorer(native,budget,persist)
        with patch.object(m.time,'time',return_value=m.START+1), self.assertRaises(RuntimeError):
            scorer.dispatch([],Path('/fixture'),{})
        self.assertEqual(budget['used'],1)

    def test_durable_limit_refuses_dispatch(self):
        native=Mock()
        scorer=m.DurableScorer(native,{'used':m.MAX_BATCHES,'blocked':''},Mock())
        with self.assertRaisesRegex(ValueError,'GPU_DISPATCH_GATE'):
            scorer.preflight(m.START+1)
        native.preflight.assert_not_called()

    @unittest.skipUnless(os.name=='posix','Linux file-lock fixture')
    def test_single_writer_lock_and_recovery(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name).resolve()/'lock'
            path.touch(mode=0o600)
            first=m.acquire(path)
            try:
                with self.assertRaises(BlockingIOError):m.acquire(path)
            finally:os.close(first)
            second=m.acquire(path)
            os.close(second)

    @unittest.skipUnless(os.name=='posix','Linux atomic status fixture')
    def test_atomic_status_ignores_abandoned_unique_temp(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name).resolve()
            orphan=folder/'.continuous-old'
            orphan.write_text('unfinished')
            target=folder/'status.json'
            m.atomic(target,{'ok':True})
            self.assertIn('true', target.read_text())
            self.assertEqual(orphan.read_text(),'unfinished')

    @unittest.skipUnless(os.name=='posix','Linux symlink fixture')
    def test_status_symlink_refused(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name).resolve()
            target=folder/'real';target.write_text('keep')
            link=folder/'link';link.symlink_to(target)
            with self.assertRaisesRegex(ValueError,'STATUS_SYMLINK'):m.atomic(link,{})
            self.assertEqual(target.read_text(),'keep')


if __name__=='__main__':unittest.main()
