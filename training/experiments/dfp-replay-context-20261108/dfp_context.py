"""Pure replay-context matching. No model, IO, alert threshold or actions."""
from datetime import datetime, timezone
import math, re

CONTRACT = 'linux-journal-auth-observed-counts-engineering-0'
FIELDS = {
    'window_ref','subject_ref','endpoint_id','feature_contract',
    'window_start_utc','window_end_utc','source_mode','record_refs',
    'score','score_semantics','threshold_selected','coverage_accepted',
    'detection_quality_accepted','automated_response_allowed','verdict',
}
HEX = re.compile(r'[a-f0-9]{64}\Z')

def need(ok, message):
    if not ok:
        raise ValueError(message)

def ref(value):
    return type(value) is str and HEX.fullmatch(value) is not None

def stamp(value):
    need(type(value) is str and len(value) <= 40, 'UTC timestamp required')
    result = datetime.fromisoformat(value.replace('Z','+00:00'))
    need(result.utcoffset() is not None
         and result.utcoffset().total_seconds() == 0, 'UTC timestamp required')
    return result.astimezone(timezone.utc)

def select_context(rows, trusted_models, query):
    """trusted_models must come from an externally verified binding, not UI input."""
    need(type(trusted_models) is dict and 1 <= len(trusted_models) <= 32,
         'Trusted model bindings required')
    need(all(ref(k) and ref(v) for k,v in trusted_models.items()),
         'Invalid model binding')
    need(type(rows) is list and len(rows) <= 128, 'Score batch bound')
    seen_ids, seen_windows, members = set(), set(), set()
    for row in rows:
        need(type(row) is dict and set(row) == FIELDS, 'Exact score schema required')
        need(row['subject_ref'] in trusted_models, 'Unknown model subject')
        need(row['endpoint_id'] == '003'
             and row['feature_contract'] == CONTRACT
             and row['source_mode'] == 'replay', 'Replay scope required')
        need(ref(row['window_ref']) and row['window_ref'] not in seen_ids,
             'Duplicate window reference')
        start, end = stamp(row['window_start_utc']), stamp(row['window_end_utc'])
        need(start.microsecond == 0 and int(start.timestamp()) % 300 == 0
             and (end-start).total_seconds() == 300, 'Window contract mismatch')
        key = (row['subject_ref'], start)
        need(key not in seen_windows, 'Duplicate account window')
        refs = row['record_refs']
        need(type(refs) is list and 1 <= len(refs) <= 256,
             'Membership bound')
        need(all(ref(r) for r in refs) and len(set(refs)) == len(refs)
             and not members.intersection(refs), 'Membership conflict')
        score = row['score']
        need(type(score) in (int,float) and math.isfinite(score) and score >= 0,
             'Finite nonnegative native score required')
        need(row['score_semantics'] == 'reconstruction-error',
             'Native score semantics required')
        need(all(row[k] is False for k in (
            'threshold_selected','coverage_accepted',
            'detection_quality_accepted','automated_response_allowed'))
             and row['verdict'] is None, 'Unsupported quality or verdict promotion')
        seen_ids.add(row['window_ref'])
        seen_windows.add(key)
        members.update(refs)

    need(type(query) is dict and set(query) ==
         {'endpoint_id','subject_ref','event_time_utc','source_mode'},
         'Exact context query required')
    need(query['endpoint_id'] == '003'
         and query['source_mode'] in ('replay','shadow','controlled-test'),
         'Query scope')
    instant = stamp(query['event_time_utc'])
    subject = query['subject_ref']
    need(subject is None or ref(subject), 'Invalid subject reference')
    base = {
        'schema_version':'dfp-replay-context-1',
        'automated_response_allowed':False,
        'threshold_selected':False,
        'detection_quality_accepted':False,
        'verdict':None,
    }
    def unavailable(reason):
        return dict(base, status='unavailable', reason=reason, context=None)
    if subject is None:
        return unavailable('subject_mapping_unavailable')
    if query['source_mode'] != 'replay':
        return unavailable('replay_cannot_establish_current_context')
    if subject not in trusted_models:
        return unavailable('subject_model_unavailable')

    # Latest fully closed 300-second slot; never use a future/in-progress window.
    closed_end = math.floor(instant.timestamp()/300)*300
    matching = [
        row for row in rows
        if row['subject_ref'] == subject
        and stamp(row['window_end_utc']).timestamp() == closed_end
    ]
    if not matching:
        return unavailable('matching_closed_window_unavailable')
    need(len(matching) == 1, 'Ambiguous context')
    row = matching[0]
    return dict(base, status='matched_replay_context', reason=None, context={
        'subject_ref':subject,
        'model_sha256':trusted_models[subject],
        'window_ref':row['window_ref'],
        'window_start_utc':row['window_start_utc'],
        'window_end_utc':row['window_end_utc'],
        'source_mode':'replay',
        'score':row['score'],
        'score_semantics':'reconstruction-error',
        'record_refs':list(row['record_refs']),
        'causal_link_established':False,
    })
