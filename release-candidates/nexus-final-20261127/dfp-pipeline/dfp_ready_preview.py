"""Read-only readiness preview for the intake-only candidate; never dispatches inference."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import argparse,hashlib,json,sqlite3,time
from dfp_intake_candidate import BASE,load_state,source,need
from step120_intake import classify,canonical
from step120_window_store import FEATURES
GRACE=600

def reconcile(events,source_rows,plan,now):
 need(bool(events),'Empty window')
 starts={e['timestamp']//300*300 for e in events};need(len(starts)==1,'Mixed windows')
 start=next(iter(starts))
 if now<start+300+GRACE:return {'status':'waiting_grace','window_start_epoch':start}
 need(all(e['subject_ref']==plan['binding']['subject_ref'] and e['endpoint_ref']==plan['binding']['endpoint_ref'] for e in events),'Window binding mismatch')
 expected={e['uid'] for e in events};need(len(expected)==len(events),'Duplicate stored membership')
 actual=set();counts=dict.fromkeys(FEATURES,0);errors=duplicates=0
 for row in source_rows:
  try:
   dt=datetime.fromisoformat(row[2].replace('Z','+00:00'));need(dt.tzinfo is not None,'Timezone missing');stamp=dt.timestamp()
  except (ValueError,TypeError,AttributeError):
   errors+=1;continue
  if not start<=stamp<start+300:continue
  decision=classify(row,plan,start)
  if decision['status']=='error':errors+=1
  if decision['status']=='pending':
   if decision['uid'] in actual:duplicates+=1;continue
   actual.add(decision['uid']);counts[decision['event']['kind']]+=1
 stored=dict.fromkeys(FEATURES,0)
 for event in events:stored[event['kind']]+=1
 if actual!=expected or counts!=stored or errors or duplicates:
  return {'status':'blocked_membership','missing_in_candidate':len(actual-expected),'extra_in_candidate':len(expected-actual),'mapping_errors':errors,'duplicate_source_members':duplicates}
 return {'status':'reconciled_snapshot','window_start_epoch':start,'membership_refs':sorted(actual),'feature_order':list(FEATURES),'features':counts,'snapshot_membership_reconciled':True,'window_closure_approved':False,'source_coverage_accepted':False,'eligibility_policy_approved':False,'risk_quality_approved':False,'model_inference_executed':False}

def readonly(path):
 need(path.is_file() and not path.is_symlink() and path.resolve()==path,'Unsafe candidate database')
 con=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5);con.execute('PRAGMA query_only=ON');con.execute('BEGIN');return con

def preview(state,now=None):
 now=time.time() if now is None else now
 config=load_state(state);plan=config['source_plan']
 inbox=readonly(state/'inbox.sqlite');store=readonly(state/'windows.sqlite');origin=source(plan)
 try:
  cursor=inbox.execute('SELECT cursor FROM metadata WHERE id=1').fetchone()[0]
  high=origin.execute('SELECT COALESCE(MAX(rowid),0) FROM events').fetchone()[0]
  need(high>=cursor,'Source cursor regression')
  error_count=sum(json.loads(row[0])['status']=='error' for row in inbox.execute('SELECT decision FROM inbox'))
  projected=store.execute('SELECT last_rowid FROM checkpoints WHERE source=?',(hashlib.sha256(canonical(config).encode()).hexdigest(),)).fetchone()
  projected=projected[0] if projected else 0
  projection_backlog=inbox.execute('SELECT COUNT(*) FROM inbox WHERE rowid>?',(projected,)).fetchone()[0]
  report={'status':'DFP_READY_PREVIEW_WAITING','reason':None,'source_backlog_rows':high-cursor,'projection_backlog_rows':projection_backlog,'mapping_error_records':error_count,'pending_windows':store.execute("SELECT COUNT(*) FROM windows WHERE status='pending'").fetchone()[0],'windows_examined':0,'reconciled_snapshots':0,'waiting_grace':0,'blocked_membership':0,'grace_seconds':GRACE,'supported_rule_ids':sorted(plan['feature_rules']),'plan_binding_agent_id':plan['binding']['agent_id'],'plan_binding_is_not_model_scope_approval':True,'gpu_started':False,'model_calls':0,'window_closure_approved':False,'risk_quality_approved':False,'candidate_and_production_databases_written':False}
  if high!=cursor or projection_backlog or error_count:
   report['reason']='intake_catchup_projection_or_error_review_required';return report
  pending=store.execute("SELECT window_key,revision FROM windows WHERE status='pending' ORDER BY window_key LIMIT 33").fetchall()
  if not pending:report['reason']='no_eligible_windows';return report
  rules=sorted(plan['feature_rules']);placeholders=','.join('?' for _ in rules)
  rows=origin.execute('SELECT rowid,event_uid,timestamp_utc,rule_id,agent_id,raw_json FROM events WHERE rowid<=? AND CAST(agent_id AS TEXT)=? AND CAST(rule_id AS TEXT) IN ('+placeholders+') ORDER BY rowid LIMIT 100001',(high,plan['binding']['agent_id'],*rules)).fetchall()
  need(len(rows)<=100000,'Source reconciliation budget exceeded')
  for key,revision in pending[:32]:
   events=[json.loads(r[0]) for r in store.execute('SELECT payload FROM events WHERE window_key=? ORDER BY uid',(key,))]
   need(events and all(e['timestamp']//300*300>=config['first_window_epoch'] for e in events),'Window predates activation')
   result=reconcile(events,rows,plan,now);report['windows_examined']+=1
   if result['status']=='reconciled_snapshot':report['reconciled_snapshots']+=1
   else:report[result['status']]+=1
  if report['blocked_membership']:report['status']='DFP_READY_PREVIEW_BLOCKED';report['reason']='membership_reconciliation_failed'
  elif report['reconciled_snapshots']:report['status']='DFP_READY_PREVIEW_RECONCILED';report['reason']='snapshot_only_no_inference_or_closure_approval'
  else:report['reason']='window_end_plus_grace_not_reached'
  report['more_windows_outside_preview_limit']=len(pending)>32
  return report
 finally:inbox.close();store.close();origin.close()

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--state',required=True);args=parser.parse_args();state=Path(args.state)
 need(state.parent==BASE and state.name.startswith('dfp-intake-only-state-'),'Only separate intake candidate state is permitted')
 print(json.dumps(preview(state),indent=2))
if __name__=='__main__':main()
