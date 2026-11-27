"""Experimental intake-only candidate. No imports of inference/scheduler modules."""
from pathlib import Path
from collections import Counter
from urllib.parse import quote
import argparse,hashlib,json,os,sqlite3,tempfile,time
from step120_intake import Inbox,canonical
from step120_window_store import Store,FEATURES
SCHEMA='nexus-dfp-intake-only-candidate-v1'
BASE=Path('/mnt/nexus-risk-work-20261121')
PLAN=Path('/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step120-intake-plan-i6ikxe4y/plan-private.json')
PLAN_PIN='0a0c3b5d8b6bdd3ef0d45195054f91101d8ad69d628aa7772c4838c924e5cd61'
def need(ok,message):
 if not ok:raise ValueError(message)
def pins():
 root=Path(__file__).resolve().parent
 return {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ('dfp_intake_candidate.py','step120_intake.py','step120_window_store.py')}
def validate_plan(plan):
 need(plan.get('schema')=='step120-intake-plan-v1','Unexpected intake plan')
 need(plan.get('gpu_enabled') is False and plan.get('automated_response_allowed') is False,'Unsafe intake plan')
 need(isinstance(plan.get('binding'),dict) and isinstance(plan.get('feature_rules'),dict) and bool(plan['feature_rules']),'Missing binding/rules')
 need(all(value in FEATURES for value in plan['feature_rules'].values()),'Unsupported feature mapping')
 need(set(('agent_id','subject','subject_ref','endpoint_ref'))<=set(plan['binding']),'Incomplete binding')
def source(plan):
 p=Path(plan['source']['path'])
 need(p.is_absolute() and p.resolve()==p and p.is_file() and not p.is_symlink(),'Unsafe source path')
 info=p.stat();need((info.st_dev,info.st_ino)==(plan['source']['device'],plan['source']['inode']),'Source replaced; review required')
 con=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True,timeout=5)
 con.execute('PRAGMA query_only=ON');con.execute('BEGIN');return con
