"""Read-only proof: current DFP artifacts, new event times and actual port 3006."""
import base64,hashlib,json,os,socket,sqlite3,stat,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from urllib.error import HTTPError

ROOT=Path('/mnt/nexus-risk-work-20261121')
RELEASE=Path(__file__).resolve().parent
SESSION=ROOT/'dfp-shadow-session-13m3ofei'
STATE=ROOT/'dfp-intake-only-state-imqazb5t'
READER=ROOT/'dfp-shadow-reader-ktn824pu/shadow_reader.py'
READER_PIN='02d30c35fcbfddcd8b3b3e88324628fe72a6121429a76f1045ea1405ff238bac'
MODEL='b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e'
UNIT='nexus-dfp-continuous-003.service'

def need(ok,code):
    if not ok:raise ValueError(code)

def read(path,cap=1024*1024):
    info=path.lstat()
    need(path.resolve()==path and stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
         and info.st_mode&0o077==0 and info.st_size<=cap,'PRIVATE_FILE')
    return path.read_bytes()

def query(path,sql,args=()):
    need(path.resolve()==path and not path.is_symlink() and path.is_file(),'DATABASE_PATH')
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5) as db:
        db.execute('PRAGMA query_only=ON')
        return db.execute(sql,args).fetchall()

def run(args):
    value=subprocess.run(args,capture_output=True,text=True,timeout=40)
    need(value.returncode==0 and len(value.stdout)<2*1024*1024,'READ_HELPER_FAILED')
    return value.stdout

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

OPENER=build_opener(ProxyHandler({}),NoRedirect())

def api(path,auth,ids=None):
    headers={'Accept':'application/json','Authorization':auth}
    raw=None
    if ids is not None:
        headers.update({'Origin':'http://127.0.0.1:3006','Content-Type':'application/json'})
        raw=json.dumps({'event_uids':ids}).encode()
    request=Request('http://127.0.0.1:3006'+path,headers=headers,data=raw)
    try:response=OPENER.open(request,timeout=40)
    except HTTPError as error:response=error
    with response:
        raw=response.read(2*1024*1024+1)
        need(response.code==200 and len(raw)<=2*1024*1024,'PRODUCTION_HTTP_'+str(response.code))
        return json.loads(raw)

def stable(data):
    return [{**row,'lineage':{key:value for key,value in row['lineage'].items()
             if key!='source_snapshot_high_rowid'}} for row in data['scores']]

