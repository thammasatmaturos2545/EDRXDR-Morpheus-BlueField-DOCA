import copy
import unittest
from unittest.mock import patch
from frozen_cpu_contract import validate_plan, validate_scores, validate_report
from stream_core import FEATURES, CONTRACT, digest, utc
from run_frozen_cpu import container, PURPOSE
from binding_readiness import IMAGE


def fixture():
    windows=[];ref=1
    for i in range(62):
        count=4 if i<33 else 3
        subject=('b' if i<52 else 'c')*64
        t=1794268800+300*i
        row=dict(schema_version='dfp-stream-window-candidate-1',feature_contract=CONTRACT,
            source_ref='a'*64,endpoint_ref='f'*64,subject_ref=subject,
            window_start_utc=utc(t),window_end_utc=utc(t+300),feature_order=list(FEATURES),
            features={k:count if k=='ssh_auth_success' else 0 for k in FEATURES},
            membership_refs=[f'{v:064x}' for v in range(ref,ref+count)],
            window_closed_by_adapter_watermark=True,source_coverage_accepted=False,window_complete=False,
            score=None,threshold_selected=False,production_ready=False,automated_response_allowed=False,model_invocations=0)
        row['observation_id']=digest([CONTRACT,row['source_ref'],row['endpoint_ref'],subject,t])
        windows.append(row);ref+=count
    plan=dict(schema='dfp-frozen-observer-cpu-plan-1',mode='frozen_cpu_score_only_no_fit',feature_contract=CONTRACT,
        feature_order=list(FEATURES),max_seconds=600,max_score_api_calls=6,training_allowed=False,gpu_allowed=False,
        threshold_selection_allowed=False,automated_response_allowed=False,
        models=[dict(subject_ref=s*64,sha256=h*64,path='/models/model-%d.pkl'%i) for i,(s,h) in enumerate([('b','d'),('c','e')])])
    return plan,windows


class FrozenCPUTests(unittest.TestCase):
    def test_exact_historical_scope(self):
        plan,rows=fixture();before=copy.deepcopy([plan,rows])
        self.assertEqual(sorted(validate_plan(plan,rows).values()),[10,52])
        self.assertEqual([plan,rows],before)

    def test_window_or_model_count_change_rejected(self):
        plan,rows=fixture()
        with self.assertRaises(ValueError):validate_plan(plan,rows[:-1])
        plan['models']=plan['models'][:1]
        with self.assertRaises(ValueError):validate_plan(plan,rows)

    def test_training_gpu_threshold_and_longer_scope_rejected(self):
        for key,value in [('training_allowed',True),('gpu_allowed',True),('threshold_selection_allowed',True),
                          ('automated_response_allowed',True),('max_seconds',900),('max_score_api_calls',9)]:
            plan,rows=fixture();plan[key]=value
            with self.assertRaises(ValueError):validate_plan(plan,rows)

    def test_duplicate_membership_rejected(self):
        plan,rows=fixture();rows[1]['membership_refs'][0]=rows[0]['membership_refs'][0]
        with self.assertRaises(ValueError):validate_plan(plan,rows)

    def test_wrong_model_path_and_feature_order_rejected(self):
        plan,rows=fixture();plan['models'][0]['path']='/input/key'
        with self.assertRaises(ValueError):validate_plan(plan,rows)
        plan,rows=fixture();plan['feature_order'].reverse()
        with self.assertRaises(ValueError):validate_plan(plan,rows)

    def test_native_score_validation(self):
        self.assertEqual(validate_scores([0.0,175.59],2),[0.0,175.59])
        for values in ([float('nan')],[float('inf')],[-1],[True],[]):
            with self.assertRaises(ValueError):validate_scores(values,1)

    def test_numeric_boolean_feature_rejected(self):
        plan,rows=fixture();rows[0]['features']['ssh_auth_success']=True
        with self.assertRaises(ValueError):validate_plan(plan,rows)

    def test_container_isolation_and_ownership(self):
        import json
        cid='a'*64;binds=['/owned:/result:rw']
        obj=dict(id=cid,image=IMAGE,name='/owned',purpose=PURPOSE,user='42:43',state={},
                 host=dict(Runtime='runc',NetworkMode='none',ReadonlyRootfs=True,DeviceRequests=[],Devices=[],
                           Privileged=False,Memory=4*1024**3,NanoCpus=2*10**9,PidsLimit=128,Binds=binds,CapDrop=['ALL']))
        with patch('run_frozen_cpu.os.getuid',return_value=42,create=True),patch('run_frozen_cpu.os.getgid',return_value=43,create=True):
            with patch('run_frozen_cpu.command',return_value=json.dumps(obj).encode()):container(cid,'owned',binds)
            for change in ({'NetworkMode':'bridge'},{'DeviceRequests':[{'Driver':'nvidia'}]},{'ReadonlyRootfs':False},
                           {'Runtime':'nvidia'},{'Memory':0}):
                changed=copy.deepcopy(obj);changed['host'].update(change)
                with patch('run_frozen_cpu.command',return_value=json.dumps(changed).encode()):
                    with self.assertRaises(ValueError):container(cid,'owned',binds)
            changed=copy.deepcopy(obj);changed['id']='b'*64
            with patch('run_frozen_cpu.command',return_value=json.dumps(changed).encode()):
                with self.assertRaises(ValueError):container(cid,'owned',binds)

    def report_fixture(self):
        plan,_=fixture()
        plan.update(source_db_sha256='1'*64,binding_sha256='2'*64,input_sha256='3'*64)
        report=dict(status='FROZEN_OBSERVER_CPU_SCORE_PASS_NOT_QUALITY_ACCEPTANCE',scored_windows=62,
            candidate_records=219,unscored_records_not_scored=129,models_loaded=2,score_api_calls=6,device='cpu',
            repeat_score_parity=True,numeric_loss_mean_parity=True,persisted_scaler_numeric_state_checked=True,
            model_artifact_hashes_verified=True,models=[dict(model_number=i,windows=n,minimum=0.0,median=1.0,maximum=175.0,
            numeric_scaler_class_counts={'StandardScaler':6}) for i,n in enumerate((52,10),1)])
        for k in ('gpu_used','training_performed','source_coverage_accepted','independent_quality_evaluated',
                  'threshold_selected','final_holdout_opened','bert_replaced','automated_response_allowed','scaler_fit_provenance_accepted',
                  'account_identity_accepted','physical_endpoint_identity_verified'):
            report[k]=False
        for k in ('source_db_sha256','binding_sha256','input_sha256'):report[k]=plan[k]
        return plan,report

    def test_report_requires_exact_provenance_and_safety(self):
        plan,report=self.report_fixture();validate_report(report,plan)
        for k,v in [('input_sha256','4'*64),('threshold_selected',True),('score_api_calls',9),('repeat_score_parity',False)]:
            changed=copy.deepcopy(report);changed[k]=v
            with self.assertRaises(ValueError):validate_report(changed,plan)

    def test_nonfinite_aggregate_report_rejected(self):
        plan,report=self.report_fixture();report['models'][0]['maximum']=float('nan')
        with self.assertRaises(ValueError):validate_report(report,plan)


if __name__=='__main__':unittest.main(verbosity=2)
