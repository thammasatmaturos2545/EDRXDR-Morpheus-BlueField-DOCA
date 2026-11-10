"""Pure scheduling/selection for one authorized ordinary SSH + sudo-true test."""
from datetime import datetime,timezone
import hashlib,hmac,json,re

MAX_SECONDS=1200
PROGRAMS=('sshd','sshd-session','sudo','su','login')
FIELDS={'MESSAGE','__CURSOR','_BOOT_ID','__REALTIME_TIMESTAMP','__MONOTONIC_TIMESTAMP',
        '__SEQNUM','__SEQNUM_ID','_COMM','SYSLOG_IDENTIFIER','_SYSTEMD_UNIT','_PID'}

def need(ok):
    if not ok:raise ValueError('CONTROLLED_SCOPE_REJECTED')

def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def query_args(start,end,boot):
    need(re.fullmatch('[a-f0-9]{32}',boot) is not None and 0<=end-start<=MAX_SECONDS)
    stamp=lambda t:datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f UTC')
    args=['journalctl','--system','--no-pager','--quiet','--boot='+boot,'--since',stamp(start),'--until',stamp(end),
          '--output=json','--output-fields='+','.join(sorted(FIELDS)),'--lines=2001']
    terms=[f+'='+p for f in ('_COMM','SYSLOG_IDENTIFIER') for p in PROGRAMS]
    for i,term in enumerate(terms):
        if i:args.append('+')
        args.append(term)
    return args

def action_flags(raw,principal):
    """Format indicators only; not independent causal linkage or attack labels."""
    result={'ssh_success':0,'sudo_true':0,'latest_matching_time':None}
    from journal_adapter import project,route
    seen=set()
    for line in raw.splitlines():
        d=json.loads(line);need(type(d) is dict and set(d)<=FIELDS)
        cursor=d.get('__CURSOR');need(type(cursor) is str)
        if cursor in seen:continue
        seen.add(cursor)
        programs={d.get(k) for k in ('_COMM','SYSLOG_IDENTIFIER') if d.get(k) in PROGRAMS}
        projection=project(d.get('MESSAGE'),next(iter(programs)) if len(programs)==1 else None)
        r=route(projection)
        if r['status']!='candidate_mapping_only_not_scored':continue
        if projection['data'].get(r['subject_field'])!=principal:continue
        kind=r['event_kind'];matched=False
        if kind=='ssh_auth_success':result['ssh_success']+=1;matched=True
        if kind=='sudo_invocation' and re.search(r'(?:^|;\s*)COMMAND=/usr/bin/true\s*$',d['MESSAGE']):
            result['sudo_true']+=1;matched=True
        if matched:
            t=int(d['__REALTIME_TIMESTAMP'])/1000000
            result['latest_matching_time']=max(t,result['latest_matching_time'] or t)
    return result

def early_finish(flags,receipt,now,elapsed):
    if not receipt or receipt.get('exit_code')!=0 or flags['ssh_success']<1 or flags['sudo_true']<1:return False
    t=flags.get('latest_matching_time')
    return t is not None and elapsed>=60 and now>=(int(t)//300+1)*300+30