def main():
    need(socket.gethostname()=='oa-hgx-h100-bu-02' and Path.home()==Path('/home/saiuser')
         and os.getuid()!=0,'VM02_ACCOUNT')
    activation=json.loads(read(RELEASE/'activation-success.json'))
    start=datetime.fromisoformat(activation.get('original_activation_utc',activation['checked_at_utc'])).timestamp()
    budget=json.loads(read(RELEASE/'booking-budget.json'))
    status=json.loads(read(SESSION/'status.json'))
    services=run(['systemctl','--user','show',UNIT,'nexus-all-events-prod-3006.service',
                  '-p','Id','-p','MainPID','-p','ActiveState','-p','SubState','-p','NRestarts'])
    service_rows=[dict(line.split('=',1) for line in block.splitlines() if '=' in line)
                  for block in services.strip().split('\n\n')]
    running=all(any(row.get('Id')==name and row.get('ActiveState')=='active'
                    and row.get('SubState')=='running' and int(row.get('MainPID','0'))>0
                    for row in service_rows) for name in (UNIT,'nexus-all-events-prod-3006.service'))
    rows=query(STATE/'windows.sqlite',
        """SELECT e.uid,e.payload,s.raw_score,v.evidence FROM events e
        JOIN windows w ON e.window_key=w.window_key
        JOIN scores s ON s.window_key=w.window_key AND s.revision=w.revision
        JOIN score_evidence v ON v.window_key=s.window_key AND v.revision=s.revision AND v.model_sha=s.model_sha
        WHERE w.status='scored' AND s.model_sha=? LIMIT 513""",(MODEL,))
    need(len(rows)<=512,'CURRENT_SCORE_REVIEW_BOUND')
    attempts=query(SESSION/'attempts.sqlite','SELECT state,run_directory,result_sha FROM attempts LIMIT 4097')
    need(len(attempts)<=4096,'ATTEMPT_REVIEW_BOUND')
    committed={row[2]:Path(row[1]) for row in attempts if row[0]=='committed'}
    batch_dates={};selected=[]
    for uid,payload,score,evidence in rows:
        event=json.loads(payload);proof=json.loads(evidence)
        folder=committed.get(proof['result_sha256'])
        need(folder is not None and folder.parent==SESSION and folder.name.startswith('dfp-snapshot-batch-'),'COMMITTED_ARTIFACT_PATH')
        if folder not in batch_dates:
            manifest=json.loads(read(folder/'manifest-private.json'))
            batch_dates[folder]=datetime.fromisoformat(manifest['created_at_utc']).timestamp()
        selected.append({'uid':uid,'event_epoch':event['timestamp'],'raw_dfp':score,
                         'job':proof['experimental_job_scope_sha256'],'batch_epoch':batch_dates[folder]})
    selected.sort(key=lambda row:(row['event_epoch']>=start,row['batch_epoch']>=start,row['event_epoch']),reverse=True)
    chosen=selected[:10];ids=[row['uid'] for row in chosen]
    need(ids,'NO_CURRENT_SCORED_UIDS')
    need(hashlib.sha256(read(READER)).hexdigest()==READER_PIN,'READER_PIN')
    reference=json.loads(run(['/usr/bin/python3','-I','-B',str(READER),json.dumps(ids)]))
    secret=read(Path('/home/saiuser/nexus-history-preview-20261020/preview-access.secret')).decode().strip()
    need(len(secret)==64 and all(c in '0123456789abcdef' for c in secret),'AUTH_SHAPE')
    auth='Basic '+base64.b64encode(('saiuser:'+secret).encode()).decode()
    actual=api('/api/nexus/v1/experimental-dfp-event-scores',auth,ids)
    need(actual['statuses']==reference['statuses'] and stable(actual)==stable(reference),'CURRENT_READER_PRODUCTION_PARITY_RECHECK_IF_REVISION_CHANGED')
    scored={row['event_uid']:row for row in actual['scores']}
    fresh=[row for row in selected if row['event_epoch']>=start and row['batch_epoch']>=start]
    verified=[row for row in chosen if row in fresh and row['uid'] in scored]
    history=None
    if verified:
        history=api('/api/nexus/v1/history?hours=all&page=1&search='+verified[0]['uid'],auth)
        need(history['total']==1 and history['events'][0]['event_uid']==verified[0]['uid'],'NEW_EVENT_HISTORY_SEARCH')
    risk=api('/api/nexus/v1/threat-risk-evidence',auth,ids)
    need(all(row['risk_score'] is None and row['risk_level'] is None for row in risk['items']),'RISK_NOT_ASSESSED')
    age=time.time()-datetime.fromisoformat(status['checked_at_utc']).timestamp()
    result_status='NEW_EVENT_DFP_SCORE_VERIFIED_ON_PRODUCTION_3006' if verified else 'DFP_SERVICE_RUNNING_NEW_EVENT_SCORE_PENDING'
    if not running or age>240 or budget['blocked']:
        result_status='DFP_CONTINUOUS_SERVICE_STATUS_REQUIRES_REVIEW'
    result={'status':result_status,
        'checked_at_utc':datetime.now(timezone.utc).isoformat(),'service_states':services,
        'worker_status':status,'status_age_seconds':round(age,1),'booking_budget':budget,
        'window_status_counts':query(STATE/'windows.sqlite','SELECT status,COUNT(*) FROM windows GROUP BY status'),
        'attempt_status_counts':query(SESSION/'attempts.sqlite','SELECT state,COUNT(*) FROM attempts GROUP BY state'),
        'current_scored_event_associations':len(rows),
        'associations_scored_in_batches_after_service_start':sum(row['batch_epoch']>=start for row in selected),
        'new_events_with_current_score_in_private_store':len(fresh),
        'new_event_scores_verified_on_3006':len(verified),
        'distinct_verified_scoring_jobs_for_new_events':len({row['job'] for row in verified}),
        'service_and_production_running':running,
        'actual_tcp_3006_reader_parity':True,'new_event_history_search_verified':history is not None,
        'score_samples':[{'event_uid':row['uid'],'raw_dfp':scored[row['uid']]['raw_anomaly_score'],
                         'window_start_utc':scored[row['uid']]['window_start_utc'],
                         'window_revision':scored[row['uid']]['window_revision'],
                         'event_created_after_service_start':row['event_epoch']>=start,
                         'scoring_batch_created_after_service_start':row['batch_epoch']>=start}
                         for row in chosen if row['uid'] in scored][:5],
        'browser_verified':False,'continuous_24_7_acceptance_established':False,
        'ai_risk':'Not assessed','calibrated':False,'gpu_started_by_checker':False,
        'database_writes_by_checker':0,'services_changed_by_checker':False}
    print(json.dumps(result,indent=2),flush=True)

if __name__=='__main__':
    try:main()
    except Exception as error:
        print(json.dumps({'status':'DFP_CONTINUOUS_READ_ONLY_REVIEW_STOP','error_type':type(error).__name__,
            'code':str(error) if isinstance(error,ValueError) else 'Inspect service status and current artifacts; do not restart blindly.',
            'gpu_requested':False,'services_changed':False}));raise SystemExit(1)
