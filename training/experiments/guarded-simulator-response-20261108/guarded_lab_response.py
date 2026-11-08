"""Bridge to an already-enrolled BoundChild. No PID lookup or child creation.
Use only from the owning lab controller, with an operator-prearmed grant.
"""
import copy
from lab_response_gate import authorize

class GuardedResponse:
    def __init__(self, bound, grant, clock, stop_requested):
        self.bound = bound
        self.grant = copy.deepcopy(grant)
        self.clock = clock
        self.stop_requested = stop_requested
        self.attempted = False

    def respond(self, event, audit):
        event = copy.deepcopy(event)
        def check():
            return authorize(self.grant, event, now=self.clock(),
                identity_matches=self.bound.matches(),
                stop_requested=self.stop_requested(), attempted=False)
        if self.attempted:
            raise ValueError('RESPONSE_ALREADY_ATTEMPTED')
        binding = check()
        # Consume before any audit or signal attempt. Uncertain outcomes cannot retry.
        self.attempted = True
        def abort():
            try:
                check()
                return False
            except Exception:
                return True
        def bound_audit(kind, **details):
            audit(kind, authorization_binding=dict(binding), **details)
        return self.bound.stop_once(bound_audit, 'rule_response',
            binding['evidence_ref'], abort_requested=abort)
