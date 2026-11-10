import copy
import statistics
import unittest
from saved_assessment import assess
from test_frozen_cpu import fixture
from test_binding_readiness import metadata
from stream_core import FEATURES


def data():
    _,windows=fixture();binding=metadata();scores=[]
    for i,w in enumerate(windows):
        scores.append(dict(observation_id=w['observation_id'],subject_ref=w['subject_ref'],
            model_sha256='d'*64 if w['subject_ref']=='b'*64 else 'e'*64,
            window_start_utc=w['window_start_utc'],window_end_utc=w['window_end_utc'],
            membership_refs=list(w['membership_refs']),score=float(i),
            score_semantics='mean_squared_reconstruction_error_transformed_numeric_features',
            delivery_class='historical-frozen-cpu',coverage_accepted=False,quality_accepted=False,
            threshold_selected=False,automated_response_allowed=False,verdict=None))
    train=[]
    for subject in ('b'*64,'c'*64):
        for t,split,count in [('2026-10-30T00:00:00Z','fit',0),('2026-10-30T00:05:00Z','fit',3),
                              ('2026-11-02T00:00:00Z','calibration',990),('2026-11-03T00:00:00Z','retrospective_check',111)]:
            train.append(dict(subject_ref=subject,window_start_utc=t,split=split,
                counts={k:count if k=='ssh_auth_success' else 0 for k in FEATURES},
                coverage_accepted=False,production_training_eligible=False))
    return windows,scores,train,binding,receipt(scores)


def receipt(scores):
    models=[]
    for n,s in enumerate(('b'*64,'c'*64),1):
        v=[r['score'] for r in scores if r['subject_ref']==s]
        models.append(dict(model_number=n,windows=len(v),minimum=min(v),median=statistics.median(v),maximum=max(v)))
    return {'models':models}


class AssessmentTests(unittest.TestCase):
    def test_fit_range_only_and_no_quality_metrics(self):
        args=data();before=copy.deepcopy(args);report,form=assess(*args)
        self.assertEqual(args,before)
        self.assertEqual(report['models'][0]['feature_range_diagnostics']['ssh_auth_success']['fit_max'],3)
        self.assertEqual(report['models'][0]['feature_range_diagnostics']['ssh_auth_success']['new_windows_outside_fit_range'],33)
        for key in ('precision','recall','false_alerts_per_hour','threshold'):self.assertIsNone(report[key])
        self.assertEqual(report['unscored_records_not_assigned_benign'],129)

    def test_review_selection_independent_of_score_values(self):
        args=data();_,form=assess(*args)
        args[1].reverse()
        for i,r in enumerate(args[1]):r['score']=float(1000+i)
        args=list(args);args[-1]=receipt(args[1])
        _,other=assess(*args)
        self.assertEqual(form,other)
        self.assertEqual(len(form['cases']),6)
        for case in form['cases']:
            self.assertNotIn('score',case)
            self.assertEqual(case['context_status'],'unknown');self.assertIsNone(case['reference_label'])

    def test_duplicate_or_missing_score_rejected(self):
        args=list(data());args[1][-1]=args[1][0]
        with self.assertRaises(ValueError):assess(*args)
        args=list(data());args[1]=args[1][:-1]
        with self.assertRaises(ValueError):assess(*args)

    def test_foreign_model_and_changed_membership_rejected(self):
        for field,value in [('model_sha256','f'*64),('membership_refs',['f'*64]),('verdict','malicious')]:
            args=list(data());args[1][0][field]=value
            with self.assertRaises(ValueError):assess(*args)

    def test_worker_aggregate_mismatch_rejected(self):
        args=list(data());args[-1]['models'][0]['maximum']=9999
        with self.assertRaises(ValueError):assess(*args)

    def test_nonfinite_or_probability_semantics_rejected(self):
        args=list(data());args[1][0]['score']=float('nan')
        with self.assertRaises(ValueError):assess(*args)
        args=list(data());args[1][0]['score_semantics']='attack-probability'
        with self.assertRaises(ValueError):assess(*args)

    def test_time_disjoint_does_not_promote_membership_or_context(self):
        report,_=assess(*data())
        self.assertEqual(report['old_split_window_overlap_counts'],{'fit':0,'calibration':0,'retrospective_check':0})
        self.assertFalse(report['event_membership_disjointness_verified'])
        self.assertFalse(report['quality_accepted']);self.assertFalse(report['source_coverage_accepted'])


if __name__=='__main__':unittest.main(verbosity=2)
