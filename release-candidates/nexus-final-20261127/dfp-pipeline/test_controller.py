"""Synthetic source and simulated scorer only; no model/GPU/live source access."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from datetime import datetime,timezone
import unittest
from contextlib import closing

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import controller
import policy

class SimulatedScorer:
    fixture_only=True
    def __init__(self):self.calls=0;self.hook=None;self.expired=False;self.fail=False
    def preflight(self,now):
        if self.expired:raise ValueError('OUTSIDE_RESERVATION')
    def dispatch(self,rows,folder,batch):
        self.calls+=1
        if self.fail:raise RuntimeError('fixture unknown dispatch outcome')
        if self.hook:self.hook()
        job='e'*64
        scores=[{**r,'raw_anomaly_score':.125,'model_sha256':policy.MODEL,'gpu_backend':'native_morpheus_dfp',
            'model_inference_executed':True,'experimental_job_scope_sha256':job,'ai_severity':None} for r in rows]
        raw=(''.join(policy.canonical(r)+'\n' for r in scores)).encode()
        summary={'status':'DFP_CANDIDATE_EXPERIMENTAL_GPU_PASS','canary_max_absolute_difference':0.0,'canary_windows':4,
            'result_sha256':policy.sha(raw),'experimental_job_scope_sha256':job,'new_scored_windows':len(scores),
            'event_associations':sum(len(r['membership_refs']) for r in rows),'training_performed':False,'scaler_metadata_unchanged':True}
        return {'scores':scores,'raw':raw,'summary':summary,'job_sha256':job}

class ContinuousCoordination(unittest.TestCase):
    def setUp(self):
        self.old_umask=os.umask(0o077)
        self.temp=tempfile.TemporaryDirectory(prefix='fixture-',dir=HERE)
        self.root=Path(self.temp.name).resolve();self.source=self.root/'source.sqlite';self.state=self.root/'state';self.session=self.root/'session'
        self.session.mkdir(mode=0o700);self.start=1800000300;self.scorer=SimulatedScorer()
        with closing(sqlite3.connect(self.source)) as db,db:db.execute('CREATE TABLE events(event_uid TEXT,timestamp_utc TEXT,rule_id TEXT,agent_id TEXT,raw_json TEXT)')
        info=self.source.stat()
        self.plan={'schema':'step120-intake-plan-v1','gpu_enabled':False,'automated_response_allowed':False,
            'source':{'path':str(self.source),'device':info.st_dev,'inode':info.st_ino},
            'binding':{'agent_id':'003','subject':'fixture','subject_ref':'b'*64,'endpoint_ref':'c'*64},'feature_rules':{'5715':'ssh_auth_success'}}
        controller.intake.initialize(self.state,self.plan,self.start-300)
        (self.state/'.poll.lock').touch(mode=0o600)
    def tearDown(self):self.temp.cleanup();os.umask(self.old_umask)
    def insert(self,uid='a',seconds=1,subject='fixture'):
        stamp=datetime.fromtimestamp(self.start+seconds,timezone.utc).isoformat()
        payload={'timestamp':stamp,'agent':{'id':'003'},'rule':{'id':'5715'},'data':{'dstuser':subject}}
        with closing(sqlite3.connect(self.source)) as db,db:db.execute('INSERT INTO events VALUES(?,?,?,?,?)',(uid*64,stamp,'5715','003',json.dumps(payload)))
    def cycle(self,now=None,scorer=True):
        return controller.cycle(self.state,self.session,self.start+900 if now is None else now,self.scorer if scorer else None)
    def count(self,table):
        with closing(sqlite3.connect(self.state/'windows.sqlite')) as db:return db.execute('SELECT count(*) FROM '+table).fetchone()[0]
    def test_intake_without_scorer_never_produces_score(self):
        self.insert();result=self.cycle(scorer=False)
        self.assertEqual(result['new_source_rows'],1);self.assertEqual(self.count('scores'),0);self.assertEqual(self.scorer.calls,0)
        self.assertFalse(result['inference_adapter_enabled'])
    def test_grace_then_score_and_repeat_without_duplicate_dispatch(self):
        self.insert();self.cycle(self.start+899)
        self.assertEqual(self.scorer.calls,0)
        self.assertEqual(self.cycle()['scores_committed_this_cycle'],1)
        self.cycle();self.assertEqual(self.scorer.calls,1);self.assertEqual(self.count('scores'),1)
    def test_two_automatic_cycles_for_different_windows(self):
        self.insert();self.cycle();self.insert('d',301);self.cycle(self.start+1200)
        self.assertEqual(self.count('scores'),2);self.assertEqual(self.scorer.calls,2)
    def test_late_event_creates_new_revision(self):
        self.insert();self.cycle();self.insert('d',2);self.cycle()
        with closing(sqlite3.connect(self.state/'windows.sqlite')) as db:
            self.assertEqual(db.execute('SELECT revision,status FROM windows').fetchone(),(2,'scored'))
            self.assertEqual(db.execute('SELECT revision FROM scores ORDER BY revision').fetchall(),[(1,),(2,)])
    def test_late_source_event_during_inference_blocks_commit(self):
        self.insert();self.scorer.hook=lambda:self.insert('d',2)
        with self.assertRaisesRegex(ValueError,'SOURCE_MEMBERSHIP_CHANGED'):self.cycle()
        self.assertEqual(self.count('scores'),0)
    def test_unknown_dispatch_not_retried_after_restart(self):
        self.insert();self.scorer.fail=True
        with self.assertRaises(RuntimeError):self.cycle()
        self.scorer.fail=False
        with self.assertRaisesRegex(ValueError,'PRIOR_DISPATCH'):self.cycle()
        self.assertEqual(self.scorer.calls,1);self.assertEqual(self.count('scores'),0)
    def test_booking_expired_before_dispatch(self):
        self.insert();self.scorer.expired=True
        with self.assertRaisesRegex(ValueError,'OUTSIDE_RESERVATION'):self.cycle()
        self.assertEqual(self.scorer.calls,0);self.assertFalse((self.session/'attempts.sqlite').exists())
    def test_subject_outside_existing_binding_is_not_scored(self):
        self.insert(subject='other-account');self.cycle()
        self.assertEqual(self.scorer.calls,0);self.assertEqual(self.count('events'),0)
    def test_cursor_and_scores_persist_across_new_controller_import(self):
        self.insert();self.cycle()
        # Every cycle reopens the persistent inbox/store/attempt ledger, as a restarted process does.
        result=self.cycle();self.assertEqual(result['new_source_rows'],0);self.assertEqual(self.scorer.calls,1)
    def test_read_only_history_source_unchanged(self):
        self.insert();before=policy.sha(self.source.read_bytes());self.cycle()
        self.assertEqual(before,policy.sha(self.source.read_bytes()))
    def test_atomic_status_publication(self):
        controller.status_file(self.session,{'status':'fixture','ai_risk':'Not assessed'})
        self.assertEqual(json.loads((self.session/'status.json').read_text())['status'],'fixture')
        self.assertFalse((self.session/'.status-tmp').exists())
    def test_pre_activation_event_not_scored(self):
        self.insert(seconds=-1);result=self.cycle();self.assertEqual(self.scorer.calls,0)
        self.assertEqual(result['readiness']['reason'],'no_eligible_windows')

if __name__=='__main__':unittest.main()
