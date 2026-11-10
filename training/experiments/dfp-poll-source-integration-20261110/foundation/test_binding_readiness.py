import copy
import unittest
from pathlib import Path
from unittest.mock import patch
from binding_readiness import validate_metadata, checked_code, WORK, CODE, IMAGE
from stream_core import FEATURES, CONTRACT


def metadata():
    models=[dict(subject_ref=s*64,model_path=str(WORK/(s+'.pkl')),model_sha256=h*64,
                 bytes=1000,artifact_path_ref='a'*64) for s,h in [('b','d'),('c','e')]]
    files={m['model_path']:m['model_sha256'] for m in models}
    files.update({str(CODE/(n+'.py')):'f'*64 for n in ('worker','protocol','backend')})
    return dict(schema='dfp-existing-cpu-model-binding-1',endpoint_id='003',feature_contract=CONTRACT,
                ordered_features=list(FEATURES),dtype='float64',training_allowed=False,
                automated_response_allowed=False,existing_container={'image':IMAGE},models=models,checked_files=files)


class BindingTests(unittest.TestCase):
    def test_two_observed_refs_match_declared_models_without_acceptance(self):
        b=metadata();before=copy.deepcopy(b);report=validate_metadata(b,{'b'*64,'c'*64})
        self.assertEqual(b,before);self.assertEqual(report['matching_observed_model_pairs'],2)
        self.assertFalse(report['model_artifact_hashes_verified']);self.assertFalse(report['persisted_scaler_parameters_verified'])
        self.assertFalse(report['execution_authorized'])

    def test_unmatched_and_empty_observation_are_gaps(self):
        for subjects in ({'b'*64,'f'*64},set()):
            self.assertEqual(validate_metadata(metadata(),subjects)['status'],'REFERENCE_MAPPING_GAP')

    def test_duplicate_subject_or_model_path_rejected(self):
        b=metadata();b['models'][1]['subject_ref']=b['models'][0]['subject_ref']
        with self.assertRaises(ValueError):validate_metadata(b,{'b'*64})
        b=metadata();b['models'][1]['model_path']=b['models'][0]['model_path'];b['models'][1]['model_sha256']=b['models'][0]['model_sha256']
        with self.assertRaises(ValueError):validate_metadata(b,{'b'*64})

    def test_wrong_model_digest_declaration_rejected(self):
        b=metadata();b['models'][0]['model_sha256']='9'*64
        with self.assertRaises(ValueError):validate_metadata(b,{'b'*64})

    def test_feature_order_dtype_and_scope_rejected(self):
        for key,value in [('ordered_features',list(reversed(FEATURES))),('dtype','float32'),
                          ('endpoint_id','004'),('training_allowed',True),('automated_response_allowed',True)]:
            b=metadata();b[key]=value
            with self.assertRaises(ValueError):validate_metadata(b,{'b'*64})

    def test_foreign_artifact_roots_rejected(self):
        b=metadata();b['checked_files']['/tmp/foreign.py']='a'*64
        with self.assertRaises(ValueError):validate_metadata(b,{'b'*64})

    def test_weights_key_dataset_not_opened_by_source_checker(self):
        for name in ('model.pkl','source-refs-private.key','dataset-private.jsonl','plan.json'):
            with patch('binding_readiness.os.open') as opened:
                with self.assertRaises(ValueError):checked_code(Path('/tmp')/name,'a'*64)
                opened.assert_not_called()

    def test_private_refs_and_model_paths_not_in_aggregate(self):
        import json
        b=metadata();text=json.dumps(validate_metadata(b,{'b'*64,'c'*64}))
        self.assertNotIn('b'*64,text)
        self.assertNotIn(str(WORK),text)


if __name__=='__main__':unittest.main(verbosity=2)
