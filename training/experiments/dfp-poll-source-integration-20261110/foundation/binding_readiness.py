"""Read-only metadata consistency. Never opens keys, datasets or model weights."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from existing_projection import ROOT, DB_SHA, RECEIPT_SHA, checked_file, rows_from_snapshot, sidecars, pairs
from stream_core import FEATURES, CONTRACT, HEX, need

BINDING = Path('/mnt/nexus-copilot-mQTssj/dfp-model-binding-ypgy8kyc/binding-private.json')
BINDING_SHA = '81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d'
ADAPTER = PurePosixPath('/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-cpu-adapter-RMNy70Z4')
WORK = PurePosixPath('/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd')
CODE = PurePosixPath('/mnt/nexus-copilot-mQTssj/dfp-cpu-development-UGfTPw89/dfp-auth-cpu-development')
MANIFEST_SHA = 'a32c517170fbf364581d65277ed9dc13ce497d1a1bd06b6b5a91c90e21183cc0'
IMAGE = 'sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e'


def validate_metadata(binding, observed_subjects):
    need(type(binding) is dict and binding.get('schema') == 'dfp-existing-cpu-model-binding-1')
    need(binding.get('endpoint_id') == '003' and binding.get('feature_contract') == CONTRACT)
    need(binding.get('ordered_features') == list(FEATURES) and binding.get('dtype') == 'float64')
    need(binding.get('training_allowed') is False and binding.get('automated_response_allowed') is False)
    need(type(binding.get('existing_container')) is dict and binding['existing_container'].get('image') == IMAGE)
    files, models = binding.get('checked_files'), binding.get('models')
    need(type(files) is dict and 5 <= len(files) <= 110)
    for name, expected in files.items():
        need(type(name) is str)
        p = PurePosixPath(name)
        need(p.is_absolute() and '..' not in p.parts and any(p.is_relative_to(root) for root in (ADAPTER,WORK,CODE)))
        need(type(expected) is str and HEX.fullmatch(expected))
    need(type(models) is list and len(models) == 2)
    subjects, paths = set(), set()
    for model in models:
        need(type(model) is dict and set(model) == {'subject_ref','model_path','model_sha256','bytes','artifact_path_ref'})
        for key in ('subject_ref','model_sha256','artifact_path_ref'):
            need(type(model[key]) is str and HEX.fullmatch(model[key]))
        need(type(model['model_path']) is str)
        p = PurePosixPath(model['model_path'])
        need(p.is_relative_to(WORK) and '..' not in p.parts and p.suffix in ('.pkl','.pickle'))
        need(files.get(str(p)) == model['model_sha256'])
        need(type(model['bytes']) is int and 0 < model['bytes'] <= 128*1024*1024)
        need(model['subject_ref'] not in subjects and str(p) not in paths)
        subjects.add(model['subject_ref']); paths.add(str(p))
    need(type(observed_subjects) is set and len(observed_subjects) <= 32)
    need(all(type(x) is str and HEX.fullmatch(x) for x in observed_subjects))
    matched = observed_subjects & subjects
    return {'status': 'REFERENCE_METADATA_MATCH_NOT_ARTIFACT_OR_IDENTITY_ACCEPTANCE' if observed_subjects and matched == observed_subjects else 'REFERENCE_MAPPING_GAP',
            'observed_subject_count': len(observed_subjects),'bound_model_count':len(models),
            'matching_observed_model_pairs':len(matched),'unmatched_observed_subjects':len(observed_subjects-subjects),
            'bound_models_not_observed':len(subjects-observed_subjects),
            'declared_dtype_and_feature_order_match':True,'model_artifact_hashes_verified':False,
            'persisted_scaler_parameters_verified':False,'account_identity_accepted':False,
            'physical_endpoint_identity_verified':False,'execution_authorized':False}


def checked_code(path, expected):
    # Exact metadata hash pins permit source code only. Never follow arbitrary
    # checked_files entries to .pkl/.jsonl/.key or private account review files.
    need(path.suffix == '.py' or path == Path(str(ADAPTER/'source-manifest.json')))
    need(path.resolve() == path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        import stat
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_uid == os.getuid())
        need(stat.S_IMODE(before.st_mode) & 0o022 == 0 and before.st_size <= 1024*1024)
        with os.fdopen(os.dup(fd),'rb') as f: raw = f.read(1024*1024+1)
        after = os.fstat(fd)
        need((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns) ==
             (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns))
        need(hashlib.sha256(raw).hexdigest() == expected)
        return raw
    finally: os.close(fd)


def inspect():
    need(os.name == 'posix' and hasattr(os,'O_NOFOLLOW'))
    for p in (ROOT,BINDING): need(p.resolve() == p)
    sidecars()
    source = checked_file(ROOT/'observations-private.sqlite', DB_SHA,8*1024*1024)
    checked_file(ROOT/'receipt.json', RECEIPT_SHA,16384)
    raw = checked_file(BINDING,BINDING_SHA,2*1024*1024)
    def reject(_): raise ValueError('NONFINITE_BINDING')
    binding = json.loads(raw, object_pairs_hook=pairs, parse_constant=reject)
    rows = rows_from_snapshot(source,wal_snapshot_verified=True)
    subjects = {r['subject_ref'] for r in rows if r.get('status') == 'candidate_mapping_only_not_scored' and r.get('subject_ref') is not None}
    report = validate_metadata(binding,subjects)
    count = 0
    for name, expected in binding['checked_files'].items():
        p = Path(name)
        if p.suffix == '.py':
            checked_code(p,expected); count += 1
    need(count > 0)
    checked_code(Path(str(ADAPTER/'source-manifest.json')),MANIFEST_SHA)
    # Recheck source content after metadata comparisons. No key/weight access.
    sidecars()
    checked_file(ROOT/'observations-private.sqlite',DB_SHA,8*1024*1024)
    checked_file(ROOT/'receipt.json',RECEIPT_SHA,16384)
    checked_file(BINDING,BINDING_SHA,2*1024*1024)
    report.update(source_db_sha256=DB_SHA,binding_sha256=BINDING_SHA,
                  cpu_source_manifest_sha256=MANIFEST_SHA,source_code_hashes_verified=count,
                  model_weights_or_keys_read=False,model_invocations=0,
                  dataset_or_source_modified=False,private_files_written=False,
                  new_observer_started=False,training_performed=False,gpu_used=False,
                  source_coverage_accepted=False,quality_accepted=False,
                  threshold_selected=False,bert_replaced=False,automated_response_allowed=False)
    return report


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--check-binding-metadata',action='store_true');args=p.parse_args()
    try:
        print(json.dumps(inspect() if args.check_binding_metadata else {'status':'PREVIEW_ONLY_NO_PRIVATE_READS'},sort_keys=True))
    except Exception as e:
        print(json.dumps({'status':'BINDING_METADATA_CHECK_STOP','exception_type':type(e).__name__,
                          'details_withheld':True,'automatic_retry':False}))
        raise SystemExit(1)
