import copy
import unittest
from model_request import build_request
from stream_core import FEATURES, CONTRACT, Stream, digest
from test_stream_core import record
from reference_adapter_contract import validate_batch, score_batch


def window():
    s=Stream(':memory:','c'*64)
    try:
        s.ingest([record()]);s.close_windows('2026-11-10T00:05:00Z')
        return s.pending()[0]
    finally:s.close()


def binding():
    return dict(schema='dfp-experimental-model-metadata-binding-1',endpoint_ref='a'*64,
        subject_ref='b'*64,model_sha256='d'*64,preprocessing_manifest_sha256='e'*64,
        feature_contract=CONTRACT,feature_order=list(FEATURES),dtype='float64',
        identity_scope='experimental_reference_pair_not_identity_acceptance')


class ModelRequestTests(unittest.TestCase):
    def test_existing_adapter_shape_compatible_without_execution(self):
        w,b=window(),binding();old=copy.deepcopy([w,b])
        request=build_request(w,b,digest(b))
        validate_batch([request['input']],b['subject_ref'])
        self.assertEqual([w,b],old)
        self.assertFalse(request['execution_allowed']);self.assertFalse(request['model_artifact_verified'])

    def test_wrong_account_endpoint_model_pin_rejected(self):
        w,b=window(),binding()
        for field in ('subject_ref','endpoint_ref'):
            changed=dict(b,**{field:'f'*64})
            with self.assertRaises(ValueError):build_request(w,changed,digest(changed))
        with self.assertRaises(ValueError):build_request(w,dict(b,model_sha256='f'*64),digest(b))

    def test_reordered_features_and_dtype_rejected(self):
        for field,value in [('feature_order',list(reversed(FEATURES))),('dtype','float32')]:
            b=dict(binding(),**{field:value})
            with self.assertRaises(ValueError):build_request(window(),b,digest(b))

    def test_missing_preprocessing_binding_rejected(self):
        b=binding();del b['preprocessing_manifest_sha256']
        with self.assertRaises(ValueError):build_request(window(),b,digest(b))

    def test_unknown_raw_fields_and_promotions_rejected(self):
        b=binding()
        for w in (dict(window(),full_log='PRIVATE'),dict(window(),production_ready=True)):
            with self.assertRaises(ValueError):build_request(w,b,digest(b))

    def test_feature_membership_mismatch_rejected(self):
        w,b=window(),binding();w['features']['sudo_invocation']=1
        with self.assertRaises(ValueError):build_request(w,b,digest(b))

    def test_zero_and_above_one_are_not_clipped_by_reference_adapter(self):
        b=binding();request=build_request(window(),b,digest(b))
        for number in (0.0,175.59):
            result=score_batch([request['input']],b['subject_ref'],lambda matrix:[number],score_semantics='synthetic-test-value')
            self.assertEqual(result[0]['score'],number)
            self.assertEqual(result[0]['score_semantics'],'synthetic-test-value')
            self.assertIsNone(result[0]['verdict'])
        # The callback above is a test double, not Morpheus/model inference.


if __name__=='__main__':unittest.main(verbosity=2)
