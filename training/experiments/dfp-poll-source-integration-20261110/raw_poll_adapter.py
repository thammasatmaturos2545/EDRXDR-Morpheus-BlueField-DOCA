"""Raw-byte to normalized-poll bridge for trusted in-process OFFLINE tests.

Does not execute journalctl, read keys/files, resume a journal cursor, score,
publish or install services. A future acquisition adapter must attest the call.
"""
import hashlib,json,re
from datetime import datetime,timezone
from store import ALLOWED,SCHEMA,mac,program_of,decode_pairs,project,normalize
from journal_core import token
from stream_core import canonical,digest,epoch,need,utc
from poll_transaction import seal_poll

ENDPOINT_NAMESPACE='agent003-private-candidate-source-not-physical-identity'
ACCOUNT_NAMESPACE='linux-account-namespace-unverified'

class RawPollAdapter:
    def __init__(self,poller):
        self.poller=poller;self.store=poller.store;self.db=self.store.db
        with self.store.transaction():
            existing=self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='raw_identity'").fetchone()
            if not existing:need(self.db.execute('SELECT COUNT(*) FROM poll_receipt').fetchone()[0]==0)
            self.db.execute('CREATE TABLE IF NOT EXISTS raw_identity(event_ref TEXT PRIMARY KEY,fingerprint TEXT NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS raw_poll_receipt(request_ref TEXT PRIMARY KEY,payload TEXT NOT NULL)')
            self.store.before_commit()

    def apply(self,raw,*,key,query_start_utc,query_end_utc,observed_at_utc,
              expected_boot,acquisition,before_commit=None):
        need(type(key)is bytes and len(key)==32)
        need(type(raw)is bytes and len(raw)<=16*1024*1024)
        lines=raw.splitlines();need(len(lines)<=1000)
        need(type(acquisition)is dict and set(acquisition)=={'success','stderr_clean','truncated'})
        need(acquisition['success']is True and acquisition['stderr_clean']is True and acquisition['truncated']is False)
        need(type(expected_boot)is str and re.fullmatch('[a-f0-9]{32}',expected_boot))
        need(self.poller.config['boot_ref']==mac(key,'raw_poll_boot',expected_boot))
        need(self.poller.config['endpoint_ref']==token(key,'endpoint',ENDPOINT_NAMESPACE))
        start,end,observed=map(epoch,(query_start_utc,query_end_utc,observed_at_utc))
        need(0<end-start<=self.poller.config['maximum_query_seconds'] and end<=observed)
        snapshot=hashlib.sha256(raw).hexdigest()
        request=dict(schema='dfp-raw-poll-checksum-offline-1',snapshot_sha256=snapshot,
            query_start_utc=utc(start),query_end_utc=utc(end),observed_at_utc=utc(observed),
            boot_ref=self.poller.config['boot_ref'],acquisition=dict(acquisition))
        request_ref=digest(request)
        with self.store.transaction():
            need(self.db.execute('SELECT payload FROM poll_scope WHERE id=1').fetchone()==(canonical(self.poller.config).decode(),))
            need(self.db.execute('SELECT COUNT(*) FROM raw_poll_receipt').fetchone()[0]==self.db.execute('SELECT COUNT(*) FROM poll_receipt').fetchone()[0])
            old=self.db.execute('SELECT payload FROM raw_poll_receipt WHERE request_ref=?',(request_ref,)).fetchone()
            if old:
                receipt=json.loads(old[0]);need(receipt['request']==request)
                need(self.db.execute('SELECT COUNT(*) FROM poll_receipt WHERE poll_ref=?',(receipt['poll_ref'],)).fetchone()[0]==1)
                return dict(receipt['counts'],replayed=True,model_invocations=0,network_writes=0)
            records=[];occurrences=[];seen={};existing_count=0;new_count=0
            for index,line in enumerate(lines,1):
                need(len(line)<=262144)
                def invalid_constant(value):raise ValueError('NONFINITE_SOURCE_JSON')
                item=json.loads(line,object_pairs_hook=decode_pairs,parse_constant=invalid_constant)
                need(type(item)is dict and set(item)<=ALLOWED|{'MESSAGE'})
                cursor,boot,ts=(item.get(k) for k in ('__CURSOR','_BOOT_ID','__REALTIME_TIMESTAMP'))
                need(type(cursor)is str and 1<=len(cursor)<=2048 and all(32<=ord(c)<127 for c in cursor))
                need(boot==expected_boot and type(ts)is str and ts.isdecimal())
                when=datetime.fromtimestamp(int(ts)/1000000,timezone.utc)
                # The inherited query is inclusive; an upper-boundary row stops
                # this whole candidate poll. It is never silently discarded.
                need(start<=when.timestamp()<end)
                identity=mac(key,'journal_record',boot,cursor);fingerprint=mac(key,'payload',item)
                occurrences.append(dict(query_row=index,event_ref=identity,fingerprint=fingerprint))
                if identity in seen:
                    need(seen[identity]==fingerprint)
                    continue
                seen[identity]=fingerprint
                previous=self.db.execute('SELECT fingerprint FROM raw_identity WHERE event_ref=?',(identity,)).fetchone()
                if previous:need(previous==(fingerprint,));existing_count+=1
                else:
                    self.db.execute('INSERT INTO raw_identity VALUES(?,?)',(identity,fingerprint));new_count+=1
                projection=project(item.get('MESSAGE'),program_of(item))
                record=dict(source_capture_sha256=snapshot,source_row=index,event_time_utc=when.isoformat(),
                    endpoint_namespace=ENDPOINT_NAMESPACE,account_namespace=ACCOUNT_NAMESPACE,projection=projection)
                try:normal=normalize(record,key)
                except ValueError:
                    normal=dict(status='unscored',reason='invalid_projection_or_ip',event_kind=None,
                        subject_ref=None,actor_ref=None,target_ref=None,attempt_ref=None,source_ip_ref=None,subject_role=None)
                if normal['subject_ref'] is not None and normal['subject_ref'] not in self.poller.config['cohort_refs']:
                    normal=dict(normal,status='unscored',reason='account_outside_reviewed_cohort',
                        subject_ref=None,actor_ref=None,target_ref=None,attempt_ref=None,source_ip_ref=None)
                safe=dict(schema_version=SCHEMA,journal_record_ref=identity,event_time_utc=when.isoformat(),
                    poll_observed_at_utc=utc(observed),query_snapshot_sha256=snapshot,query_row=index,
                    **{k:normal[k] for k in ('status','reason','event_kind','subject_role','subject_ref','actor_ref','target_ref','attempt_ref','source_ip_ref')},
                    model_scored=False,window_complete=False,source_coverage_accepted=False,training_eligible=False,
                    identity_scope='bounded_journal_observation_candidate_not_legacy_event_uid')
                records.append(safe)
            before=self.db.execute('SELECT cursor_ref FROM poll_head').fetchone()[0]
            # A logical delivery checkpoint, NOT journal --after-cursor state.
            after=mac(key,'raw_poll_delivery_checkpoint',before,request_ref) if records else before
            poll=seal_poll(dict(schema='dfp-normalized-poll-offline-1',before_ref=before,after_ref=after,
                boot_ref=self.poller.config['boot_ref'],query_start_utc=utc(start),query_end_utc=utc(end),observed_at_utc=utc(observed),
                acquisition_success=True,stderr_clean=True,truncated=False,query_snapshot_sha256=snapshot,
                rows=records,projection_sha256=digest(records)))
            self.poller.apply(poll)
            counts=dict(returned_rows=len(lines),unique_rows_in_poll=len(records),
                repeated_occurrences_in_poll=len(lines)-len(records),previously_seen_unique_rows=existing_count,
                new_unique_rows=new_count,candidate_rows=sum(r['status']=='candidate_mapping_only_not_scored' for r in records),
                unscored_rows=sum(r['status']=='unscored' for r in records))
            need(counts['returned_rows']==counts['unique_rows_in_poll']+counts['repeated_occurrences_in_poll'])
            need(counts['unique_rows_in_poll']==new_count+existing_count)
            receipt=dict(request=request,poll_ref=poll['poll_ref'],counts=counts,occurrences=occurrences,
                cursor_semantics='logical_delivery_checkpoint_not_journal_resume',
                real_acquisition_verified=False,source_coverage_accepted=False,quality_accepted=False)
            self.db.execute('INSERT INTO raw_poll_receipt VALUES(?,?)',(request_ref,canonical(receipt).decode()))
            if before_commit is not None:before_commit()
            self.store.before_commit()
        return dict(counts,replayed=False,model_invocations=0,network_writes=0)

    def summary(self):
        return dict(self.poller.summary(),
            raw_source_identities=self.db.execute('SELECT COUNT(*) FROM raw_identity').fetchone()[0],
            raw_poll_receipts=self.db.execute('SELECT COUNT(*) FROM raw_poll_receipt').fetchone()[0],
            cursor_semantics='logical_delivery_checkpoint_not_journal_resume',
            real_acquisition_verified=False,raw_messages_persisted=False,raw_cursors_persisted=False)
