"""Offline lab authorization gate. No process, filesystem, network or review-store IO.
Inputs must come from the owning controller; browser reviewer intent is not a grant.
"""
import math
import re

HEX = re.compile(r'[0-9a-f]{64}\Z')

def authorize(grant, event, *, now, identity_matches, stop_requested, attempted):
    """Validate a controller-owned grant; return a binding, never execute an action."""
    def need(ok):
        if not ok:
            raise ValueError('LAB_RESPONSE_NOT_AUTHORIZED')
    def number(x):
        return type(x) in (int, float) and math.isfinite(x)
    need(type(grant) is dict and set(grant) == {
        'contract', 'run_ref', 'child_ref', 'rule_sha256', 'issued_at', 'expires_at',
        'scope', 'action', 'operator_prearmed'})
    need(type(event) is dict and set(event) == {
        'run_ref', 'child_ref', 'rule_sha256', 'evidence_ref', 'observed_at',
        'source_mode', 'rule_matched'})
    need(grant['contract'] == 'enrolled-simulator-response-grant-1')
    need(grant['scope'] == 'controller-created-child-only')
    need(grant['action'] == 'SIGTERM' and grant['operator_prearmed'] is True)
    need(event['source_mode'] == 'controlled-test' and event['rule_matched'] is True)
    for name in ('run_ref', 'child_ref', 'rule_sha256'):
        need(type(grant[name]) is str and HEX.fullmatch(grant[name]))
        need(event[name] == grant[name])
    need(type(event['evidence_ref']) is str and HEX.fullmatch(event['evidence_ref']))
    issued, expires, observed = grant['issued_at'], grant['expires_at'], event['observed_at']
    need(all(number(x) for x in (issued, expires, observed, now)))
    need(0 < expires-issued <= 12 and issued <= observed <= now <= expires)
    need(now-observed <= 0.5)
    need(identity_matches is True and stop_requested is False and attempted is False)
    return {'run_ref': grant['run_ref'], 'child_ref': grant['child_ref'],
            'evidence_ref': event['evidence_ref'], 'action': 'SIGTERM'}
