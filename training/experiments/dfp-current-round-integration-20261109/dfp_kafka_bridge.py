"""Pure one-record Kafka-to-sink bridge. No Kafka imports or ambient network IO."""
from dfp_result_adapter import parse,sha,need
from dfp_shadow_transport import deliver
TOPIC='morpheus-dfp-shadow-v1'

def process_record(record, *, expected, send, commit, trusted_models, trusted_binding_sha, now_utc):
    need(type(expected)is dict and set(expected)=={'topic','partition','offset','payload_sha256','document_id'},'EXPECTED_SOURCE_SCHEMA')
    need(expected['topic']==TOPIC and type(expected['partition'])is int and expected['partition']==0
        and type(expected['offset'])is int and expected['offset']>=0,'EXPECTED_SOURCE_SCOPE')
    need(type(record)is dict and set(record)=={'topic','partition','offset','key','value'},'KAFKA_RECORD_SCHEMA')
    need(record['topic']==expected['topic'] and type(record['partition'])is int and record['partition']==expected['partition']
        and type(record['offset'])is int and record['offset']==expected['offset'],'BROKER_SOURCE_MISMATCH')
    raw=record['value']
    need(type(raw)is bytes and len(raw)<=512*1024 and sha(raw)==expected['payload_sha256'],'PAYLOAD_PIN')
    need(record['key']==expected['document_id'].encode('ascii'),'MESSAGE_KEY')
    event=parse(raw)
    need(event['document_id']==expected['document_id'],'PAYLOAD_DOCUMENT_ID')
    acknowledged=[]
    def source_commit():
        commit(expected['topic'],expected['partition'],expected['offset']+1)
        acknowledged.append(True)
    result=deliver(event,send,source_commit,trusted_models=trusted_models,
        trusted_binding_sha=trusted_binding_sha,now_utc=now_utc)
    need(acknowledged==[True],'OFFSET_COMMIT_UNCONFIRMED')
    return dict(result,source_offset=expected['offset'],next_offset=expected['offset']+1)
