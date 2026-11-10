"""Pure frozen observer-projection bridge. Does not open an observer DB or collector."""
from collections import Counter
from stream_core import FEATURES, HEX, canonical, digest, epoch, need, utc

SCHEMA = 'bounded-journal-auth-observation-0'
FIELDS = set('schema_version journal_record_ref event_time_utc poll_observed_at_utc query_snapshot_sha256 query_row status reason event_kind subject_role subject_ref actor_ref target_ref attempt_ref source_ip_ref model_scored window_complete source_coverage_accepted training_eligible identity_scope'.split())
REASONS = {'invalid_journal_projection', 'unsupported_message_format', 'invalid_source_port',
           'pam_service_program_conflict', 'cron_context_not_auth_baseline', 'subject_field_missing',
           'invalid_projection_or_ip', 'account_outside_reviewed_cohort'}
ROLES = {k: ('initiating_account' if k == 'sudo_invocation' else
             'session_target_account' if k in ('pam_session_open', 'pam_session_close') else
             'candidate_account') for k in FEATURES}


def bridge(rows, expected_projection_sha256, endpoint_ref, cohort_refs):
    """Offsets are frozen list positions only; never pass them as Kafka offsets.

    endpoint_ref/cohort_refs are caller-bound experimental scope, NOT accepted
    physical/account identity. Any real use needs independently checked bindings.
    """
    need(type(rows) is list and len(rows) <= 1000)
    need(len(canonical(rows)) <= 4 * 1024 * 1024)
    need(type(expected_projection_sha256) is str and HEX.fullmatch(expected_projection_sha256))
    need(digest(rows) == expected_projection_sha256)
    need(type(endpoint_ref) is str and HEX.fullmatch(endpoint_ref))
    need(type(cohort_refs) is list and 1 <= len(cohort_refs) <= 32)
    need(all(type(x) is str and HEX.fullmatch(x) for x in cohort_refs))
    need(len(set(cohort_refs)) == len(cohort_refs))
    scope = {'projection_sha256': expected_projection_sha256, 'endpoint_ref': endpoint_ref,
             'cohort_refs': sorted(cohort_refs), 'source_schema': SCHEMA,
             'identity_scope': 'caller_bound_experimental_not_verified_identity'}
    source_ref = digest(['observer-frozen-projection-adapter-1', scope])
    converted, evidence, seen = [], [], {}
    counts = Counter()
    for offset, r in enumerate(rows):
        need(type(r) is dict and set(r) == FIELDS)
        need(r['schema_version'] == SCHEMA)
        need(r['identity_scope'] == 'bounded_journal_observation_candidate_not_legacy_event_uid')
        for k in ('model_scored', 'window_complete', 'source_coverage_accepted', 'training_eligible'):
            need(r[k] is False)
        for k in ('journal_record_ref', 'query_snapshot_sha256'):
            need(type(r[k]) is str and HEX.fullmatch(r[k]))
        for k in ('subject_ref', 'actor_ref', 'target_ref', 'attempt_ref', 'source_ip_ref'):
            need(r[k] is None or (type(r[k]) is str and HEX.fullmatch(r[k])))
        need(type(r['query_row']) is int and 1 <= r['query_row'] <= 5000)
        t, observed = epoch(r['event_time_utc']), epoch(r['poll_observed_at_utc'])
        # A poll before its claimed event needs explicit clock review, not repair.
        need(t <= observed)
        normalized = dict(r, event_time_utc=utc(t), poll_observed_at_utc=utc(observed))
        fingerprint = digest(normalized)
        previous = seen.get(r['journal_record_ref'])
        if previous is not None:
            need(previous == fingerprint)
            counts['identical_projection_retries'] += 1
        else:
            seen[r['journal_record_ref']] = fingerprint
        candidate = False
        kind, subject = None, None
        if r['status'] == 'candidate_mapping_only_not_scored':
            need(r['reason'] == 'unverified_journal_format_identity_and_coverage')
            if r['event_kind'] == 'ssh_invalid_user_attempt':
                need(r['subject_role'] == 'attempted_name_not_verified_account' and r['subject_ref'] is None)
                need(r['attempt_ref'] is not None)
                reason = 'endpoint_attempt_context_not_account_feature'
            else:
                need(type(r['event_kind']) is str and r['event_kind'] in ROLES)
                need(r['subject_role'] == ROLES[r['event_kind']])
                need(r['subject_ref'] is not None and r['attempt_ref'] is None)
                if r['event_kind'] == 'sudo_invocation':
                    need(r['actor_ref'] == r['subject_ref'])
                else:
                    need(r['target_ref'] == r['subject_ref'])
                if r['subject_ref'] in cohort_refs:
                    candidate, kind, subject = True, r['event_kind'], r['subject_ref']
                    reason = 'candidate_not_scored'
                else:
                    reason = 'subject_not_in_caller_bound_cohort'
        else:
            need(r['status'] == 'unscored' and type(r['reason']) is str and r['reason'] in REASONS)
            # Observer can retain kind/role on a cohort exclusion. Do not promote
            # or attribute it; preserve exact provenance in the evidence digest.
            need(r['subject_ref'] is None)
            need(r['event_kind'] is None or r['event_kind'] in FEATURES or r['event_kind'] == 'ssh_invalid_user_attempt')
            need(r['subject_role'] is None or r['subject_role'] in set(ROLES.values()) | {'attempted_name_not_verified_account'})
            reason = r['reason']
        converted.append({'offset': offset, 'event_ref': r['journal_record_ref'],
                          'endpoint_ref': endpoint_ref, 'subject_ref': subject,
                          'event_time_utc': utc(t), 'event_kind': kind,
                          'status': 'candidate' if candidate else 'unscored'})
        evidence.append({'adapter_offset': offset, 'event_ref': r['journal_record_ref'],
                         'projection_sha256': fingerprint, 'query_snapshot_sha256': r['query_snapshot_sha256'],
                         'query_row': r['query_row'], 'disposition_reason': reason})
        if previous is None:
            counts['candidate' if candidate else 'unscored'] += 1
            if not candidate:
                counts['reason:' + reason] += 1
    return {'source_ref': source_ref, 'scope': scope, 'records': converted,
            'private_evidence': evidence, 'accounting': dict(counts),
            'offset_semantics': 'frozen_projection_list_position_not_live_transport_offset',
            'physical_identity_verified': False, 'account_identity_verified': False,
            'model_binding_verified': False, 'source_coverage_accepted': False,
            'model_invocations': 0, 'production_ready': False}
