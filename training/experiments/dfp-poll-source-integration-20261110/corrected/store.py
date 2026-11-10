"""Atomic private observation store; never stores raw journal messages/cursors."""
import hashlib,hmac,json,sqlite3
from datetime import datetime,timezone
from journal_adapter import project
from journal_core import normalize
def require(ok,message):
    if not ok: raise ValueError('CONTROLLED_STORE_REJECTED')
ALLOWED={'__CURSOR','_BOOT_ID','__REALTIME_TIMESTAMP','__MONOTONIC_TIMESTAMP','__SEQNUM','__SEQNUM_ID','_COMM','SYSLOG_IDENTIFIER','_SYSTEMD_UNIT','_PID'}
PROGRAMS=('sshd','sshd-session','sudo','su','login')
SCHEMA='bounded-journal-auth-observation-0'
def canonical(d):return json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def mac(key,domain,*v):return hmac.new(key,canonical([SCHEMA,domain,*v]),hashlib.sha256).hexdigest()
def program_of(d):
    values=set()
    for k in ('_COMM','SYSLOG_IDENTIFIER'):
        v=d.get(k)
        if v is not None:require(type(v) is str,'source program shape')
        if v in PROGRAMS:values.add(v)
    return next(iter(values)) if len(values)==1 else None
def decode_pairs(items):
    d={}
    for k,v in items:
        require(k not in d,'duplicate source key');d[k]=v
    return d
class Store:
    def __init__(self,path):
        self.db=sqlite3.connect(str(path));self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS records(identity TEXT PRIMARY KEY,fingerprint TEXT NOT NULL,projection TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS polls(number INTEGER PRIMARY KEY,ledger TEXT NOT NULL)');self.db.commit()
    def apply(self,raw,key,cohort,start,end,ledger):
        require(type(raw) is bytes and len(raw)<=16*1024*1024,'poll byte bound')
        lines=raw.splitlines();require(len(lines)<=5000,'poll cap reached; stop without partial commit')
        snapshot=hashlib.sha256(raw).hexdigest();new=0;repeats=0
        try:
            self.db.execute('BEGIN IMMEDIATE')
            for i,line in enumerate(lines,1):
                require(len(line)<=262144,'source line bound')
                d=json.loads(line,object_pairs_hook=decode_pairs)
                require(type(d) is dict and set(d)<=ALLOWED|{'MESSAGE'},'source field shape')
                cursor=d.get('__CURSOR');boot=d.get('_BOOT_ID');ts=d.get('__REALTIME_TIMESTAMP')
                require(type(cursor) is str and 1<=len(cursor)<=2048 and all(32<=ord(c)<127 for c in cursor),'journal cursor required')
                require(type(boot) is str and len(boot)==32 and all(c in '0123456789abcdef' for c in boot),'boot reference required')
                require(type(ts) is str and ts.isdecimal(),'journal timestamp required')
                when=datetime.fromtimestamp(int(ts)/1000000,timezone.utc)
                require(start<=when<=end,'source outside observation interval')
                identity=mac(key,'journal_record',boot,cursor);fingerprint=mac(key,'payload',d)
                old=self.db.execute('SELECT fingerprint FROM records WHERE identity=?',(identity,)).fetchone()
                if old:
                    require(old[0]==fingerprint,'journal identity payload changed; rollback poll')
                    repeats+=1;continue
                projection=project(d.get('MESSAGE'),program_of(d))
                record=dict(source_capture_sha256=snapshot,source_row=i,event_time_utc=when.isoformat(),
                  endpoint_namespace='agent003-private-candidate-source-not-physical-identity',account_namespace='linux-account-namespace-unverified',projection=projection)
                try:normal=normalize(record,key)
                except ValueError:normal=dict(status='unscored',reason='invalid_projection_or_ip',event_kind=None,subject_ref=None,actor_ref=None,target_ref=None,attempt_ref=None,source_ip_ref=None,subject_role=None)
                if normal['subject_ref'] is not None and normal['subject_ref'] not in cohort:
                    normal=dict(normal,status='unscored',reason='account_outside_reviewed_cohort',subject_ref=None,actor_ref=None,target_ref=None,attempt_ref=None,source_ip_ref=None)
                safe=dict(schema_version=SCHEMA,journal_record_ref=identity,event_time_utc=when.isoformat(),
                  poll_observed_at_utc=ledger['observed_at_utc'],query_snapshot_sha256=snapshot,query_row=i,
                  status=normal['status'],reason=normal['reason'],event_kind=normal['event_kind'],subject_role=normal['subject_role'],
                  subject_ref=normal['subject_ref'],actor_ref=normal['actor_ref'],target_ref=normal['target_ref'],
                  attempt_ref=normal['attempt_ref'],source_ip_ref=normal['source_ip_ref'],
                  model_scored=False,window_complete=False,source_coverage_accepted=False,training_eligible=False,
                  identity_scope='bounded_journal_observation_candidate_not_legacy_event_uid')
                self.db.execute('INSERT INTO records VALUES(?,?,?)',(identity,fingerprint,canonical(safe).decode()));new+=1
            safe_ledger=dict(ledger,returned_rows=len(lines),new_records=new,repeated_query_records=repeats)
            self.db.execute('INSERT INTO polls(ledger) VALUES(?)',(canonical(safe_ledger).decode(),));self.db.commit()
        except BaseException:self.db.rollback();raise
        return dict(returned_rows=len(lines),new_records=new,repeated_query_records=repeats)
    def summary(self):
        kinds={};reasons={};subjects=set();windows=set();total=0
        for (text,) in self.db.execute('SELECT projection FROM records'):
            r=json.loads(text);total+=1
            if r['status']=='candidate_mapping_only_not_scored':
                kind=r['event_kind'];kinds[kind]=kinds.get(kind,0)+1
                if r['subject_ref'] is not None:
                    subjects.add(r['subject_ref']);t=datetime.fromisoformat(r['event_time_utc']).timestamp();windows.add((r['subject_ref'],int(t)//300))
            else:reasons[r['reason']]=reasons.get(r['reason'],0)+1
        return dict(records_preserved=total,candidate_event_kind_counts=kinds,unscored_reason_counts=reasons,
          candidate_account_count=len(subjects),observed_account_time_buckets=len(windows),polls_committed=self.db.execute('SELECT COUNT(*) FROM polls').fetchone()[0],
          accepted_complete_windows=0,training_eligible_windows=0,model_invocations=0,training_performed=False)
    def close(self):self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)');self.db.close()
