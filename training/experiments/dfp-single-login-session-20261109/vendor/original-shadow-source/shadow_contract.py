"""One prospective journal interval; pure parsing, no IO, labels or response."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import json
from adapter_core import FEATURES, SCHEMA, CONTRACT, need, reference, validate_batch, stamp
from journal_adapter import project, route
from inspect_account_binding import canonical, derive_reference

PROGRAMS = ('sshd', 'sshd-session', 'sudo', 'su', 'login')
NS = 'agent003-private-candidate-source-not-physical-identity'
ACCOUNT_NS = 'linux-account-namespace-unverified'
MAX_RECORDS = 512
MAX_RAW_BYTES = 16 * 1024 * 1024


def schedule(now):
    need(now.utcoffset() == timedelta(0), 'UTC_SCHEDULE_REQUIRED')
    # At least ten seconds to publish the start time before the interval opens.
    left = datetime.fromtimestamp((int(now.timestamp() + 10) // 300 + 1) * 300, timezone.utc)
    return left, left + timedelta(seconds=300)


def journal_command(start, end, boot, *, metadata_only=False):
    import re
    need(re.fullmatch('[a-f0-9]{32}', boot) is not None, 'BOOT_REFERENCE')
    need(end > start and (end-start).total_seconds() <= 300, 'JOURNAL_INTERVAL_BOUND')
    fields = '__REALTIME_TIMESTAMP,_BOOT_ID' if metadata_only else (
        'MESSAGE,__CURSOR,__REALTIME_TIMESTAMP,_BOOT_ID,_COMM,SYSLOG_IDENTIFIER,_SYSTEMD_UNIT')
    args = ['sudo', '-n', 'journalctl', '--system', '--no-pager', '--quiet', '--boot=' + boot,
            '--since', start.strftime('%Y-%m-%d %H:%M:%S.%f UTC'), '--until',
            (end-timedelta(microseconds=1)).strftime('%Y-%m-%d %H:%M:%S.%f UTC'),
            '--output=json', '--output-fields=' + fields,
            '--lines=' + ('1' if metadata_only else str(MAX_RECORDS+1))]
    if not metadata_only:
        terms = [field+'='+p for field in ('_COMM', 'SYSLOG_IDENTIFIER') for p in PROGRAMS]
        for i, term in enumerate(terms):
            if i:
                args.append('+')
            args.append(term)
    return args


def pairs(items):
    out = {}
    for key, value in items:
        need(key not in out, 'DUPLICATE_JOURNAL_FIELD')
        out[key] = value
    return out


def mac(key, *values):
    return hmac.new(key, canonical(values), hashlib.sha256).hexdigest()


def project_window(raw, key, principal, boot, start, end, run_ref):
    """Raw journal text exists in memory only. Persist solely the current account's refs/counts."""
    need(type(raw) is bytes and len(raw) <= MAX_RAW_BYTES, 'JOURNAL_BYTE_CAP')
    need(reference(run_ref), 'ROUND_REFERENCE')
    lines = raw.splitlines()
    need(len(lines) <= MAX_RECORDS, 'JOURNAL_RECORD_CAP_NO_TRUNCATION_ALLOWED')
    need((end-start).total_seconds() == 300 and int(start.timestamp()) % 300 == 0
         and start.microsecond == 0, 'ONE_CLOSED_ALIGNED_WINDOW')
    subject = derive_reference(key, principal)
    features = {name: 0 for name in FEATURES}
    refs, selected, seen = [], [], {}
    excluded, repeated = 0, 0
    for line in lines:
        need(len(line) <= 262144, 'JOURNAL_LINE_CAP')
        record = json.loads(line, object_pairs_hook=pairs)
        need(type(record) is dict, 'JOURNAL_OBJECT_REQUIRED')
        cursor, row_boot, timestamp = (record.get(k) for k in
                                     ('__CURSOR', '_BOOT_ID', '__REALTIME_TIMESTAMP'))
        need(type(cursor) is str and 0 < len(cursor) <= 2048
             and all(32 <= ord(c) < 127 for c in cursor), 'JOURNAL_CURSOR_REQUIRED')
        need(row_boot == boot, 'JOURNAL_BOOT_MISMATCH')
        need(type(timestamp) is str and timestamp.isdecimal() and len(timestamp) <= 20,
             'JOURNAL_TIMESTAMP_REQUIRED')
        when = datetime.fromtimestamp(int(timestamp)/1000000, timezone.utc)
        need(start <= when < end, 'JOURNAL_TIMESTAMP_OUTSIDE_WINDOW')
        identity = mac(key, 'bounded-journal-auth-observation-0', 'journal_record', boot, cursor)
        fingerprint = mac(key, 'bounded-journal-auth-observation-0', 'payload', record)
        if identity in seen:
            need(seen[identity] == fingerprint, 'CONFLICTING_JOURNAL_DELIVERY')
            repeated += 1
            continue
        seen[identity] = fingerprint
        programs = {record.get(k) for k in ('_COMM', 'SYSLOG_IDENTIFIER')
                    if type(record.get(k)) is str and record[k] in PROGRAMS}
        decision = route(project(record.get('MESSAGE'), next(iter(programs)) if len(programs) == 1 else None))
        if (decision['status'] != 'candidate_mapping_only_not_scored'
                or decision['profile_scope'] != 'account_candidate_not_approved'
                or decision['event_kind'] not in FEATURES):
            excluded += 1
            continue
        projection = project(record.get('MESSAGE'), next(iter(programs)))
        # Match the original pinned journal_core.normalize IP-validation behavior.
        if 'srcip' in projection['data']:
            try:
                ipaddress.ip_address(projection['data']['srcip'])
            except ValueError:
                excluded += 1
                continue
        account = projection['data'][decision['subject_field']]
        if derive_reference(key, account) != subject:
            excluded += 1
            continue
        features[decision['event_kind']] += 1
        refs.append(identity)
        selected.append({'record_ref': identity, 'event_time_utc': when.isoformat(),
                         'event_kind': decision['event_kind'], 'subject_role': decision['subject_role']})
    # No synthetic zeros, no clipping at a publisher membership limit.
    need(len(refs) <= 256, 'MEMBERSHIP_CAP_NO_TRUNCATION_ALLOWED')
    window = None
    if refs:
        window = dict(schema_version=SCHEMA, window_ref=mac(key, 'dfp-single-window-shadow-1',
            run_ref, subject, start.isoformat()), subject_ref=subject, endpoint_id='003',
            feature_contract=CONTRACT, window_start_utc=start.isoformat(), window_end_utc=end.isoformat(),
            source_mode='shadow', features=features, record_refs=refs)
        validate_batch([window], subject)
    return {'window': window, 'records': selected, 'journal_records_returned': len(lines),
            'unique_journal_records': len(seen), 'excluded_records': excluded,
            'repeated_delivery_records': repeated, 'included_records': len(refs),
            'synthesized_empty_windows': 0}


