"""Pure DFP result-to-document adapter; no model, network, key or journal IO."""
from datetime import datetime, timezone
import hashlib, json
from contract_checks import verify_result
from adapter_core import reference, stamp

SCHEMA='dfp-shadow-observation-1'

def need(ok, code):
    if not ok: raise ValueError(code)
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(v):return hashlib.sha256(v).hexdigest()
def parse(raw):
    need(type(raw)is bytes and len(raw)<=2*1024*1024,'INPUT_BOUND')
    def pairs(items):
        result={}
        for k,v in items:
            need(k not in result,'DUPLICATE_JSON_KEY');result[k]=v
        return result
    def reject(_):raise ValueError('NONFINITE_JSON')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=reject)

def adapt(input_raw,result_raw,*,expected_input_sha,expected_result_sha,
          expected_binding_sha,model,received_at_utc):
    """Pins/model are supplied by the trusted operator adapter, never browser input.
    Historical import validates at saved scoring time, and stays explicitly historical.
    Freshness is an engineering routing bound, not source/quality acceptance.
    """
    need(all(reference(v) for v in (expected_input_sha,expected_result_sha,expected_binding_sha)),'EXTERNAL_PINS_REQUIRED')
    need(type(model)is dict and set(model)=={'subject_ref','sha256'}
         and all(reference(v) for v in model.values()),'MODEL_DESCRIPTOR')
    need(type(input_raw)is bytes and type(result_raw)is bytes,'BYTE_INPUT_REQUIRED')
    need(sha(input_raw)==expected_input_sha and sha(result_raw)==expected_result_sha,'PIN_MISMATCH')
    bundle,result=parse(input_raw),parse(result_raw)
    received=stamp(received_at_utc)
    scored=stamp(result['scored_at_utc'])
    # Reuse the original contract, including exact schemas, memberships and parity tolerance.
    verify_result(result,bundle,model,expected_input_sha,expected_binding_sha,scored)
    need(received>=scored,'RECEIVED_BEFORE_SCORED')
    end=stamp(bundle['window']['window_end_utc'])
    age=(received-end).total_seconds()
    delivery='fresh-shadow' if age<=240 else 'historical-shadow'
    identity=dict(contract=SCHEMA,run_ref=result['run_ref'],
        window_ref=result['score']['window_ref'],subject_ref=model['subject_ref'],
        model_sha256=model['sha256'],input_sha256=expected_input_sha,result_sha256=expected_result_sha)
    body=dict(schema_version=SCHEMA,pipeline_id='dfp',endpoint_id='003',
        identity=identity,source_mode='shadow',delivery_class=delivery,
        received_at_utc=received.isoformat().replace('+00:00','Z'),
        scored_at_utc=scored.isoformat().replace('+00:00','Z'),
        input_sha256=expected_input_sha,result_sha256=expected_result_sha,binding_sha256=expected_binding_sha,
        model_sha256=model['sha256'],observation=result['score'],
        source_coverage_accepted=False,detection_quality_accepted=False,threshold_selected=False,
        automated_response_allowed=False,semantic_account_mapping_accepted=False,
        physical_endpoint_identity_verified=False,writer_process_attribution_verified=False,
        bert_replaced=False,production_ready=False)
    # received_at is deliberately outside document identity; exact retries update the same document.
    return dict(document_id=sha(canonical(identity)),document=body)

def index_then_commit(event,write,commit):
    """Trusted in-process event only. No transport implementation or ambient client.
    write must synchronously report an acknowledged document identity.
    Failure/uncertainty never commits the source offset.
    """
    need(type(event)is dict and set(event)=={'document_id','document'},'EVENT_SCHEMA')
    doc=event['document'];need(doc['schema_version']==SCHEMA,'EVENT_CONTRACT')
    need(event['document_id']==sha(canonical(doc['identity'])),'EVENT_IDENTITY')
    need(doc['automated_response_allowed'] is False and doc['production_ready'] is False,'NO_PROMOTION')
    ack=write(event['document_id'],json.loads(canonical(doc)))
    need(type(ack)is dict and set(ack)=={'document_id','acknowledged'}
        and ack['document_id']==event['document_id'] and ack['acknowledged'] is True,'SINK_ACK_REQUIRED')
    commit()
