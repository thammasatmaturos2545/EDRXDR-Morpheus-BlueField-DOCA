import copy,json,unittest
from dfp_result_adapter import adapt,sha,canonical,index_then_commit
from adapter_core import FEATURES,SCHEMA,CONTRACT

class Tests(unittest.TestCase):
    def setUp(self):
        self.model=dict(subject_ref='a'*64,sha256='b'*64)
        row=dict(schema_version=SCHEMA,window_ref='c'*64,subject_ref='a'*64,endpoint_id='003',
            feature_contract=CONTRACT,window_start_utc='2026-11-08T20:45:00Z',window_end_utc='2026-11-08T20:50:00Z',
            source_mode='shadow',features={k:int(k in ('ssh_auth_success','pam_session_open')) for k in FEATURES},
            record_refs=['d'*64,'e'*64])
        self.bundle=dict(schema='dfp-single-window-shadow-input-1',run_ref='f'*64,window=row,
            records=[dict(record_ref=ref,event_time_utc='2026-11-08T20:46:00Z',event_kind=kind,subject_role=role)
                for ref,kind,role in [('d'*64,'ssh_auth_success','candidate_account'),('e'*64,'pam_session_open','session_target_account')]],
            closed_window_observed_not_coverage_accepted=True,captured_at_utc='2026-11-08T20:50:05Z',
            boot_unchanged=True,binding_sha256='1'*64,model_sha256='b'*64,source_coverage_accepted=False)
        score={k:copy.deepcopy(v) for k,v in row.items() if k not in ('schema_version','features')}
        score.update(score=2.5,score_semantics='reconstruction-error',verdict=None,
            **{k:False for k in ('threshold_selected','coverage_accepted','detection_quality_accepted','automated_response_allowed')})
        self.result=dict(schema='dfp-single-window-shadow-scores-private-1',run_ref='f'*64,input_sha256='',
            binding_sha256='1'*64,model_sha256='b'*64,scored_at_utc='2026-11-08T20:50:13Z',score=score,
            actual_morpheus_pipeline_executed=True,real_saved_model_loaded=True,
            counters={k:1 for k in ('source_batches','validated_batches','scored_batches','sink_batches')},
            direct_vs_pipeline_absolute_delta=0.,model_inference_calls=2,
            **{k:False for k in ('semantic_account_mapping_accepted','physical_endpoint_identity_verified',
            'writer_process_attribution_verified','source_coverage_accepted','threshold_selected',
            'detection_quality_accepted','automated_response_allowed','training_performed','gpu_requested','bert_replaced','live_deployed')})
    def event(self,received='2026-11-09T00:00:00Z'):
        a=canonical(self.bundle);self.result['input_sha256']=sha(a);b=canonical(self.result)
        return adapt(a,b,expected_input_sha=sha(a),expected_result_sha=sha(b),expected_binding_sha='1'*64,
            model=self.model,received_at_utc=received)
    def test_historical_remains_historical_native_loss(self):
        before=copy.deepcopy(self.bundle)
        event=self.event()
        self.assertEqual(event['document']['delivery_class'],'historical-shadow')
        self.assertEqual(event['document']['observation']['score'],2.5)
        self.assertNotIn('event_uid',event['document'])
        self.assertEqual(self.bundle,before)
    def test_fresh_and_retry_identity(self):
        first=self.event('2026-11-08T20:50:14Z');second=self.event()
        self.assertEqual(first['document']['delivery_class'],'fresh-shadow')
        self.assertEqual(first['document_id'],second['document_id'])
    def test_model_and_membership_mismatch(self):
        self.model['subject_ref']='9'*64
        with self.assertRaises(ValueError):self.event()
        self.setUp();self.result['score']['record_refs']=['9'*64]
        with self.assertRaises(ValueError):self.event()
    def test_extra_raw_field_rejected(self):
        self.result['full_log']='PRIVATE'
        with self.assertRaises(ValueError):self.event()
    def test_quality_probability_and_replay_rejected(self):
        for target,key,value in [('score','score_semantics','probability'),('score','coverage_accepted',True),
            ('score','score',True),('result','live_deployed',True),('window','source_mode','replay')]:
            with self.subTest(key=key):
                self.setUp();obj=self.result['score'] if target=='score' else self.bundle['window'] if target=='window' else self.result
                obj[key]=value
                with self.assertRaises(ValueError):self.event()
    def test_timestamp_parity_and_counters(self):
        for change in ({'scored_at_utc':'2026-11-08T20:49:59Z'},{'direct_vs_pipeline_absolute_delta':1.},
                       {'counters':{'source_batches':1}}):
            with self.subTest(change=change):
                self.setUp();self.result.update(change)
                with self.assertRaises(ValueError):self.event()
    def test_zero_and_large_loss_unchanged(self):
        for value in (0.,200.):
            self.result['score']['score']=value
            self.assertEqual(self.event()['document']['observation']['score'],value)
    def test_hash_and_duplicate_json(self):
        from dfp_result_adapter import parse
        with self.assertRaises(ValueError):parse(b'{"x":1,"x":2}')
        a=canonical(self.bundle);b=canonical(self.result)
        with self.assertRaises(ValueError):adapt(a,b,expected_input_sha='0'*64,expected_result_sha=sha(b),
            expected_binding_sha='1'*64,model=self.model,received_at_utc='2026-11-09T00:00:00Z')
    def test_ack_before_commit(self):
        event=self.event();calls=[]
        def write(doc_id,doc):calls.append('write');return dict(document_id=doc_id,acknowledged=True)
        index_then_commit(event,write,lambda:calls.append('commit'))
        self.assertEqual(calls,['write','commit'])
    def test_failed_wrong_or_uncertain_ack_never_commits(self):
        event=self.event()
        for ack in (None,{},dict(document_id='0'*64,acknowledged=True),dict(document_id=event['document_id'],acknowledged=False)):
            calls=[]
            with self.assertRaises(ValueError):index_then_commit(event,lambda *a:ack,lambda:calls.append('commit'))
            self.assertEqual(calls,[])

if __name__=='__main__':unittest.main(verbosity=2)