def validate_input(bundle, model, now):
    need(type(bundle) is dict and set(bundle) == {'schema', 'run_ref', 'window', 'records',
         'closed_window_observed_not_coverage_accepted', 'captured_at_utc', 'boot_unchanged',
         'binding_sha256', 'model_sha256', 'source_coverage_accepted'}, 'INPUT_EXACT_SCHEMA')
    need(bundle['schema'] == 'dfp-single-window-shadow-input-1'
         and bundle['source_coverage_accepted'] is False
         and bundle['closed_window_observed_not_coverage_accepted'] is True
         and bundle['boot_unchanged'] is True
         and bundle['model_sha256'] == model['sha256'], 'INPUT_SCOPE')
    need(all(reference(bundle[k]) for k in ('run_ref','binding_sha256','model_sha256')), 'INPUT_REFERENCE_SHAPE')
    row = validate_batch([bundle['window']], model['subject_ref'])[0]
    need(row['source_mode'] == 'shadow', 'REPLAY_CANNOT_BECOME_SHADOW')
    left, right = stamp(row['window_start_utc']), stamp(row['window_end_utc'])
    captured = stamp(bundle['captured_at_utc'])
    need(right <= captured <= now and 0 <= (now-right).total_seconds() <= 240,
         'UNFINISHED_FUTURE_OR_STALE_WINDOW')
    need(type(bundle['records']) is list and len(bundle['records']) == len(row['record_refs']),
         'RECORD_MEMBERSHIP_COUNT')
    counts, refs = {f: 0 for f in FEATURES}, []
    for record in bundle['records']:
        need(type(record) is dict and set(record) == {'record_ref','event_time_utc','event_kind','subject_role'},
             'PRIVATE_RECORD_EXACT_SCHEMA')
        need(left <= stamp(record['event_time_utc']) < right and record['event_kind'] in FEATURES,
             'RECORD_TIME_OR_FEATURE')
        role = ('initiating_account' if record['event_kind'] == 'sudo_invocation' else
                'session_target_account' if record['event_kind'] in ('pam_session_open','pam_session_close')
                else 'candidate_account')
        need(record['subject_role'] == role, 'RECORD_SUBJECT_ROLE')
        counts[record['event_kind']] += 1
        refs.append(record['record_ref'])
    need(refs == row['record_refs'] and counts == row['features'], 'RECORD_COUNTS_OR_MEMBERSHIP_CHANGED')
    return row


