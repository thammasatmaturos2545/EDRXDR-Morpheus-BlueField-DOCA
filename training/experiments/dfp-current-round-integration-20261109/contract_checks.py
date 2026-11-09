"""Pure validators extracted verbatim from pinned public source; no model imports."""
from adapter_core import need, reference, validate_batch, stamp, FEATURES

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
