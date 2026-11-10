"""Pure metadata/shape gate, not a model loader or execution grant."""
from copy import deepcopy
from stream_core import FEATURES, CONTRACT, HEX, digest, epoch, need

BINDING_FIELDS = set('schema endpoint_ref subject_ref model_sha256 preprocessing_manifest_sha256 feature_contract feature_order dtype identity_scope'.split())
WINDOW_FIELDS = set('schema_version feature_contract source_ref endpoint_ref subject_ref window_start_utc window_end_utc feature_order features membership_refs window_closed_by_adapter_watermark source_coverage_accepted window_complete score threshold_selected production_ready automated_response_allowed model_invocations observation_id'.split())


def build_request(window, binding, expected_binding_sha256):
    need(type(binding) is dict and set(binding) == BINDING_FIELDS)
    need(type(expected_binding_sha256) is str and HEX.fullmatch(expected_binding_sha256))
    need(digest(binding) == expected_binding_sha256)
    need(binding['schema'] == 'dfp-experimental-model-metadata-binding-1')
    need(binding['identity_scope'] == 'experimental_reference_pair_not_identity_acceptance')
    for k in ('endpoint_ref','subject_ref','model_sha256','preprocessing_manifest_sha256'):
        need(type(binding[k]) is str and HEX.fullmatch(binding[k]))
    need(binding['feature_contract'] == CONTRACT and binding['feature_order'] == list(FEATURES))
    need(binding['dtype'] == 'float64')
    need(type(window) is dict and set(window) == WINDOW_FIELDS and window.get('schema_version') == 'dfp-stream-window-candidate-1')
    need(window.get('feature_contract') == CONTRACT and window.get('feature_order') == list(FEATURES))
    need(window.get('endpoint_ref') == binding['endpoint_ref'] and window.get('subject_ref') == binding['subject_ref'])
    for key in ('source_coverage_accepted','window_complete','threshold_selected','production_ready','automated_response_allowed'):
        need(window.get(key) is False)
    need(window.get('score') is None and type(window.get('model_invocations')) is int and window['model_invocations'] == 0)
    need(window.get('window_closed_by_adapter_watermark') is True)
    start,end = epoch(window['window_start_utc']),epoch(window['window_end_utc'])
    need(start % 300 == 0 and end-start == 300)
    features,refs = window.get('features'),window.get('membership_refs')
    need(type(features) is dict and set(features) == set(FEATURES))
    need(all(type(features[k]) is int and 0 <= features[k] <= 1000000 for k in FEATURES))
    need(type(refs) is list and 1 <= len(refs) <= 256)
    need(all(type(x) is str and HEX.fullmatch(x) for x in refs) and len(set(refs)) == len(refs))
    need(sum(features.values()) == len(refs))
    # Ensure membership/features belong to the core's stable window identity.
    need(type(window.get('source_ref')) is str and HEX.fullmatch(window['source_ref']))
    need(window.get('observation_id') == digest([CONTRACT,window['source_ref'],binding['endpoint_ref'],binding['subject_ref'],int(start)]))
    row = {'schema_version':'dfp-morpheus-window-adapter-draft-1',
           'window_ref':window['observation_id'],'subject_ref':binding['subject_ref'],
           'endpoint_id':'003','feature_contract':CONTRACT,
           'window_start_utc':window['window_start_utc'],'window_end_utc':window['window_end_utc'],
           'source_mode':'synthetic','features':deepcopy(features),'record_refs':list(refs)}
    return {'schema':'dfp-stream-model-request-offline-draft-1','binding_sha256':expected_binding_sha256,
            'model_sha256':binding['model_sha256'],
            'preprocessing_manifest_sha256':binding['preprocessing_manifest_sha256'],
            'input_sha256':digest(row),'input':row,'execution_allowed':False,
            'model_artifact_verified':False,'account_identity_verified':False,
            'physical_endpoint_identity_verified':False,'threshold_selected':False,
            'production_ready':False,'automated_response_allowed':False}