def verify_score(score, row):
    import math
    fields = set(row) - {'schema_version', 'features'}
    need(type(score) is dict and set(score) == fields | {'score','score_semantics',
         'threshold_selected','coverage_accepted','detection_quality_accepted','automated_response_allowed','verdict'},
         'SCORE_EXACT_SCHEMA')
    need(all(score[k] == row[k] for k in fields), 'SCORE_INPUT_IDENTITY')
    need(type(score['score']) in (int,float) and math.isfinite(score['score']) and score['score'] >= 0,
         'SCORE_NATIVE_FINITE_VALUE')
    need(score['score_semantics'] == 'reconstruction-error' and score['verdict'] is None
         and all(score[k] is False for k in ('threshold_selected','coverage_accepted',
             'detection_quality_accepted','automated_response_allowed')), 'SCORE_NO_PROMOTION')
    return score


def verify_result(result, bundle, model, expected_input_sha, expected_binding_sha, now):
    """Reconcile a private worker result against independent caller pins and frozen input."""
    import math
    expected = {'schema','run_ref','input_sha256','binding_sha256','model_sha256','scored_at_utc',
        'score','actual_morpheus_pipeline_executed','real_saved_model_loaded','counters',
        'direct_vs_pipeline_absolute_delta','model_inference_calls','semantic_account_mapping_accepted',
        'physical_endpoint_identity_verified','writer_process_attribution_verified','source_coverage_accepted',
        'threshold_selected','detection_quality_accepted','automated_response_allowed','training_performed',
        'gpu_requested','bert_replaced','live_deployed'}
    need(type(result) is dict and set(result) == expected
         and result['schema'] == 'dfp-single-window-shadow-scores-private-1', 'PRIVATE_RESULT_EXACT_SCHEMA')
    row = validate_input(bundle, model, now)
    verify_score(result['score'], row)
    need(result['input_sha256'] == expected_input_sha
         and result['binding_sha256'] == expected_binding_sha == bundle['binding_sha256']
         and result['model_sha256'] == model['sha256']
         and result['run_ref'] == bundle['run_ref']
         and result['actual_morpheus_pipeline_executed'] is True
         and result['real_saved_model_loaded'] is True
         and type(result['model_inference_calls']) is int and result['model_inference_calls'] == 2
         and type(result['counters']) is dict and result['counters'] == {
             k:1 for k in ('source_batches','validated_batches','scored_batches','sink_batches')}
         and all(type(v) is int for v in result['counters'].values())
         and all(result[k] is False for k in ('source_coverage_accepted','threshold_selected',
             'detection_quality_accepted','automated_response_allowed','bert_replaced','live_deployed',
             'semantic_account_mapping_accepted','physical_endpoint_identity_verified',
             'writer_process_attribution_verified','training_performed','gpu_requested')), 'PRIVATE_RESULT_SCOPE')
    delta = result['direct_vs_pipeline_absolute_delta']
    need(type(delta) in (int,float) and math.isfinite(delta) and 0 <= delta <= 1e-8+1e-6*result['score']['score'],
         'PRIVATE_RESULT_PARITY_DELTA')
    scored = stamp(result['scored_at_utc'])
    right = stamp(row['window_end_utc'])
    need(stamp(bundle['captured_at_utc']) <= scored <= now
         and 0 <= (scored-right).total_seconds() <= 240, 'PRIVATE_RESULT_TIMESTAMP')
    return scored
