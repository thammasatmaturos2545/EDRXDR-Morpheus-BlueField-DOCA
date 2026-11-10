from datetime import datetime,timezone
FEATURES=('ssh_auth_success','ssh_auth_failure','pam_session_open','pam_session_close','pam_auth_failure','sudo_invocation')
VERSION='linux-journal-auth-observed-counts-engineering-0'
FIT_END='2026-11-01T00:00:00+00:00'
CAL_END='2026-11-03T00:00:00+00:00'
def require(ok,msg):
    if not ok:raise ValueError(msg)
def utc(s):
    require(type(s) is str,'time required')
    d=datetime.fromisoformat(s.replace('Z','+00:00'));require(d.utcoffset() is not None and d.utcoffset().total_seconds()==0,'UTC required')
    return d

def part(time):
    d=utc(time)
    return 'fit' if d<utc(FIT_END) else 'calibration' if d<utc(CAL_END) else 'retrospective_check'

def validate_rows(rows):
    require(type(rows) is list and 0<len(rows)<=1000,'dataset window bound')
    import math,re
    seen=set()
    for r in rows:
        require(type(r) is dict and set(r)=={'subject_ref','window_start_utc','counts','split','coverage_accepted','production_training_eligible'},'dataset schema')
        require(type(r['subject_ref']) is str and re.fullmatch('[a-f0-9]{64}',r['subject_ref']),'private reference')
        t=utc(r['window_start_utc']);require(t.timestamp()%300==0,'window alignment')
        require(r['split']==part(r['window_start_utc']),'chronological partition changed')
        k=(r['subject_ref'],r['window_start_utc']);require(k not in seen,'duplicate window');seen.add(k)
        require(type(r['counts']) is dict and set(r['counts'])==set(FEATURES),'feature names')
        require(all(type(v) is int and 0<=v<=1000000 for v in r['counts'].values()),'observed count range')
        require(r['coverage_accepted'] is False and r['production_training_eligible'] is False,'no quality promotion')
    return True

def cohorts(rows):
    validate_rows(rows);groups={}
    for r in rows:
        g=groups.setdefault(r['subject_ref'],{'fit':[],'calibration':[],'retrospective_check':[]});g[r['split']].append(r)
    for g in groups.values():
        for values in g.values():values.sort(key=lambda r:r['window_start_utc'])
    return groups

def quantity_pass(group):
    # Engineering minimum to exercise persistence/scoring, NOT a quality criterion.
    return len(group['fit'])>=12 and len(group['calibration'])>=4 and len(group['retrospective_check'])>=4
