"""Pure engineering schedule/limits. Not permission or source completeness."""
from datetime import datetime,timezone,timedelta

LIMITS=dict(windows=4,window_seconds=300,poll_seconds=30,lateness_seconds=30,
    tail_seconds=35,maximum_seconds=1800,maximum_polls=60,maximum_unique_records=1000,
    maximum_query_rows=1000,maximum_query_bytes=16777216,maximum_state_bytes=67108864,
    minimum_free_bytes=10737418240,model_calls=0,gpu=False,network_writes=0)

def need(ok):
    if not ok:raise ValueError('PASSIVE_SOURCE_CONTRACT_REJECTED')

def stamp(value):
    need(type(value)is str and len(value)<=40)
    d=datetime.fromisoformat(value.replace('Z','+00:00'))
    need(d.utcoffset() is not None and d.utcoffset().total_seconds()==0)
    return d

def schedule(now_utc):
    now=stamp(now_utc);second=int(now.timestamp())
    start=((second+15)//300+1)*300
    left=datetime.fromtimestamp(start,timezone.utc);right=left+timedelta(seconds=1200)
    return dict(schema='dfp-passive-four-window-schedule-1',created_at_utc=now.isoformat(),
        start_utc=left.isoformat(),end_utc=right.isoformat(),
        final_query_end_utc=(right+timedelta(seconds=35)).isoformat(),limits=dict(LIMITS))

def validate_schedule(plan):
    need(type(plan)is dict and plan==schedule(plan['created_at_utc']));return plan

def guard(plan,now_utc,elapsed,stop=False):
    validate_schedule(plan);now=stamp(now_utc)
    need(type(elapsed)in(int,float) and 0<=elapsed<=1800)
    need(abs((now-stamp(plan['created_at_utc'])).total_seconds()-elapsed)<=5)
    need(stop is False)

def query_due(plan,now_utc,last_end=None):
    validate_schedule(plan);now=stamp(now_utc);left=stamp(plan['start_utc'])
    if last_end is not None:need(stamp(last_end)<=now)
    if now<left+timedelta(seconds=30):return None
    end=min(now,stamp(plan['final_query_end_utc']))
    if last_end is not None:
        last=stamp(last_end)
        need(last<=end)
        if last==stamp(plan['final_query_end_utc']):return None
        if (end-last).total_seconds()<30 and end<stamp(plan['final_query_end_utc']):return None
    return left.isoformat(),end.isoformat()
