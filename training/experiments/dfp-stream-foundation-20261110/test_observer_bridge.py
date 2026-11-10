import copy
import unittest
from observer_bridge import bridge, SCHEMA, FIELDS
from stream_core import Stream, digest


def projection(**changes):
    r = dict(schema_version=SCHEMA, journal_record_ref='1'*64,
             event_time_utc='2026-11-10T00:01:00Z', poll_observed_at_utc='2026-11-10T00:01:30Z',
             query_snapshot_sha256='2'*64, query_row=1,
             status='candidate_mapping_only_not_scored', reason='unverified_journal_format_identity_and_coverage',
             event_kind='ssh_auth_success', subject_role='candidate_account',
             subject_ref='b'*64, actor_ref=None, target_ref='b'*64, attempt_ref=None, source_ip_ref=None,
             model_scored=False, window_complete=False, source_coverage_accepted=False, training_eligible=False,
             identity_scope='bounded_journal_observation_candidate_not_legacy_event_uid')
    r.update(changes)
    return r


def convert(rows, **changes):
    args=dict(expected_projection_sha256=digest(rows), endpoint_ref='a'*64, cohort_refs=['b'*64])
    args.update(changes)
    return bridge(rows, **args)


class BridgeTests(unittest.TestCase):
    def test_exact_schema_and_input_immutable(self):
        r=projection();self.assertEqual(set(r),FIELDS)
        original=copy.deepcopy(r);out=convert([r])
        self.assertEqual(r,original)
        self.assertEqual(out['records'][0]['subject_ref'],'b'*64)
        self.assertFalse(out['model_binding_verified'])

    def test_hash_mismatch_rejected(self):
        with self.assertRaises(ValueError):convert([projection()], expected_projection_sha256='f'*64)

    def test_raw_field_rejected(self):
        with self.assertRaises(ValueError):convert([projection(full_log='PRIVATE')])

    def test_safety_promotion_rejected(self):
        for k in ('model_scored','window_complete','source_coverage_accepted','training_eligible'):
            with self.assertRaises(ValueError):convert([projection(**{k:True})])

    def test_sudo_uses_actor_not_target(self):
        r=projection(event_kind='sudo_invocation',subject_role='initiating_account',actor_ref='b'*64,target_ref='c'*64)
        self.assertEqual(convert([r])['records'][0]['subject_ref'],'b'*64)
        with self.assertRaises(ValueError):convert([dict(r,actor_ref='c'*64)])

    def test_wrong_role_rejected(self):
        with self.assertRaises(ValueError):convert([projection(subject_role='initiating_account')])

    def test_foreign_account_kept_unscored(self):
        out=convert([projection(subject_ref='c'*64,target_ref='c'*64)])
        self.assertEqual(out['accounting']['unscored'],1)
        self.assertIsNone(out['records'][0]['subject_ref'])

    def test_unknown_not_called_benign(self):
        r=projection(status='unscored',reason='unsupported_message_format',event_kind=None,
                     subject_role=None,subject_ref=None,target_ref=None)
        out=convert([r])
        self.assertEqual(out['accounting']['reason:unsupported_message_format'],1)
        self.assertIsNone(out['records'][0]['event_kind'])

    def test_endpoint_attempt_not_account_feature(self):
        r=projection(event_kind='ssh_invalid_user_attempt',subject_role='attempted_name_not_verified_account',
                     subject_ref=None,target_ref=None,attempt_ref='d'*64)
        out=convert([r]);self.assertEqual(out['records'][0]['status'],'unscored')
        self.assertEqual(out['private_evidence'][0]['disposition_reason'],'endpoint_attempt_context_not_account_feature')

    def test_duplicate_and_conflict(self):
        out=convert([projection(),projection()]);self.assertEqual(out['accounting']['candidate'],1)
        self.assertEqual(out['accounting']['identical_projection_retries'],1)
        with self.assertRaises(ValueError):convert([projection(),projection(query_row=2)])

    def test_poll_before_event_rejected(self):
        with self.assertRaises(ValueError):convert([projection(poll_observed_at_utc='2026-11-10T00:00:00Z')])

    def test_no_implicit_cohort_or_namespace_reuse(self):
        rows=[projection()]
        one=convert(rows);two=convert(rows,endpoint_ref='e'*64)
        self.assertNotEqual(one['source_ref'],two['source_ref'])
        with self.assertRaises(ValueError):convert(rows,cohort_refs=[])

    def test_bridge_to_core_end_to_end_all_six_features(self):
        rows=[]
        roles={'pam_session_open':'session_target_account','pam_session_close':'session_target_account',
               'sudo_invocation':'initiating_account'}
        from stream_core import FEATURES
        for i,kind in enumerate(FEATURES,1):
            rows.append(projection(journal_record_ref=f'{i:064x}',event_kind=kind,
                                   subject_role=roles.get(kind,'candidate_account'),
                                   actor_ref='b'*64 if kind=='sudo_invocation' else None))
        out=convert(rows);s=Stream(':memory:',out['source_ref'])
        try:
            s.ingest(out['records']);s.ingest(out['records'])
            s.close_windows('2026-11-10T00:05:00Z')
            item=s.pending()[0]
            self.assertEqual(item['features'],{k:1 for k in FEATURES})
            self.assertEqual(len(item['membership_refs']),6)
            self.assertFalse(item['window_complete']);self.assertIsNone(item['score'])
        finally:s.close()


if __name__=='__main__':unittest.main(verbosity=2)
