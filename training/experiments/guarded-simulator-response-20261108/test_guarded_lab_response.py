import unittest
from guarded_lab_response import GuardedResponse

class FakeChild:
    def __init__(self):
        self.identity=True; self.calls=0; self.signals=0
    def matches(self): return self.identity
    def stop_once(self,audit,purpose,decision_ref,abort_requested):
        self.calls+=1
        assert purpose=='rule_response'
        audit('signal_intent',decision_ref=decision_ref)
        if abort_requested(): raise ValueError('PRE_SIGNAL_GATE_CHANGED')
        self.signals+=1
        audit('signal_postcondition',return_code=-15)
        return -15

class Tests(unittest.TestCase):
    def setUp(self):
        self.now=11.1; self.stop=False; self.child=FakeChild(); self.logs=[]
        self.grant=dict(contract='enrolled-simulator-response-grant-1',run_ref='a'*64,
            child_ref='b'*64,rule_sha256='c'*64,issued_at=10.,expires_at=22.,
            scope='controller-created-child-only',action='SIGTERM',operator_prearmed=True)
        self.event=dict(run_ref='a'*64,child_ref='b'*64,rule_sha256='c'*64,
            evidence_ref='d'*64,observed_at=11.,source_mode='controlled-test',rule_matched=True)
        self.bridge=GuardedResponse(self.child,self.grant,lambda:self.now,lambda:self.stop)
    def audit(self,kind,**details): self.logs.append((kind,details))
    def test_valid_binds_audit_and_consumes(self):
        self.assertEqual(self.bridge.respond(self.event,self.audit),-15)
        self.assertEqual(self.child.signals,1)
        self.assertEqual(self.logs[0][1]['authorization_binding']['run_ref'],'a'*64)
        with self.assertRaises(ValueError): self.bridge.respond(self.event,self.audit)
        self.assertEqual(self.child.signals,1)
    def test_change_after_intent_holds_signal(self):
        for change in ('expiry','stop','identity'):
            with self.subTest(change=change):
                self.setUp()
                def audit(kind,**details):
                    if change=='expiry': self.now=22.1
                    if change=='stop': self.stop=True
                    if change=='identity': self.child.identity=False
                with self.assertRaises(ValueError): self.bridge.respond(self.event,audit)
                self.assertEqual(self.child.signals,0)
                self.assertTrue(self.bridge.attempted)
    def test_audit_failure_no_signal_no_retry(self):
        def broken(*a,**k): raise OSError('synthetic audit failure')
        with self.assertRaises(OSError): self.bridge.respond(self.event,broken)
        with self.assertRaises(ValueError): self.bridge.respond(self.event,self.audit)
        self.assertEqual(self.child.signals,0)
        self.assertEqual(self.child.calls,1)
    def test_wrong_binding_never_calls_child(self):
        for key in ('run_ref','child_ref','rule_sha256'):
            with self.subTest(key=key):
                with self.assertRaises(ValueError): self.bridge.respond({**self.event,key:'f'*64},self.audit)
        self.assertEqual(self.child.calls,0)
        self.assertFalse(self.bridge.attempted)
    def test_grant_copy_cannot_extend_lease(self):
        self.grant['expires_at']=999.
        self.now=22.1
        with self.assertRaises(ValueError): self.bridge.respond(self.event,self.audit)
        self.assertEqual(self.child.calls,0)

if __name__=='__main__': unittest.main(verbosity=2)
