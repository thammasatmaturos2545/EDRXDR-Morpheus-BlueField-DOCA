"""Lab engineering rule, not a validated ransomware classifier. No IO or actions."""
import hashlib
import json
import math
import re
from pathlib import PurePosixPath

RULE_ID = 'lab-closewrite-extension-burst-1'
WINDOW_SECONDS = 4.0
MIN_DISTINCT_FILES = 6

def need(ok, code):
    if not ok:
        raise ValueError(code)

def basename(name):
    return (type(name) is str and 1 <= len(name) <= 160 and '\x00' not in name
            and '/' not in name and '\\' not in name and name not in ('.', '..'))

class Rule:
    def __init__(self, enrolled_names):
        need(type(enrolled_names) is set and len(enrolled_names) == 12
             and all(basename(name) for name in enrolled_names), 'EXACT_LAB_FILE_SET_REQUIRED')
        self.names = set(enrolled_names)
        self.writes = {}
        self.moves = {}
        self.hits = {}
        self.last = None
        self.emitted = False
        self.events = 0

    def feed(self, kind, name, cookie, when):
        need(kind in ('close_write', 'move_from', 'move_to'), 'UNKNOWN_EVENT_KIND')
        need(basename(name) and type(cookie) is int and 0 <= cookie <= 2**32 - 1, 'INVALID_EVENT_COORDINATES')
        need(type(when) in (int, float) and math.isfinite(when) and when >= 0,
             'INVALID_OBSERVED_TIME')
        need(self.last is None or when >= self.last, 'EVENT_TIME_REGRESSION')
        self.last = when
        self.events += 1
        need(self.events <= 512, 'LAB_EVENT_BUDGET_EXCEEDED')
        self.writes = {key: value for key, value in self.writes.items() if when - value <= WINDOW_SECONDS}
        self.moves = {key: value for key, value in self.moves.items() if when - value[1] <= WINDOW_SECONDS}
        self.hits = {key: value for key, value in self.hits.items() if when - value <= WINDOW_SECONDS}
        if kind == 'close_write' and name in self.names:
            self.writes[name] = when
        elif kind == 'move_from' and name in self.names:
            need(cookie != 0 and cookie not in self.moves, 'DUPLICATE_OR_MISSING_RENAME_COOKIE')
            self.moves[cookie] = (name, when)
        elif kind == 'move_to' and cookie in self.moves:
            original, started = self.moves.pop(cookie)
            changed_extension = PurePosixPath(original).suffix != PurePosixPath(name).suffix
            if (name != original and changed_extension and original in self.writes
                    and self.writes[original] <= started <= when):
                self.hits[original] = when
        if len(self.hits) < MIN_DISTINCT_FILES or self.emitted:
            return None
        self.emitted = True
        evidence = {'rule_id': RULE_ID, 'matched_files': sorted(self.hits),
                    'observed_processing_times': {name: self.hits[name] for name in sorted(self.hits)},
                    'processing_window_seconds': WINDOW_SECONDS, 'distinct_file_threshold': MIN_DISTINCT_FILES}
        return {'rule_id': RULE_ID, 'matched_distinct_files': len(self.hits),
                'evidence_sha256': hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest(),
                'scope': 'enrolled-simulator-only', 'general_detection_quality_accepted': False}

def may_respond(decision, identity_matches, switch_off, already_responded, fresh):
    """All booleans come from the local controller, never a browser/event payload."""
    need(type(decision) is dict and set(decision) == {'rule_id', 'matched_distinct_files',
         'evidence_sha256', 'scope', 'general_detection_quality_accepted'}, 'DECISION_SCHEMA')
    need(all(type(x) is bool for x in (identity_matches, switch_off, already_responded, fresh)), 'LOCAL_GATES_REQUIRED')
    need(decision['rule_id'] == RULE_ID and decision['scope'] == 'enrolled-simulator-only'
         and decision['general_detection_quality_accepted'] is False
         and type(decision['matched_distinct_files']) is int
         and MIN_DISTINCT_FILES <= decision['matched_distinct_files'] <= 12
         and type(decision['evidence_sha256']) is str
         and re.fullmatch('[a-f0-9]{64}', decision['evidence_sha256']), 'DECISION_SCOPE')
    return identity_matches and not switch_off and not already_responded and fresh
