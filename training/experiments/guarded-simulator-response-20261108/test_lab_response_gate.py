import copy
import unittest
from lab_response_gate import authorize

class Tests(unittest.TestCase):
    def setUp(self):
        self.g = dict(contract='enrolled-simulator-response-grant-1', run_ref='a'*64,
            child_ref='b'*64, rule_sha256='c'*64, issued_at=10., expires_at=22.,
            scope='controller-created-child-only', action='SIGTERM', operator_prearmed=True)
        self.e = dict(run_ref='a'*64, child_ref='b'*64, rule_sha256='c'*64,
            evidence_ref='d'*64, observed_at=11., source_mode='controlled-test', rule_matched=True)
        self.k = dict(now=11.1, identity_matches=True, stop_requested=False, attempted=False)
    def call(self):
        return authorize(self.g, self.e, **self.k)
    def test_valid_returns_binding_without_mutation(self):
        old=copy.deepcopy((self.g,self.e,self.k))
        self.assertEqual(self.call()['evidence_ref'], 'd'*64)
        self.assertEqual(old, (self.g,self.e,self.k))
    def test_each_runtime_gate(self):
        for name,value in [('identity_matches',False),('stop_requested',True),('attempted',True)]:
            with self.subTest(name=name):
                args={**self.k,name:value}
                with self.assertRaises(ValueError): authorize(self.g,self.e,**args)
    def test_cross_run_child_rule_and_replay_rejected(self):
        for name,value in [('run_ref','e'*64),('child_ref','e'*64),('rule_sha256','e'*64),
                           ('source_mode','replay'),('rule_matched',False)]:
            with self.subTest(name=name):
                with self.assertRaises(ValueError): authorize(self.g,{**self.e,name:value},**self.k)
    def test_old_future_expired_and_nonfinite(self):
        for now in (10.9,11.51,22.1,float('nan'),float('inf'),True):
            with self.subTest(now=now):
                with self.assertRaises(ValueError): authorize(self.g,self.e,**{**self.k,'now':now})
    def test_long_lease_and_postapproval_rejected(self):
        for changes in ({'expires_at':23.}, {'issued_at':11.05}, {'operator_prearmed':False},
                        {'action':'SIGKILL'}, {'scope':'arbitrary-pid'}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError): authorize({**self.g,**changes},self.e,**self.k)
    def test_browser_decision_and_extra_fields_not_grants(self):
        with self.assertRaises(ValueError): authorize({'decision':'investigate'},self.e,**self.k)
        with self.assertRaises(ValueError): authorize({**self.g,'pid':123},self.e,**self.k)
        with self.assertRaises(ValueError): authorize(self.g,{**self.e,'pid':123},**self.k)

if __name__ == '__main__': unittest.main(verbosity=2)
