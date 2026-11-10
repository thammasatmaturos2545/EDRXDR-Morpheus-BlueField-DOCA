"""Trusted in-process normalized-poll boundary. Synthetic/offline use only.

No journal reader, raw cursor mapping, authentication, model or network adapter.
Receipt booleans and references are declarations from a trusted future caller;
checking their shape does not independently verify successful acquisition.
"""
from copy import deepcopy
import json
from stream_core import canonical,digest,epoch,utc,HEX,need
from ordered_adapter import prepare_batch,attach_source_position,apply_batch

CONFIG_FIELDS={'schema','stream_partition_ref','endpoint_ref','cohort_refs','boot_ref',
    'initial_cursor_ref','initial_query_start_utc','lateness_seconds','maximum_polls','maximum_query_seconds'}
POLL_FIELDS={'schema','poll_ref','before_ref','after_ref','boot_ref','query_start_utc',
    'query_end_utc','observed_at_utc','acquisition_success','stderr_clean','truncated',
    'query_snapshot_sha256','rows','projection_sha256'}

def reference(value):need(type(value)is str and HEX.fullmatch(value))

def seal_poll(value):
    """Deterministic checksum, NOT a signature or authorization."""
    need(type(value)is dict and 'poll_ref' not in value)
    return dict(deepcopy(value),poll_ref=digest(value))

class PollStream:
    def __init__(self,store,config):
        need(type(config)is dict and set(config)==CONFIG_FIELDS)
        need(config['schema']=='dfp-normalized-poll-scope-offline-1')
        for k in ('stream_partition_ref','endpoint_ref','boot_ref','initial_cursor_ref'):reference(config[k])
        cohort=config['cohort_refs']
        need(type(cohort)is list and 1<=len(cohort)<=32 and len(set(cohort))==len(cohort))
        for value in cohort:reference(value)
        need(type(config['lateness_seconds'])is int and 0<=config['lateness_seconds']<=300)
        need(type(config['maximum_polls'])is int and 1<=config['maximum_polls']<=1000)
        need(type(config['maximum_query_seconds'])is int and 1<=config['maximum_query_seconds']<=3600)
        epoch(config['initial_query_start_utc'])
        self.config=deepcopy(config);self.store=store;self.db=store.db
        source=prepare_batch([],digest([]),config['stream_partition_ref'],config['endpoint_ref'],cohort,0)['source_ref']
        need(self.db.execute('SELECT source FROM meta').fetchone()[0]==source)
        # An existing foundation DB is not silently adopted as a poll DB.
        existing=self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='poll_scope'").fetchone()
        if existing:
            need(self.db.execute('SELECT payload FROM poll_scope WHERE id=1').fetchone()==(canonical(config).decode(),))
        else:
            need(self.db.execute('SELECT next_offset FROM meta').fetchone()[0]==0)
            need(self.db.execute('SELECT COUNT(*) FROM delivery').fetchone()[0]==0)
            need(self.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0]==0)
            with store.transaction():
                self.db.execute('CREATE TABLE poll_scope(id INTEGER PRIMARY KEY CHECK(id=1),payload TEXT NOT NULL)')
                self.db.execute('CREATE TABLE poll_head(id INTEGER PRIMARY KEY CHECK(id=1),cursor_ref TEXT NOT NULL,query_end REAL,observed REAL)')
                self.db.execute('CREATE TABLE poll_receipt(poll_ref TEXT PRIMARY KEY,payload TEXT NOT NULL)')
                self.db.execute('INSERT INTO poll_scope VALUES(1,?)',(canonical(config).decode(),))
                self.db.execute('INSERT INTO poll_head VALUES(1,?,NULL,NULL)',(config['initial_cursor_ref'],))
                store.before_commit()

    def apply(self,poll,*,before_commit=None):
        need(self.db.execute('SELECT payload FROM poll_scope WHERE id=1').fetchone()==(canonical(self.config).decode(),))
        need(type(poll)is dict and set(poll)==POLL_FIELDS and len(canonical(poll))<=4*1024*1024)
        need(poll['schema']=='dfp-normalized-poll-offline-1')
        for k in ('poll_ref','before_ref','after_ref','boot_ref','query_snapshot_sha256','projection_sha256'):reference(poll[k])
        need(poll['poll_ref']==digest({k:v for k,v in poll.items() if k!='poll_ref'}))
        need(poll['acquisition_success']is True and poll['stderr_clean']is True and poll['truncated']is False)
        need(poll['boot_ref']==self.config['boot_ref'])
        start,end,observed=(epoch(poll[k]) for k in ('query_start_utc','query_end_utc','observed_at_utc'))
        need(0<end-start<=self.config['maximum_query_seconds'] and end<=observed)
        rows=poll['rows'];need(type(rows)is list and len(rows)<=1000 and digest(rows)==poll['projection_sha256'])
        for row in rows:
            need(type(row)is dict and start<=epoch(row['event_time_utc'])<end)
            need(epoch(row['poll_observed_at_utc'])==observed and row['query_snapshot_sha256']==poll['query_snapshot_sha256'])
        need((len(rows)==0 and poll['before_ref']==poll['after_ref']) or
             (len(rows)>0 and poll['before_ref']!=poll['after_ref']))
        raw=canonical(poll).decode()
        with self.store.transaction():
            old=self.db.execute('SELECT payload FROM poll_receipt WHERE poll_ref=?',(poll['poll_ref'],)).fetchone()
            if old:
                need(old==(raw,));return self.summary(replayed=True)
            cursor,last_end,last_observed=self.db.execute('SELECT cursor_ref,query_end,observed FROM poll_head').fetchone()
            need(cursor==poll['before_ref'])
            if last_end is None:need(start==epoch(self.config['initial_query_start_utc']))
            else:need(start<=last_end<=end and observed>=last_observed)
            need(self.db.execute('SELECT COUNT(*) FROM poll_receipt').fetchone()[0]<self.config['maximum_polls'])
            offset=self.db.execute('SELECT next_offset FROM meta').fetchone()[0]
            # Validate even an empty projection against the original bridge.
            prepared=prepare_batch(rows,poll['projection_sha256'],self.config['stream_partition_ref'],
                self.config['endpoint_ref'],self.config['cohort_refs'],offset)
            if rows:
                prepared=attach_source_position(prepared,poll['before_ref'],poll['after_ref'])
                apply_batch(self.store,prepared)
            boundary=int((end-self.config['lateness_seconds'])//300)*300
            self.store.close_windows(utc(boundary))
            self.db.execute('INSERT INTO poll_receipt VALUES(?,?)',(poll['poll_ref'],raw))
            self.db.execute('UPDATE poll_head SET cursor_ref=?,query_end=?,observed=?',
                (poll['after_ref'],end,observed))
            if before_commit is not None:before_commit()
            self.store.before_commit()
        return self.summary(replayed=False)

    def summary(self,replayed=False):
        result=self.store.summary()
        result.update(polls=self.db.execute('SELECT COUNT(*) FROM poll_receipt').fetchone()[0],
            replayed=replayed,real_source_acquisition_verified=False,real_cursor_mapping_verified=False,
            coverage_accepted=False,quality_accepted=False,model_invocations=0,network_writes=0)
        return result
