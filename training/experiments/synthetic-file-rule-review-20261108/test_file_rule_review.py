import copy
import unittest
from file_rule_review import build_synthetic_catalog

NAMES = {f'file-{i:02d}.txt' for i in range(12)}
RUN = 'a'*64
TIME = '2026-11-08T09:00:00Z'

def events(kind='rewrite', spacing=0.1):
    rows = []
    for i in range(6):
        name = f'file-{i:02d}.txt'
        start = i*spacing
        if kind != 'rename':
            rows.append(dict(kind='close_write', name=name, cookie=0, when=start))
        if kind != 'bulk':
            rows.extend([
                dict(kind='move_from', name=name, cookie=i+1, when=start+0.01),
                dict(kind='move_to', name=f'file-{i:02d}.review',
                     cookie=i+1, when=start+0.02),
            ])
    return rows

def build(rows, run=RUN):
    return build_synthetic_catalog(run, NAMES, rows, TIME)

class Tests(unittest.TestCase):
    def test_match_has_all_event_refs_without_legacy_uid(self):
        catalog, artifact = build(events())
        row = catalog['items'][0]
        self.assertEqual(row['score'], 6)
        self.assertEqual(len(row['evidence_refs']), 18)
        self.assertEqual(len(artifact['record_refs']), 18)
        self.assertNotIn('event_uid', row['evidence_refs'][0])
        self.assertEqual(artifact['processing_window_seconds'], 4.0)
        self.assertEqual(row['recommendation']['action'], 'investigate')
        self.assertFalse(catalog['automated_response_allowed'])

    def test_normal_bulk_and_rename_produce_no_match(self):
        for kind in ('bulk', 'rename'):
            self.assertEqual(build(events(kind))[0]['items'], [])

    def test_slow_rewrite_does_not_meet_four_second_rule(self):
        self.assertEqual(build(events(spacing=2))[0]['items'], [])

    def test_repeat_is_stable_and_run_changes_identity(self):
        rows = events()
        self.assertEqual(build(rows), build(rows))
        self.assertNotEqual(
            build(rows)[0]['items'][0]['alert_id'],
            build(rows, 'b'*64)[0]['items'][0]['alert_id'])

    def test_raw_action_and_pid_fields_rejected(self):
        for key in ('pid', 'command', 'actor_ref', 'automated_response_allowed'):
            rows = events()
            rows[0][key] = 'untrusted'
            with self.assertRaises(ValueError):
                build(rows)

    def test_time_regression_and_nonfinite_rejected(self):
        for value in (-1, float('nan'), float('inf'), True):
            rows = events()
            rows[1]['when'] = value
            with self.assertRaises(ValueError):
                build(rows)
        rows = events()
        rows[-1]['when'] = 0
        with self.assertRaises(ValueError):
            build(rows)

    def test_duplicate_cookie_rejected(self):
        rows = events()
        rows.insert(2, dict(rows[1]))
        with self.assertRaises(ValueError):
            build(rows)

    def test_membership_bound_rejects_without_truncation(self):
        with self.assertRaises(ValueError):
            build([dict(kind='close_write', name='file-00.txt',
                        cookie=0, when=i) for i in range(257)])

    def test_extra_events_after_match_are_not_silently_discarded(self):
        rows = events()
        rows.append(dict(kind='close_write', name='file-07.txt',
                         cookie=0, when=1))
        with self.assertRaises(ValueError):
            build(rows)

    def test_output_contains_no_file_names_and_inputs_unchanged(self):
        rows = events()
        before = copy.deepcopy(rows)
        import json
        result = json.dumps(build(rows))
        self.assertNotIn('file-00.txt', result)
        self.assertEqual(rows, before)

if __name__ == '__main__':
    unittest.main(verbosity=2)