def initialize(state,plan,now):
 validate_plan(plan)
 need(type(now) in (int,float) and now>=0,'Invalid activation time')
 need(not state.exists() and not state.is_symlink() and state.parent.resolve()==state.parent,'State already exists or unsafe')
 con=source(plan)
 try:high=con.execute('SELECT COALESCE(MAX(rowid),0) FROM events').fetchone()[0]
 finally:con.close()
 config={'schema':SCHEMA,'source_plan':plan,'plan_sha256':hashlib.sha256(canonical(plan).encode()).hexdigest(),'code_sha256':pins(),'baseline_rowid':high,'first_window_epoch':(int(now)//300+1)*300,'gpu_enabled':False,'window_closure_approved':False}
 state.mkdir(mode=0o700)
 inbox=Inbox(state/'inbox.sqlite')
 try:inbox.initialize(config,high)
 finally:inbox.close()
 store=Store(state/'windows.sqlite');store.close()
 with (state/'config-private.json').open('x') as stream:
  stream.write(canonical(config)+'\n');stream.flush();os.fsync(stream.fileno())
 return config
def load_state(state):
 need(state.resolve()==state and state.is_dir() and not state.is_symlink(),'Unsafe state')
 p=state/'config-private.json';need(p.is_file() and not p.is_symlink() and p.stat().st_size<=1024*1024,'Missing state config')
 config=json.loads(p.read_text());need(config.get('schema')==SCHEMA and config.get('gpu_enabled') is False,'Unexpected state config')
 need(config['code_sha256']==pins(),'Candidate source changed')
 need(config['plan_sha256']==hashlib.sha256(canonical(config['source_plan']).encode()).hexdigest(),'Plan changed')
 validate_plan(config['source_plan'])
 for name in ('inbox.sqlite','windows.sqlite'):
  p=state/name;need(p.is_file() and not p.is_symlink() and p.resolve()==p,'Missing/unsafe existing state database')
 return config
def poll_once(state,limit=500,after_accept=None):
 need(type(limit) is int and 1<=limit<=500,'Invalid batch limit')
 config=load_state(state)
 need(sum(p.stat().st_size for p in state.iterdir() if p.is_file())<64*1024*1024,'State size cap; preserve state and review retention')
 inbox=Inbox(state/'inbox.sqlite');store=Store(state/'windows.sqlite')
 try:
  cursor=inbox.db.execute('SELECT cursor FROM metadata WHERE id=1').fetchone()[0]
  con=source(config['source_plan'])
  try:
   high=con.execute('SELECT COALESCE(MAX(rowid),0) FROM events').fetchone()[0]
   need(high>=cursor,'Source cursor regression')
   rows=con.execute('SELECT rowid,event_uid,timestamp_utc,rule_id,agent_id,raw_json FROM events WHERE rowid>? AND rowid<=? ORDER BY rowid LIMIT ?',(cursor,high,limit)).fetchall()
  finally:con.close()
  accepted=inbox.accept(config,cursor,rows,config['source_plan'],config['first_window_epoch'])
  if after_accept:after_accept()
  projection=hashlib.sha256(canonical(config).encode()).hexdigest()
  row=store.db.execute('SELECT last_rowid FROM checkpoints WHERE source=?',(projection,)).fetchone();previous=row[0] if row else 0
  pending=inbox.db.execute('SELECT rowid,decision FROM inbox WHERE rowid>? ORDER BY rowid LIMIT ?',(previous,limit)).fetchall()
  projected=previous
  if pending:
   decisions=[json.loads(r[1]) for r in pending]
   projected=pending[-1][0]
   store.ingest(projection,previous,projected,[d['event'] for d in decisions if d['status']=='pending'])
  counts=Counter();reasons=Counter()
  for (raw,) in inbox.db.execute('SELECT decision FROM inbox'):
   decision=json.loads(raw);counts[decision['status']]+=1;reasons[decision['reason']]+=1
  return {'status':'DFP_INTAKE_ONLY_POLL_PASS','new_source_rows':len(rows),'cursor':accepted,'projection_cursor':projected,'source_max_rowid':high,'source_backlog_rows':high-accepted,'projection_backlog_rows':inbox.db.execute('SELECT COUNT(*) FROM inbox WHERE rowid>?',(projected,)).fetchone()[0],'decision_counts':dict(counts),'reason_counts':dict(reasons),'events_in_candidate_store':store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],'pending_windows':store.db.execute("SELECT COUNT(*) FROM windows WHERE status='pending'").fetchone()[0],'score_rows':store.db.execute('SELECT COUNT(*) FROM scores').fetchone()[0],'gpu_enabled':False,'model_calls':0,'window_closure_approved':False,'risk_quality_approved':False,'production_store_changed':False}
 finally:inbox.close();store.close()
def main():
 os.umask(0o077)
 parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group(required=True);group.add_argument('--prepare',action='store_true');group.add_argument('--poll-once',action='store_true');parser.add_argument('--state');args=parser.parse_args()
 need(BASE.resolve()==BASE and BASE.is_dir(),'Candidate base unavailable')
 if args.prepare:
  need(args.state is None,'Preparation creates a new independent state')
  need(PLAN.is_file() and not PLAN.is_symlink() and PLAN.stat().st_size<=1024*1024,'Original plan unavailable')
  raw=PLAN.read_bytes();need(hashlib.sha256(raw).hexdigest()==PLAN_PIN,'Original plan pin changed')
  plan=json.loads(raw)
  # Allocate only a name first; initialize refuses any existing state directory.
  folder=Path(tempfile.mkdtemp(prefix='dfp-intake-only-state-',dir=BASE));folder.rmdir()
  config=initialize(folder,plan,time.time())
  print(json.dumps({'status':'DFP_INTAKE_ONLY_STATE_PREPARED','private_state_directory':str(folder),'baseline_rowid':config['baseline_rowid'],'first_full_window_epoch':config['first_window_epoch'],'gpu_enabled':False,'model_calls':0,'services_changed':False,'production_store_changed':False},indent=2));return
 need(args.state is not None,'Explicit candidate --state required')
 folder=Path(args.state);need(folder.parent==BASE and folder.name.startswith('dfp-intake-only-state-'),'Only the new candidate state is permitted')
 import fcntl
 with (folder/'.poll.lock').open('a+b') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);print(json.dumps(poll_once(folder),indent=2))
if __name__=='__main__':main()
