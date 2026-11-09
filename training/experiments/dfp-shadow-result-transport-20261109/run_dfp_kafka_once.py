"""Bounded one-record internal transport. No model, journal or key reads."""
from pathlib import Path
from datetime import datetime,timezone
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import argparse,hashlib,json,logging,os,sys,time
from dfp_result_adapter import parse,canonical,sha,need
from dfp_shadow_transport import validate,INDEX
from dfp_kafka_bridge import process_record,TOPIC
logging.disable(logging.CRITICAL)
os.umask(0o077)
parser=argparse.ArgumentParser()
parser.add_argument('--execute-one',action='store_true')
parser.add_argument('--plan-sha256',required=True)
args=parser.parse_args()
need(args.execute_one,'EXECUTION_FLAG_REQUIRED')
phase='plan_validation'
producer=consumer=None
try:
    raw=Path('/plan/plan-private.json').read_bytes();need(sha(raw)==args.plan_sha256,'PLAN_PIN')
    plan=parse(raw)
    need(plan['schema']=='dfp-one-record-kafka-delivery-plan-1' and plan['topic']==TOPIC
        and plan['index']==INDEX and plan['event']['document']['delivery_class']=='historical-shadow','PLAN_SCOPE')
    for name,digest in plan['source_sha256'].items():
        need(Path(name).name==name and sha((Path('/code')/name).read_bytes())==digest,'SOURCE_PIN')
    event=plan['event'];payload=canonical(event)
    need(sha(payload)==plan['payload_sha256'],'PAYLOAD_PIN')
    validate(event,trusted_models=plan['trusted_models'],trusted_binding_sha=plan['trusted_binding_sha'],
        now_utc=datetime.now(timezone.utc).isoformat())
    out=Path('/output')
    with (out/'attempt-private.json').open('x') as f:
        json.dump({'plan_sha256':args.plan_sha256,'started_at_utc':datetime.now(timezone.utc).isoformat()},f)
        f.flush();os.fsync(f.fileno())
    def http(method,path,body=None):
        need(path.startswith('/'+INDEX+'/'),'SINK_PATH')
        req=Request('http://edrxdr-opensearch:9200'+path,data=body,method=method,
            headers={'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=20) as response:
                raw=response.read(65537);need(len(raw)<=65536,'HTTP_RESPONSE_BOUND')
                return response.status,raw
        except HTTPError as e:return e.code,e.read(65537)
    phase='existing_document_readback'
    code,raw=http('GET',f'/{INDEX}/_doc/{event["document_id"]}')
    saved=parse(raw)
    need(code==200 and saved.get('_id')==event['document_id'] and saved.get('_source')==event['document'],'EXISTING_DOCUMENT_MISMATCH')
    phase='kafka_import'
    from kafka import KafkaProducer,KafkaConsumer,TopicPartition
    from kafka.structs import OffsetAndMetadata
    producer=KafkaProducer(bootstrap_servers=['edrxdr-kafka:29092'],acks='all',retries=0,
        max_block_ms=15000,request_timeout_ms=15000,api_version_auto_timeout_ms=10000,
        max_request_size=600000)
    phase='topic_metadata'
    need(producer.partitions_for(TOPIC)=={0},'TOPIC_PARTITION_SCOPE')
    phase='produce_exact_one'
    ack=producer.send(TOPIC,key=event['document_id'].encode('ascii'),value=payload,partition=0).get(timeout=25)
    need(ack.topic==TOPIC and ack.partition==0 and type(ack.offset)is int and ack.offset>=0,'PRODUCER_ACK')
    expected=dict(topic=TOPIC,partition=0,offset=ack.offset,payload_sha256=sha(payload),document_id=event['document_id'])
    with (out/'broker-ack-private.json').open('x') as f:
        json.dump(expected,f);f.flush();os.fsync(f.fileno())
    phase='consume_assigned_acked_offset'
    group='edrxdr-dfp-shadow-'+args.plan_sha256[:16]
    consumer=KafkaConsumer(bootstrap_servers=['edrxdr-kafka:29092'],group_id=group,
        enable_auto_commit=False,allow_auto_create_topics=False,auto_offset_reset='none',
        max_poll_records=1,request_timeout_ms=20000,session_timeout_ms=10000)
    tp=TopicPartition(TOPIC,0);consumer.assign([tp]);consumer.seek(tp,ack.offset)
    received=None;deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        batch=consumer.poll(timeout_ms=1000,max_records=1)
        records=[r for rs in batch.values() for r in rs]
        need(len(records)<=1,'CONSUMER_BATCH_BOUND')
        if records:received=records[0];break
    need(received is not None,'CONSUMER_DEADLINE')
    def commit(topic,partition,next_offset):
        need((topic,partition,next_offset)==(TOPIC,0,ack.offset+1),'COMMIT_SCOPE')
        try:metadata=OffsetAndMetadata(next_offset,'')
        except TypeError:metadata=OffsetAndMetadata(next_offset,'',-1)
        consumer.commit({tp:metadata})
        need(consumer.committed(tp)==next_offset,'COMMIT_READBACK')
    phase='sink_ack_then_commit'
    result=process_record(dict(topic=received.topic,partition=received.partition,offset=received.offset,
        key=received.key,value=received.value),expected=expected,send=http,commit=commit,
        trusted_models=plan['trusted_models'],trusted_binding_sha=plan['trusted_binding_sha'],
        now_utc=datetime.now(timezone.utc).isoformat())
    phase='sink_exact_readback'
    code,raw=http('GET',f'/{INDEX}/_doc/{event["document_id"]}')
    need(code==200 and parse(raw).get('_source')==event['document'],'READBACK_MISMATCH')
    report=dict(status='DFP_ONE_RECORD_KAFKA_SINK_COMMIT_PASS',topic=TOPIC,index=INDEX,
        produced_records=1,consumed_records=1,broker_offset=ack.offset,committed_next_offset=result['next_offset'],
        exact_source_payload_verified=True,sink_ack_and_readback_verified=True,delivery_class='historical-shadow',
        consumer_group=group,new_model_calls=0,legacy_topic_or_group_modified=False,service_changed=False,
        continuous_pipeline_deployed=False,automated_response_enabled=False)
    with (out/'summary.json').open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))
except Exception as e:
    print(json.dumps(dict(status='STOP_DFP_KAFKA_DELIVERY',phase=phase,error_type=type(e).__name__,
        private_details_suppressed=True,no_automatic_retry=True)))
    raise SystemExit(1)
finally:
    if consumer is not None:
        try:consumer.close(autocommit=False)
        except Exception:pass
    if producer is not None:
        try:producer.close(timeout=5)
        except Exception:pass
