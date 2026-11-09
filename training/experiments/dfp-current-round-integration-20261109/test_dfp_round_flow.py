import unittest
from dfp_round_flow import run_flow
class Tests(unittest.TestCase):
    def setUp(self):
        self.report=dict(status='SINGLE_LOGIN_CASE_RECORDED_PENDING_SOURCE_ACTION_REVIEW',failure_code=None,
            completed_cases=1,owner_activity_confirmed_cases=1,scored_windows=1,maximum_cases=1,maximum_inference_calls=2,
            **{k:False for k in ('new_training','threshold_selected','attack_labels_created','coverage_or_quality_accepted',
            'bert_replaced','automated_response','final_holdout_opened')})
        self.calls=[]
    def build(self,report):self.calls.append('build');return {'document':{'delivery_class':'fresh-shadow'}}
    def deliver(self,event):
        self.calls.append('deliver');return dict(status='DFP_ONE_RECORD_KAFKA_SINK_COMMIT_PASS',produced_records=1,consumed_records=1,delivery_class='fresh-shadow')
    def test_success_order(self):
        run_flow(lambda:self.report,self.build,self.deliver);self.assertEqual(self.calls,['build','deliver'])
    def test_incomplete_empty_or_unconfirmed_never_builds_or_sends(self):
        for changes in ({'status':'CONTROLLED_SESSION_INCOMPLETE_NO_AUTOMATIC_RETRY'},
            {'failure_code':'OWNER_STOP'},{'scored_windows':0},{'owner_activity_confirmed_cases':0},
            {'completed_cases':2},{'maximum_inference_calls':3},{'final_holdout_opened':True}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):run_flow(lambda:{**self.report,**changes},self.build,self.deliver)
                self.assertEqual(self.calls,[])
    def test_stale_historical_never_sends(self):
        with self.assertRaises(ValueError):run_flow(lambda:self.report,lambda r:{'document':{'delivery_class':'historical-shadow'}},self.deliver)
        self.assertEqual(self.calls,[])
    def test_validation_failure_never_sends(self):
        def broken(r):raise ValueError('synthetic binding mismatch')
        with self.assertRaises(ValueError):run_flow(lambda:self.report,broken,self.deliver)
        self.assertEqual(self.calls,[])
    def test_transport_failure_no_automatic_retry(self):
        calls=[]
        def broken(e):calls.append('attempt');raise TimeoutError()
        with self.assertRaises(TimeoutError):run_flow(lambda:self.report,self.build,broken)
        self.assertEqual(calls,['attempt'])
    def test_unverified_transport_result_rejected(self):
        with self.assertRaises(ValueError):run_flow(lambda:self.report,self.build,lambda e:{'status':'unknown'})
if __name__=='__main__':unittest.main(verbosity=2)
