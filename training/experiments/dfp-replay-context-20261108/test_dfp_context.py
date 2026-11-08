import copy, unittest
from dfp_context import select_context, CONTRACT

SUBJECT, OTHER = 'a'*64, 'b'*64
MODELS = {SUBJECT:'c'*64, OTHER:'d'*64}

def row(subject=SUBJECT):
    return {
        'window_ref':'1'*64, 'subject_ref':subject, 'endpoint_id':'003',
        'feature_contract':CONTRACT,
        'window_start_utc':'2026-11-05T10:00:00Z',
        'window_end_utc':'2026-11-05T10:05:00Z',
        'source_mode':'replay', 'record_refs':['2'*64],
        'score':3.4, 'score_semantics':'reconstruction-error',
        'threshold_selected':False, 'coverage_accepted':False,
        'detection_quality_accepted':False,
        'automated_response_allowed':False, 'verdict':None,
    }

def query(**changes):
    return dict({
        'endpoint_id':'003', 'subject_ref':SUBJECT,
        'event_time_utc':'2026-11-05T10:05:01Z',
        'source_mode':'replay',
    }, **changes)

class Tests(unittest.TestCase):
    def test_matching_score_above_one_remains_native_loss(self):
        result = select_context([row()], MODELS, query())
        self.assertEqual(result['status'],'matched_replay_context')
        self.assertEqual(result['context']['score'],3.4)
        self.assertEqual(result['context']['model_sha256'],MODELS[SUBJECT])
        self.assertFalse(result['context']['causal_link_established'])

    def test_no_subject_is_not_inferred_from_endpoint(self):
        result = select_context([row()],MODELS,query(subject_ref=None))
        self.assertEqual(result['reason'],'subject_mapping_unavailable')
        self.assertIsNone(result['context'])

    def test_accounts_are_not_pooled(self):
        result = select_context([row()],MODELS,query(subject_ref=OTHER))
        self.assertEqual(result['status'],'unavailable')

    def test_replay_cannot_become_current_shadow_or_controlled_context(self):
        for mode in ('shadow','controlled-test'):
            result = select_context([row()],MODELS,query(source_mode=mode))
            self.assertEqual(result['reason'],'replay_cannot_establish_current_context')

    def test_old_scores_do_not_attach_to_november_eighth(self):
        result = select_context([row()],MODELS,query(
            event_time_utc='2026-11-08T10:05:01Z'))
        self.assertEqual(result['status'],'unavailable')

    def test_future_or_unclosed_window_is_not_used(self):
        self.assertEqual(select_context([row()],MODELS,query(
            event_time_utc='2026-11-05T10:04:59Z'))['status'],'unavailable')

    def test_boundary_is_closed_but_next_slot_has_no_score(self):
        self.assertEqual(select_context([row()],MODELS,query(
            event_time_utc='2026-11-05T10:05:00Z'))['status'],'matched_replay_context')
        self.assertEqual(select_context([row()],MODELS,query(
            event_time_utc='2026-11-05T10:10:00Z'))['status'],'unavailable')

    def test_duplicate_account_window_rejected(self):
        second = row()
        second.update(window_ref='3'*64,record_refs=['4'*64])
        with self.assertRaises(ValueError):
            select_context([row(),second],MODELS,query())

    def test_cross_account_membership_conflict_rejected(self):
        second = row(OTHER)
        second['window_ref'] = '3'*64
        with self.assertRaises(ValueError):
            select_context([row(),second],MODELS,query())

    def test_bad_scores_and_quality_promotion_rejected(self):
        for score in (True,-1,float('nan'),float('inf')):
            bad = row(); bad['score'] = score
            with self.assertRaises(ValueError):
                select_context([bad],MODELS,query())
        for key in ('threshold_selected','coverage_accepted',
                    'detection_quality_accepted','automated_response_allowed'):
            bad = row(); bad[key] = True
            with self.assertRaises(ValueError):
                select_context([bad],MODELS,query())

    def test_foreign_endpoint_raw_fields_and_action_fields_rejected(self):
        for key,value in (('endpoint_id','004'),('pid',123),('full_log','private')):
            bad = row(); bad[key] = value
            with self.assertRaises(ValueError):
                select_context([bad],MODELS,query())

    def test_no_mutation_or_zero_fill(self):
        rows, q = [row()], query()
        before = copy.deepcopy((rows,q))
        select_context(rows,MODELS,q)
        self.assertEqual((rows,q),before)
        self.assertIsNone(select_context([],MODELS,q)['context'])

if __name__ == '__main__':
    unittest.main(verbosity=2)
