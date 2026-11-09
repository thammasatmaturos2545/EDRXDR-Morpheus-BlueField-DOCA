"""Bounded, label-free DFP window adapter. No model loading, training, threshold or IO."""
from copy import deepcopy
from datetime import datetime, timezone
import math
import re

FEATURES = ('ssh_auth_success', 'ssh_auth_failure', 'pam_session_open',
            'pam_session_close', 'pam_auth_failure', 'sudo_invocation')
CONTRACT = 'linux-journal-auth-observed-counts-engineering-0'
SCHEMA = 'dfp-morpheus-window-adapter-draft-1'
FIELDS = {'schema_version', 'window_ref', 'subject_ref', 'endpoint_id', 'feature_contract',
          'window_start_utc', 'window_end_utc', 'source_mode', 'features', 'record_refs'}
MAX_ROWS = 128


def need(ok, code):
    if not ok: raise ValueError(code)


def reference(value):
    return type(value) is str and re.fullmatch(r'[a-f0-9]{64}', value) is not None


def stamp(value):
    need(type(value) is str and len(value) <= 40, 'UTC_TIME_REQUIRED')
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    need(result.tzinfo is not None and result.utcoffset().total_seconds() == 0, 'UTC_TIME_REQUIRED')
    return result.astimezone(timezone.utc)


def validate_batch(rows, expected_subject):
    need(reference(expected_subject), 'SUBJECT_PIN_REQUIRED')
    need(type(rows) is list and 1 <= len(rows) <= MAX_ROWS, 'BATCH_BOUND')
    window_ids, windows, membership = set(), set(), set()
    for row in rows:
        need(type(row) is dict and set(row) == FIELDS, 'EXACT_INPUT_SCHEMA_REQUIRED')
        need(row['schema_version'] == SCHEMA and row['feature_contract'] == CONTRACT,
             'FEATURE_CONTRACT_MISMATCH')
        need(row['endpoint_id'] == '003' and row['source_mode'] in ('synthetic', 'replay', 'shadow'),
             'SOURCE_SCOPE_MISMATCH')
        need(reference(row['window_ref']) and row['window_ref'] not in window_ids, 'DUPLICATE_WINDOW_ID')
        need(row['subject_ref'] == expected_subject, 'ACCOUNT_SPECIFIC_MODEL_MISMATCH')
        start, end = stamp(row['window_start_utc']), stamp(row['window_end_utc'])
        need(start.microsecond == 0 and int(start.timestamp()) % 300 == 0
             and (end - start).total_seconds() == 300, 'WINDOW_CONTRACT_MISMATCH')
        key = (expected_subject, start.isoformat())
        need(key not in windows, 'DUPLICATE_ENTITY_WINDOW')
        features = row['features']
        need(type(features) is dict and set(features) == set(FEATURES), 'SIX_FEATURES_REQUIRED')
        need(all(type(features[name]) is int and 0 <= features[name] <= 1000000 for name in FEATURES),
             'INTEGER_COUNT_REQUIRED')
        refs = row['record_refs']
        need(type(refs) is list and 1 <= len(refs) <= 256, 'MEMBERSHIP_BOUND')
        for value in refs:
            need(reference(value) and value not in membership, 'DUPLICATE_OR_INVALID_MEMBERSHIP')
            membership.add(value)
        window_ids.add(row['window_ref']); windows.add(key)
    return deepcopy(rows)


def score_batch(rows, expected_subject, scorer, *, score_semantics):
    """Scorer is supplied by a trusted caller, not a request. Declarations do not attest execution."""
    need(score_semantics in ('synthetic-test-value', 'reconstruction-error'), 'SCORE_SEMANTICS_REQUIRED')
    before = deepcopy(rows)
    checked = validate_batch(rows, expected_subject)
    matrix = [[float(row['features'][name]) for name in FEATURES] for row in checked]
    matrix_before = deepcopy(matrix)
    scores = scorer(matrix)
    need(matrix == matrix_before and rows == before, 'INPUT_MUTATED_BY_BACKEND')
    need(type(scores) is list and len(scores) == len(checked), 'SCORE_SHAPE_MISMATCH')
    output = []
    for row, value in zip(checked, scores):
        need(type(value) in (int, float), 'NATIVE_NUMERIC_SCORE_REQUIRED')
        try: number = float(value)
        except (ValueError, OverflowError): raise ValueError('FINITE_NONNEGATIVE_SCORE_REQUIRED') from None
        need(math.isfinite(number) and number >= 0, 'FINITE_NONNEGATIVE_SCORE_REQUIRED')
        output.append({key: deepcopy(row[key]) for key in (
            'window_ref', 'subject_ref', 'endpoint_id', 'feature_contract',
            'window_start_utc', 'window_end_utc', 'source_mode', 'record_refs')}
            | dict(score=number, score_semantics=score_semantics, threshold_selected=False,
                   coverage_accepted=False, detection_quality_accepted=False,
                   automated_response_allowed=False, verdict=None))
    return output
