"""Pure synthetic candidate: no file/network/model/collector entry point."""
from datetime import datetime,timezone
import hashlib,hmac,ipaddress,json,re
from journal_adapter import route
SCHEMA='linux-journal-auth-normalization-candidate-0'
EVENT_KEYS={'schema_version','event_id','record_integrity','source_capture_sha256','source_row','event_time_utc','endpoint_ref','status','reason','event_kind','subject_role','profile_scope','subject_ref','actor_ref','target_ref','attempt_ref','source_ip_ref','score','score_semantics','model_ready','production_ready','automated_response_allowed','account_identity_verified','physical_identity_verified','source_coverage_accepted','training_eligible','identity_scope'}
FEATURES=('ssh_auth_success','ssh_auth_failure','pam_session_open','pam_session_close','pam_auth_failure','sudo_invocation')
def require(ok,message):
    if not ok:raise ValueError(message)
def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
def token(key,domain,*values):
    return hmac.new(key,canonical([SCHEMA,domain,*values]),hashlib.sha256).hexdigest()
def stamp(value):
    require(type(value) is str and len(value)<=40,'invalid UTC time')
    try:d=datetime.fromisoformat(value.replace('Z','+00:00'))
    except (ValueError,OverflowError):raise ValueError('invalid UTC time') from None
    require(d.utcoffset() is not None and d.utcoffset().total_seconds()==0,'UTC required')
    return d.astimezone(timezone.utc)
def label(value):
    return type(value) is str and 0<len(value)<=256 and bool(value.strip()) and not any(ord(c)<32 or ord(c)==127 for c in value)
def normalize(record,key):
    require(type(key) is bytes and len(key)>=32,'caller supplied private key required')
    require(type(record) is dict and set(record)=={'source_capture_sha256','source_row','event_time_utc','endpoint_namespace','account_namespace','projection'},'exact source projection required')
    digest=record['source_capture_sha256'];row=record['source_row']
    require(type(digest) is str and re.fullmatch('[a-f0-9]{64}',digest),'source capture digest required')
    require(type(row) is int and 1<=row<=10000000,'source row required')
    require(label(record['endpoint_namespace']) and label(record['account_namespace']),'namespace required')
    when=stamp(record['event_time_utc']);decision=route(record['projection'])
    endpoint=token(key,'endpoint',record['endpoint_namespace'])
    out=dict(schema_version=SCHEMA,event_id=token(key,'frozen_capture_record',endpoint,digest,row),
      record_integrity=token(key,'integrity',record),source_capture_sha256=digest,source_row=row,
      event_time_utc=when.isoformat(),endpoint_ref=endpoint,
      status=decision['status'],reason=decision['reason'],event_kind=decision['event_kind'],
      subject_role=decision['subject_role'],profile_scope=decision['profile_scope'],
      subject_ref=None,actor_ref=None,target_ref=None,attempt_ref=None,source_ip_ref=None,
      score=None,score_semantics='not_scored',model_ready=False,production_ready=False,
      automated_response_allowed=False,account_identity_verified=False,physical_identity_verified=False,
      source_coverage_accepted=False,training_eligible=False,
      identity_scope='frozen_capture_record_only_not_live_stream_contract')
    if decision['status']!='candidate_mapping_only_not_scored':return out
    data=record['projection']['data']
    def account(field):
        return token(key,'account',endpoint,record['account_namespace'],data[field]) if field in data else None
    if decision['profile_scope']=='endpoint_attempt_context_only':
        out['attempt_ref']=token(key,'unverified_attempt',endpoint,data[decision['subject_field']])
    else:
        out['subject_ref']=account(decision['subject_field'])
        if decision['subject_role']=='initiating_account':
            out['actor_ref']=out['subject_ref'];out['target_ref']=account('dstuser')
        else:
            out['target_ref']=out['subject_ref'];out['actor_ref']=account('srcuser')
    if 'srcip' in data:
        try:normalized=str(ipaddress.ip_address(data['srcip']))
        except ValueError:raise ValueError('invalid source IP') from None
        out['source_ip_ref']=token(key,'auth_source_ip',endpoint,normalized)
    return out

def windows(events):
    require(type(events) is list and len(events)<=10000,'bounded event list required')
    seen={};groups={};context={};unscored=0;retries=0
    for event in events:
        require(type(event) is dict and set(event)==EVENT_KEYS and event.get('schema_version')==SCHEMA,'normalized schema required')
        for field in ('endpoint_ref','record_integrity','source_capture_sha256'):
            require(type(event.get(field)) is str and re.fullmatch('[a-f0-9]{64}',event[field]),'normalized reference required')
        for field in ('subject_ref','actor_ref','target_ref','attempt_ref','source_ip_ref'):
            require(event.get(field) is None or (type(event[field]) is str and re.fullmatch('[a-f0-9]{64}',event[field])),'private values cannot be used as references')
        require(event.get('status') in ('unscored','candidate_mapping_only_not_scored'),'unknown normalization status')
        require(all(event.get(k) is False for k in ('model_ready','production_ready','automated_response_allowed',
            'account_identity_verified','physical_identity_verified','source_coverage_accepted','training_eligible')) and
            event.get('score') is None and event.get('score_semantics')=='not_scored','normalization safety flags required')
        require(type(event.get('event_id')) is str and re.fullmatch('[a-f0-9]{64}',event['event_id']),'event identity required')
        raw=canonical(event);identity=event['event_id']
        if identity in seen:
            require(seen[identity]==raw,'same source identity has conflicting content')
            retries+=1;continue
        seen[identity]=raw
        when=stamp(event['event_time_utc']);seconds=int(when.timestamp());left=datetime.fromtimestamp(seconds-seconds%300,timezone.utc).isoformat()
        if event.get('status')!='candidate_mapping_only_not_scored':unscored+=1;continue
        if event.get('profile_scope')=='endpoint_attempt_context_only':
            require(event['event_kind']=='ssh_invalid_user_attempt' and event['subject_ref'] is None,'attempt must not enter account profile')
            group=(event['endpoint_ref'],left);context[group]=context.get(group,0)+1;continue
        require(event.get('event_kind') in FEATURES and type(event.get('subject_ref')) is str and re.fullmatch('[a-f0-9]{64}',event['subject_ref']),'account feature route invalid')
        group=(event['endpoint_ref'],event['subject_ref'],left)
        if group not in groups:groups[group]={f:0 for f in FEATURES}
        groups[group][event['event_kind']]+=1
    return dict(schema_version=SCHEMA,account_windows=[dict(endpoint_ref=k[0],subject_ref=k[1],window_start_utc=k[2],
        counts=v,window_complete=False,source_coverage_accepted=False,training_eligible=False)
        for k,v in sorted(groups.items())],endpoint_attempt_context_windows=[dict(endpoint_ref=k[0],window_start_utc=k[1],
        invalid_user_attempt_occurrences=v,window_complete=False,training_eligible=False) for k,v in sorted(context.items())],
        unique_source_records=len(seen),identical_delivery_retries=retries,unscored_source_records=unscored,
        synthetic_empty_windows_created=0,model_invocations=0,production_ready=False,training_eligible=False)
