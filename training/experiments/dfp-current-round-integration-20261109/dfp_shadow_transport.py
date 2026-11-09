"""Bounded DFP shadow sink contract. Injected transport only; no ambient network IO."""
from datetime import datetime, timezone
from dfp_result_adapter import SCHEMA, need, parse, canonical, sha
from adapter_core import reference, stamp, CONTRACT
INDEX='edrxdr-dfp-shadow-v1'
DOC_FIELDS={'schema_version','pipeline_id','endpoint_id','identity','source_mode','delivery_class',
'received_at_utc','scored_at_utc','input_sha256','result_sha256','binding_sha256','model_sha256','observation',
'source_coverage_accepted','detection_quality_accepted','threshold_selected','automated_response_allowed',
'semantic_account_mapping_accepted','physical_endpoint_identity_verified','writer_process_attribution_verified',
'bert_replaced','production_ready'}
SCORE_FIELDS={'window_ref','subject_ref','endpoint_id','feature_contract','window_start_utc','window_end_utc',
'source_mode','record_refs','score','score_semantics','threshold_selected','coverage_accepted',
'detection_quality_accepted','automated_response_allowed','verdict'}
IDENTITY_FIELDS={'contract','run_ref','window_ref','subject_ref','model_sha256','input_sha256','result_sha256'}

def validate(event, *, trusted_models, trusted_binding_sha, now_utc):
    import math
    need(type(event)is dict and set(event)=={'document_id','document'},'EVENT_SCHEMA')
    doc=event['document'];need(type(doc)is dict and set(doc)==DOC_FIELDS,'DOCUMENT_SCHEMA')
    identity=doc['identity'];obs=doc['observation']
    need(type(identity)is dict and set(identity)==IDENTITY_FIELDS,'IDENTITY_SCHEMA')
    need(type(obs)is dict and set(obs)==SCORE_FIELDS,'OBSERVATION_SCHEMA')
    need(doc['schema_version']==identity['contract']==SCHEMA and doc['pipeline_id']=='dfp'
        and doc['endpoint_id']==obs['endpoint_id']=='003','DOCUMENT_SCOPE')
    need(type(trusted_models)is dict and 1<=len(trusted_models)<=32
        and all(reference(k) and reference(v) for k,v in trusted_models.items()),'MODEL_PINS')
    need(reference(trusted_binding_sha) and doc['binding_sha256']==trusted_binding_sha,'BINDING_PIN')
    need(all(reference(identity[k]) for k in IDENTITY_FIELDS-{'contract'}),'IDENTITY_REFERENCE')
    need(event['document_id']==sha(canonical(identity)),'DOCUMENT_ID')
    for k in ('input_sha256','result_sha256','model_sha256'):need(doc[k]==identity[k],'IDENTITY_BINDING')
    for k in ('window_ref','subject_ref'):need(obs[k]==identity[k],'OBSERVATION_BINDING')
    need(trusted_models.get(obs['subject_ref'])==doc['model_sha256'],'ACCOUNT_MODEL_BINDING')
    need(doc['source_mode']==obs['source_mode']=='shadow' and obs['feature_contract']==CONTRACT,'SOURCE_SCOPE')
    need(obs['score_semantics']=='reconstruction-error' and type(obs['score'])in(int,float)
        and math.isfinite(obs['score']) and obs['score']>=0 and obs['verdict'] is None,'NATIVE_LOSS')
    for k in DOC_FIELDS & {'source_coverage_accepted','detection_quality_accepted','threshold_selected',
        'automated_response_allowed','semantic_account_mapping_accepted','physical_endpoint_identity_verified',
        'writer_process_attribution_verified','bert_replaced','production_ready'}:need(doc[k] is False,'NO_PROMOTION')
    for k in ('coverage_accepted','detection_quality_accepted','threshold_selected','automated_response_allowed'):
        need(obs[k] is False,'SCORE_NO_PROMOTION')
    refs=obs['record_refs'];need(type(refs)is list and 1<=len(refs)<=256
        and all(reference(r) for r in refs) and len(refs)==len(set(refs)),'MEMBERSHIP')
    start,end=stamp(obs['window_start_utc']),stamp(obs['window_end_utc'])
    scored,received,now=stamp(doc['scored_at_utc']),stamp(doc['received_at_utc']),stamp(now_utc)
    need(start.microsecond==0 and int(start.timestamp())%300==0 and (end-start).total_seconds()==300,'WINDOW')
    need(end<=scored<=received<=now and (scored-end).total_seconds()<=240,'TIMESTAMP_ORDER')
    expected='fresh-shadow' if (received-end).total_seconds()<=240 else 'historical-shadow'
    need(doc['delivery_class']==expected,'DELIVERY_CLASS')
    if expected=='fresh-shadow':need((now-end).total_seconds()<=240,'STALE_SHADOW_DELIVERY')
    return doc

def deliver(event, send, commit, *, trusted_models, trusted_binding_sha, now_utc):
    """send(method, fixed_path, body) -> (HTTP status, response bytes).
    Upstream provenance validation is required; model pins alone do not authenticate a producer.
    No external request, client or service is created by this module.
    """
    doc=validate(event,trusted_models=trusted_models,trusted_binding_sha=trusted_binding_sha,now_utc=now_utc)
    doc_id=event['document_id']
    # Archive classification cannot become live simply because it was delivered now.
    body=canonical(doc);need(len(body)<=512*1024,'DOCUMENT_BOUND')
    status,raw=send('PUT',f'/{INDEX}/_doc/{doc_id}?refresh=wait_for',body)
    need(type(status)is int and status in (200,201),'SINK_STATUS')
    need(type(raw)is bytes and len(raw)<=64*1024,'ACK_BOUND')
    ack=parse(raw)
    need(type(ack)is dict and ack.get('_id')==doc_id and ack.get('_index')==INDEX
        and ack.get('result') in ('created','updated'),'SINK_IDENTITY_ACK')
    shards=ack.get('_shards')
    need(type(shards)is dict and all(type(shards.get(k))is int for k in ('total','successful','failed'))
        and shards['failed']==0 and shards['successful']>=1 and shards['total']>=shards['successful'],'SINK_SHARD_ACK')
    commit()
    return dict(document_id=doc_id,index=INDEX,acknowledged=True)
