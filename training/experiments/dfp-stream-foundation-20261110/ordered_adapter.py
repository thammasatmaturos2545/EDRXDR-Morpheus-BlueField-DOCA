"""Pure ordered batch preparation. No journal/Kafka/model adapter or execution CLI."""
from observer_bridge import bridge, SCHEMA
from stream_core import digest, HEX, need


def prepare_batch(rows, expected_projection_sha256, stream_partition_ref,
                  endpoint_ref, cohort_refs, start_offset):
    need(type(stream_partition_ref) is str and HEX.fullmatch(stream_partition_ref))
    need(type(start_offset) is int and 0 <= start_offset <= 2**63 - 1001)
    frozen = bridge(rows, expected_projection_sha256, endpoint_ref, cohort_refs)
    source_ref = digest(['dfp-ordered-observer-adapter-1', SCHEMA, stream_partition_ref,
                         endpoint_ref, sorted(cohort_refs)])
    records, evidence = [], []
    for row, proof in zip(frozen['records'], frozen['private_evidence']):
        records.append(dict(row, offset=start_offset + row['offset']))
        evidence.append(dict(proof, adapter_offset=start_offset + proof['adapter_offset']))
    return {'schema': 'dfp-prepared-ordered-batch-1', 'source_ref': source_ref,
            'batch_ref': digest([source_ref, start_offset, expected_projection_sha256]),
            'projection_sha256': expected_projection_sha256,
            'records': records, 'private_evidence': evidence,
            'offset_semantics': 'caller_ordered_delivery_sequence_not_kafka_offset',
            'source_coverage_accepted': False, 'model_binding_verified': False}


def apply_batch(store, prepared):
    # Regenerate the full envelope before this call in a trusted adapter; this
    # helper ensures a prepared batch cannot target another source store.
    need(type(prepared) is dict and prepared.get('schema') == 'dfp-prepared-ordered-batch-1')
    need(prepared.get('source_coverage_accepted') is False and prepared.get('model_binding_verified') is False)
    source = store.db.execute('SELECT source FROM meta').fetchone()[0]
    need(prepared.get('source_ref') == source)
    store.ingest(prepared['records'], prepared['private_evidence'], prepared.get('source_position'))


def attach_source_position(prepared, before_ref, after_ref):
    """Bind safe opaque cursor references, never raw journal cursor strings.

    A real adapter must maintain its own verified cursor-to-reference mapping.
    This function neither reads nor authenticates a real source cursor.
    """
    need(type(before_ref) is str and HEX.fullmatch(before_ref))
    need(type(after_ref) is str and HEX.fullmatch(after_ref) and before_ref != after_ref)
    need(type(prepared) is dict and len(prepared.get('records', [])) > 0)
    start = prepared['records'][0]['offset']
    position = {'before_ref': before_ref, 'after_ref': after_ref,
                'start_offset': start, 'end_offset': start + len(prepared['records'])}
    position['batch_ref'] = digest([prepared['batch_ref'], position, prepared['records'], prepared['private_evidence']])
    return dict(prepared, source_position=position)
