"""Read-only, unsampled counts through the existing pinned DFP evidence reader."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re

MODEL='b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e'
READER=Path('/mnt/nexus-risk-work-20261121/dfp-shadow-reader-ktn824pu/shadow_reader.py')
READER_SHA='02d30c35fcbfddcd8b3b3e88324628fe72a6121429a76f1045ea1405ff238bac'
SCHEMA='nexus-overview-dfp-store-v1'

def need(ok,code):
    if not ok:raise ValueError(code)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)

def collect(reader,hours,now):
    need(type(hours) is int and hours in (1,24,168) and type(now) is int and now>0,'SUMMARY_RANGE')
    config=reader.controller.intake.load_state(reader.STATE)
    binding=config['source_plan']['binding']
    need(binding['agent_id']=='003' and reader.policy.MODEL==MODEL,'SUMMARY_BINDING')
    config_hash=hashlib.sha256(canonical(config).encode()).hexdigest()
    start=now-hours*3600
    db=reader.readonly(reader.STATE/'windows.sqlite')
    selected=[];windows={};seen=set();examined=0
    try:
        rows=db.execute('SELECT e.uid,e.payload,e.window_key,w.revision,w.status FROM events e LEFT JOIN windows w ON w.window_key=e.window_key')
        for uid,payload,key,revision,status in rows:
            examined+=1
            need(examined<=10000,'SUMMARY_CAPACITY_NOT_SAMPLED')
            event=json.loads(payload)
            need(type(event.get('timestamp')) is int,'SUMMARY_EVENT_TIME')
            if not start<=event['timestamp']<now:continue
            need(isinstance(uid,str) and re.fullmatch('[0-9a-f]{64}',uid) and uid not in seen,'SUMMARY_UID')
            need(event['uid']==uid and event['subject_ref']==binding['subject_ref'] and event['endpoint_ref']==binding['endpoint_ref'],'SUMMARY_EVENT_BINDING')
            expected=hashlib.sha256(canonical([event['subject_ref'],event['endpoint_ref'],event['timestamp']//300*300]).encode()).hexdigest()
            need(key==expected and type(revision) is int and revision>0 and status in ('pending','scored'),'SUMMARY_CURRENT_WINDOW')
            need(key not in windows or windows[key]==(revision,status),'SUMMARY_WINDOW_CONFLICT')
            windows[key]=(revision,status);seen.add(uid);selected.append(uid)
    finally:db.close()
    scored=0;pending=0;score_windows=set();latest=None
    for offset in range(0,len(selected),100):
        ids=selected[offset:offset+100]
        response=reader.response(ids,now=now)
        need(response.get('source')=='dfp_private_candidate_store' and response.get('experimental') is True and response.get('calibrated') is False,'SUMMARY_READER_CONTRACT')
        statuses={}
        for row in response['statuses']:
            need(row['event_uid'] in ids and row['event_uid'] not in statuses,'SUMMARY_STATUS_UID')
            statuses[row['event_uid']]=row['status']
        need(len(statuses)==len(ids) and set(statuses.values())<= {'pending_window','scored_snapshot'},'SUMMARY_MEMBERSHIP_CHANGED')
        pending+=sum(s=='pending_window' for s in statuses.values())
        score_ids=set()
        for row in response['scores']:
            uid=row['event_uid'];lineage=row['lineage']
            need(uid in ids and uid not in score_ids and statuses[uid]=='scored_snapshot' and row['model_sha256']==MODEL,'SUMMARY_SCORE_IDENTITY')
            key=lineage['window_key_sha256'];revision=row['window_revision']
            need(windows.get(key)==(revision,'scored') and lineage.get('source_membership_reconciled_at_read') is True and lineage.get('score_artifact_files_rehashed') is True,'SUMMARY_SCORE_LINEAGE')
            timestamp=datetime.fromisoformat(row['window_start_utc'].replace('Z','+00:00'))
            need(timestamp.tzinfo is not None and start-300<timestamp.timestamp()<now,'SUMMARY_SCORE_TIME')
            stamp=timestamp.astimezone(timezone.utc).isoformat().replace('+00:00','Z')
            latest=max(latest,stamp) if latest else stamp
            score_windows.add((key,revision));score_ids.add(uid)
        need(score_ids=={uid for uid,status in statuses.items() if status=='scored_snapshot'},'SUMMARY_MISSING_SCORE')
        scored+=len(score_ids)
    check=reader.readonly(reader.STATE/'windows.sqlite')
    try:
        for key,expected in windows.items():
            need(check.execute('SELECT revision,status FROM windows WHERE window_key=?',(key,)).fetchone()==expected,'SUMMARY_REVISION_CHANGED')
    finally:check.close()
    need(hashlib.sha256(canonical(reader.controller.intake.load_state(reader.STATE)).encode()).hexdigest()==config_hash,'SUMMARY_CONFIG_CHANGED')
    return dict(schema_version=SCHEMA,status='available',source='current_private_dfp_reader',agent_id='003',model_sha256=MODEL,
        hours=hours,range_end_utc=datetime.fromtimestamp(now,timezone.utc).isoformat().replace('+00:00','Z'),
        checked_at_utc=datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),sampled=False,
        count_semantics='unique_bound_events_in_selected_half_open_utc_range',
        bound_events=len(selected),scored_event_associations=scored,scored_windows=len(score_windows),
        pending_event_associations=pending,latest_scored_window_utc=latest,
        experimental=True,calibrated=False,ai_risk='Not assessed',worker_health_verified=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hours',type=int,choices=(1,24,168),required=True)
    parser.add_argument('--now',type=int,required=True)
    args=parser.parse_args()
    raw=READER.read_bytes()
    need(READER.resolve()==READER and not READER.is_symlink() and len(raw)<=65536 and hashlib.sha256(raw).hexdigest()==READER_SHA,'SUMMARY_READER_PIN')
    spec=importlib.util.spec_from_file_location('nexus_pinned_overview_reader',READER)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    print(json.dumps(collect(module,args.hours,args.now),allow_nan=False,separators=(',',':')))

if __name__=='__main__':
    try:main()
    except Exception:
        print(json.dumps(dict(schema_version=SCHEMA,status='unavailable',ai_risk='Not assessed',calibrated=False)))
        raise SystemExit(1)
