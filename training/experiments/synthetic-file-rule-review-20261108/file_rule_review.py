"""Synthetic integration candidate. No IO, process actions or live publication."""
import hashlib
import json
import math
import re
from pathlib import Path
import decision_review as review
import endpoint_lab_rule_20261106 as detector

RULE_SHA = '52baf5c3dac644b038246deb5041f1c1d773d47595f616c0b44559d75d273fc6'
IDENTITY = 'lab-file-event-sequence-1'

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(value):
    return hashlib.sha256(review.canonical(value).encode()).hexdigest()

def build_synthetic_catalog(run_ref, names, events, detected_at):
    """Replay supplied synthetic events through the actual engineering rule."""
    require(hashlib.sha256(Path(detector.__file__).read_bytes()).hexdigest()
            == RULE_SHA, 'Rule source differs')
    require(type(run_ref) is str and re.fullmatch('[a-f0-9]{64}', run_ref),
            'Invalid run reference')
    review.timestamp(detected_at)
    require(type(events) is list and len(events) <= 256,
            'Event membership exceeds bound; never truncate')
    rule = detector.Rule(names)
    refs, match = [], None
    for index, event in enumerate(events):
        require(type(event) is dict and set(event) ==
                {'kind', 'name', 'cookie', 'when'}, 'Unexpected event fields')
        require(type(event['when']) in (int, float)
                and math.isfinite(event['when']) and event['when'] >= 0,
                'Invalid processing time')
        refs.append(digest({
            'identity_contract': IDENTITY,
            'run_ref': run_ref, 'sequence': index, 'event': event
        }))
        decision = rule.feed(event['kind'], event['name'],
                             event['cookie'], event['when'])
        if decision is not None:
            require(index == len(events)-1,
                    'Input must end at first rule match; preserve later events separately')
            match = decision

    catalog = {
        'schema_version': 'nexus-human-review-v2',
        'generated_at': detected_at,
        'automated_response_allowed': False,
        'items': [],
    }
    artifact = {
        'schema_version': 'synthetic-file-rule-membership-1',
        'run_ref': run_ref,
        'rule_source_sha256': RULE_SHA,
        'identity_contract': IDENTITY,
        'processing_window_seconds': detector.WINDOW_SECONDS,
        'record_refs': refs,
        'rule_match': match,
        'synthetic_only': True,
    }
    artifact_sha = digest(artifact)
    if match is not None:
        catalog['items'].append({
            'alert_id': digest({
                'contract': 'synthetic-file-rule-review-1',
                'run_ref': run_ref, 'rule_id': detector.RULE_ID,
                'match_record_ref': refs[-1],
            }),
            'endpoint_id': '003',
            'pipeline': 'endpoint-file-behavior',
            'source_mode': 'controlled-test',
            # Receipt time supplied by the synthetic fixture, not a UTC window.
            'event_time': detected_at,
            'detected_at': detected_at,
            'detector_id': detector.RULE_ID,
            'detector_version': 'engineering-1',
            'feature_contract': 'lab-file-processing-events-1',
            'coverage_status': 'unknown',
            'validation_status': 'experimental',
            'score': match['matched_distinct_files'],
            'score_semantics': 'rule-count',
            'findings': [
                'SYNTHETIC FIXTURE: not observed endpoint evidence.',
                'Close-write plus extension-changing rename matched at least six enrolled files within four processing-time seconds.',
            ],
            'limitations': [
                'No ransomware classification or accepted detection quality.',
                'Inotify does not establish the writer process.',
                'Displayed UTC is synthetic receipt time, not a UTC-aligned detection window.',
                'No DFP inference, process response or live publication was performed.',
            ],
            'evidence_refs': [
                {'record_ref': ref, 'identity_contract': IDENTITY,
                 'sha256': artifact_sha} for ref in refs
            ],
            'recommendation': {
                'action': 'investigate',
                'reason': 'Inspect synthetic integration evidence only; no containment authorization.',
            },
        })
    review.validate_catalog(catalog)
    require(len(review.canonical(catalog).encode()) <= review.MAX_CATALOG,
            'Catalog byte bound')
    return catalog, artifact
