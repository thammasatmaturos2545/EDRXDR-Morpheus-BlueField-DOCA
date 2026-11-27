"""Restartable private DFP coordinator. Native entry currently enables intake only.

The scorer interface is deliberately injected, never imports CUDA/model loaders.
Existing intake/window/exporter dependencies are kept byte-for-byte unchanged.
"""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
import prepare_dfp_snapshot_batch as exporter
import policy

deps=exporter.dependencies()
intake=deps['dfp_intake_candidate']
ready=deps['dfp_ready_preview']
need=exporter.need

def current_membership(state,rows,now):
    """Reconcile source and current revision before dispatch and again before commit."""
    config=intake.load_state(state);plan=config['source_plan'];rules=sorted(plan['feature_rules'])
    source=intake.source(plan);store=exporter.readonly(state/'windows.sqlite')
    try:
        high=source.execute('SELECT COALESCE(MAX(rowid),0) FROM events').fetchone()[0]
        records=exporter.bounded_rows(source,
            'SELECT rowid,event_uid,timestamp_utc,rule_id,agent_id,raw_json FROM events WHERE rowid<=? AND CAST(agent_id AS TEXT)=? AND CAST(rule_id AS TEXT) IN ('+','.join('?' for _ in rules)+') ORDER BY rowid',
            (high,plan['binding']['agent_id'],*rules),100000)
        for row in rows:
            need(store.execute('SELECT revision FROM windows WHERE window_key=?',(row['window_key'],)).fetchone()==(row['window_revision'],),'CURRENT_REVISION_CHANGED')
            events=[json.loads(r[0]) for r in store.execute('SELECT payload FROM events WHERE window_key=? ORDER BY uid',(row['window_key'],))]
            result=ready.reconcile(events,records,plan,now)
            need(result['status']=='reconciled_snapshot' and result['membership_refs']==row['membership_refs'] and result['features']==row['features'],'SOURCE_MEMBERSHIP_CHANGED')
        return high
    finally:source.close();store.close()

def status_file(session,report):
    """Atomic status replacement; crashes cannot leave truncated status JSON."""
    path=session/'status.json';temp=session/'.status-tmp'
    need(not path.is_symlink() and not temp.is_symlink(),'STATUS_PATH')
    raw=(json.dumps(report,sort_keys=True,allow_nan=False,indent=2)+'\n').encode()
    descriptor=os.open(temp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(descriptor,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)

def cycle(state,session,now=None,scorer=None):
    now=time.time() if now is None else now
    need(type(now) in (int,float) and now>=0,'CLOCK')
    config=intake.load_state(state)
    with exporter.poll_lock(state):
        polls=[]
        for _ in range(4):
            result=intake.poll_once(state,500);polls.append(result)
            if not result['source_backlog_rows'] and not result['projection_backlog_rows']:break
        preview=ready.preview(state,now)
    report={'status':'DFP_SHADOW_INTAKE_CYCLE_COMPLETE','checked_at_utc':datetime.fromtimestamp(now,timezone.utc).isoformat(),
        'new_source_rows':sum(p['new_source_rows'] for p in polls),'cursor':polls[-1]['cursor'],
        'source_max_rowid':polls[-1]['source_max_rowid'],'source_backlog_rows':polls[-1]['source_backlog_rows'],
        'readiness':preview,'model_calls_this_cycle':0,'scores_committed_this_cycle':0,
        'inference_adapter_enabled':scorer is not None,'source_database_written':False,'production_changed':False,
        'ai_risk':'Not assessed','continuous_live_scoring_accepted':False}
    if scorer is None:
        report['next_action']='await_reviewed_inference_adapter_and_resource_preflight';return report
    if preview['status']!='DFP_READY_PREVIEW_RECONCILED':return report
    # Scorer must validate current reservation/resources before any attempt is reserved.
    scorer.preflight(now)
    batch=exporter.prepare_batch(state,session,now,limit=4)
    if batch['status']!='DFP_PRIVATE_SNAPSHOT_BATCH_PREPARED_NO_INFERENCE':
        report.update(status='DFP_SHADOW_SNAPSHOT_WAITING',snapshot=batch);return report
    folder=Path(batch['private_batch_directory']);raw=(folder/'candidate-windows-private.jsonl').read_bytes()
    need(hashlib.sha256(raw).hexdigest()==batch['candidate_sha256'],'BATCH_PIN')
    rows=[json.loads(line) for line in raw.splitlines() if line.strip()]
    policy.candidates(rows)
    config_sha=policy.sha(policy.canonical(config).encode());keys=policy.job_keys(rows,config_sha)
    with exporter.poll_lock(state):current_membership(state,rows,now)
    ledger=policy.open_ledger(session/'attempts.sqlite')
    try:
        policy.reserve_attempts(ledger,keys,folder,batch['candidate_sha256'])
        result=scorer.dispatch(rows,folder,batch)
        policy.validate_results(rows,result['scores'],result['summary'],result['raw'],result['job_sha256'])
        with exporter.poll_lock(state):
            # A late source event blocks publication even before the next intake poll sees it.
            high=current_membership(state,rows,now if getattr(scorer,'fixture_only',False) else time.time())
            connection=sqlite3.connect(state/'windows.sqlite',timeout=5)
            try:policy.commit_private_scores(connection,rows,result['scores'],{
                'result_sha256':policy.sha(result['raw']),'candidate_sha256':batch['candidate_sha256'],
                'experimental_job_scope_sha256':result['job_sha256'],'source_high_at_commit':high})
            finally:connection.close()
            policy.mark_committed(ledger,keys,folder,policy.sha(result['raw']))
        report.update(status='DFP_SHADOW_PRIVATE_SCORE_CYCLE_COMMITTED',model_calls_this_cycle=2,
            scores_committed_this_cycle=len(rows),event_associations=sum(len(r['membership_refs']) for r in rows))
        return report
    finally:ledger.close()

def intake_loop(state,session,deadline,poll_seconds=15,max_cycles=1000):
    need(5<=poll_seconds<=60 and 1<=max_cycles<=2500,'LOOP_BOUNDS')
    for number in range(max_cycles):
        if time.time()>=deadline:break
        if (session/'STOP').exists():break
        report=cycle(state,session)
        report.update(cycle_number=number+1,loop_deadline_utc=datetime.fromtimestamp(deadline,timezone.utc).isoformat(),worker_pid=os.getpid())
        status_file(session,report)
        time.sleep(min(poll_seconds,max(0,deadline-time.time())))
    status_file(session,{'status':'DFP_SHADOW_INTAKE_LOOP_STOPPED','checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'worker_pid':os.getpid(),'model_calls':0,'gpu_requested':False,'production_changed':False,
        'reason':'deadline_stop_marker_or_cycle_limit','ai_risk':'Not assessed'})
