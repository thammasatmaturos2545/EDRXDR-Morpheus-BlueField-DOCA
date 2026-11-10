"""Injected passive loop, shared by synthetic tests and the bounded worker."""
from passive_source_contract import guard,query_due,need

def drive(plan,*,now_utc,elapsed,stopped,wait,read_apply):
    last=None;count=0
    while True:
        guard(plan,now_utc(),elapsed(),stop=stopped())
        due=query_due(plan,now_utc(),last)
        if due is None:
            if last==plan['final_query_end_utc']:
                return dict(polls_committed=count,final_query_end_utc=last)
            wait();continue
        need(count<plan['limits']['maximum_polls'])
        read_apply(*due)
        count+=1;last=due[1]
