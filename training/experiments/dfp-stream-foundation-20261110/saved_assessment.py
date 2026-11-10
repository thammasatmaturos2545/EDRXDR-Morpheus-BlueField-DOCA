"""Assess already saved frozen scores; no model, raw source, threshold or live IO."""
import json
import math
import os
from pathlib import Path
import statistics
import tempfile
from datetime import datetime, timezone, timedelta
from binding_readiness import BINDING, BINDING_SHA
from existing_projection import DB_SHA, OUTPUT_PARENT, checked_file, pairs
from stream_core import FEATURES, canonical, digest, epoch, need
from frozen_cpu_contract import validate_plan, validate_report, validate_scores
from training_reference_contract import validate_rows, cohorts

SCORE_ROOT=Path('/mnt/nexus-copilot-mQTssj/dfp-frozen-observer-cpu-wxds3d05')
REPORT_SHA='f04fafdb85001f90483d3f8274b8740f85e7b89b47980633ea25fc826b3c1d91'
INPUT_SHA='993ecab8af1cd00528dedaa316f0278060311e7251c7424f64fca3216331c867'
TRAIN=Path('/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd/dataset-private.jsonl')
TRAIN_SHA='5615d7907ccbc5a5efb9fdcaed547f08645f35eb1f41a6a498ff8562e9db499c'
SCORE_FIELDS=set('observation_id subject_ref model_sha256 window_start_utc window_end_utc membership_refs score score_semantics delivery_class coverage_accepted quality_accepted threshold_selected automated_response_allowed verdict'.split())


def assess(windows,scores,training,binding,worker_report):
    need(type(windows) is list and type(scores) is list and len(windows)==len(scores)==62)
    groups=cohorts(training)
    need(set(groups)=={m['subject_ref'] for m in binding['models']})
    by_id={r['observation_id']:r for r in windows};need(len(by_id)==62)
    model_hash={m['subject_ref']:m['model_sha256'] for m in binding['models']}
    seen=set();score_map={}
    for score in scores:
        need(type(score) is dict and set(score)==SCORE_FIELDS)
        ident=score['observation_id'];need(ident in by_id and ident not in seen);seen.add(ident)
        w=by_id[ident]
        for k in ('subject_ref','window_start_utc','window_end_utc','membership_refs'):need(score[k]==w[k])
        need(score['model_sha256']==model_hash[w['subject_ref']])
        need(score['score_semantics']=='mean_squared_reconstruction_error_transformed_numeric_features')
        need(score['delivery_class']=='historical-frozen-cpu' and score['verdict'] is None)
        for k in ('coverage_accepted','quality_accepted','threshold_selected','automated_response_allowed'):need(score[k] is False)
        validate_scores([score['score']],1);score_map[ident]=score['score']
    overlap={k:0 for k in ('fit','calibration','retrospective_check')}
    current={(r['subject_ref'],epoch(r['window_start_utc'])) for r in windows}
    for row in training:
        if (row['subject_ref'],epoch(row['window_start_utc'])) in current:overlap[row['split']]+=1
    summaries=[];review=[]
    for number,model in enumerate(binding['models'],1):
        subject=model['subject_ref'];group=groups[subject]
        selected=sorted([r for r in windows if r['subject_ref']==subject],key=lambda r:epoch(r['window_start_utc']))
        values=[score_map[r['observation_id']] for r in selected]
        actual={'minimum':min(values),'median':statistics.median(values),'maximum':max(values)}
        original=worker_report['models'][number-1]
        need(original['model_number']==number and original['windows']==len(selected))
        need(all(math.isclose(actual[k],original[k],rel_tol=1e-12,abs_tol=1e-12) for k in actual))
        drift={}
        for feature in FEATURES:
            fit=[r['counts'][feature] for r in group['fit']];need(bool(fit))
            lo,hi=min(fit),max(fit);now=[r['features'][feature] for r in selected]
            drift[feature]={'fit_min':lo,'fit_max':hi,'fit_constant':lo==hi,
                            'new_min':min(now),'new_max':max(now),
                            'new_windows_outside_fit_range':sum(v<lo or v>hi for v in now)}
        summaries.append({'model_number':number,'observed_windows':len(selected),'saved_score_aggregate':actual,
                          'feature_range_diagnostics':drift})
        # Selection uses time positions ONLY, before consulting any per-window
        # score. It is a six-case context triage, not a random quality test set.
        for index in sorted({0,len(selected)//2,len(selected)-1}):
            row=selected[index]
            review.append({'case_ref':digest(['score-hidden-context-triage-1',row['observation_id']]),
                'model_number':number,'window_start_utc':row['window_start_utc'],
                'window_end_utc':row['window_end_utc'],
                'window_start_bangkok':datetime.fromtimestamp(epoch(row['window_start_utc']),timezone(timedelta(hours=7))).isoformat(),
                'feature_counts':dict(row['features']),'context_status':'unknown',
                'independent_evidence_reference':None,'reviewer_reference':None,
                'reference_label':None,'source_coverage_accepted':False})
    need(len(review)==6)
    report={'status':'SAVED_SCORE_FEATURE_REVIEW_NOT_DETECTION_QUALITY','windows':62,'score_rows_verified':62,
            'score_aggregate_matches_worker_receipt':True,'models':summaries,
            'old_split_window_overlap_counts':overlap,
            'all_new_windows_after_all_old_windows':min(epoch(r['window_start_utc']) for r in windows)>
                max(epoch(r['window_start_utc'])+300 for r in training),
            'event_membership_disjointness_verified':False,'old_dataset_has_membership_references':False,
            'unscored_records_not_assigned_benign':129,'score_hidden_context_cases':6,
            'reference_labels_accepted':0,'threshold':None,'precision':None,'recall':None,'false_alerts_per_hour':None,
            'source_coverage_accepted':False,'quality_accepted':False,'threshold_selected':False,
            'model_invocations':0,'training_performed':False,'new_observation_started':False,
            'final_holdout_opened':False,'bert_replaced':False,'automated_response_allowed':False}
    form={'schema':'dfp-score-hidden-context-triage-1','selection':'first-middle-last-by-time-per-model-not-quality-sample',
          'cases':review,'score_values_included':False,'context_is_not_attack_ground_truth':True,
          'instructions':'Keep unknown when unsupported. Record independent evidence/reviewer locally. Do not paste this private file into chat/Git. Context notes do not automatically become reference labels.'}
    return report,form


def load_json(raw):
    def reject(_):raise ValueError('NONFINITE_JSON')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=reject)


def run():
    need(os.name=='posix' and SCORE_ROOT.resolve()==SCORE_ROOT and TRAIN.resolve()==TRAIN)
    os.umask(0o077)
    report_raw=checked_file(SCORE_ROOT/'result/aggregate-report.json',REPORT_SHA,1024*1024)
    input_raw=checked_file(SCORE_ROOT/'inputs/windows-private.json',INPUT_SHA,2*1024*1024)
    binding_raw=checked_file(BINDING,BINDING_SHA,2*1024*1024)
    train_raw=checked_file(TRAIN,TRAIN_SHA,2*1024*1024)
    # Per-window hash comes from the private job manifest, not an independently
    # supplied external seal. Report/input have independent operator-pasted pins.
    import hashlib
    manifest_path=SCORE_ROOT/'result-SHA256.json'
    need(manifest_path.resolve()==manifest_path)
    from private_store import metadata_ok
    fd=os.open(manifest_path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        before=os.fstat(fd);metadata_ok(before,os.getuid());need(before.st_size<=16384)
        manifest_raw=os.read(fd,16385);after=os.fstat(fd)
        need((before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns))
    finally:os.close(fd)
    hashes=load_json(manifest_raw);need(hashes.get('aggregate-report.json')==REPORT_SHA)
    score_raw=checked_file(SCORE_ROOT/'result/scores-private.jsonl',hashes['scores-private.jsonl'],2*1024*1024)
    windows=load_json(input_raw);binding=load_json(binding_raw);worker=load_json(report_raw)
    validate_report(worker,{'source_db_sha256':DB_SHA,'binding_sha256':BINDING_SHA,'input_sha256':INPUT_SHA})
    training=[load_json(line) for line in train_raw.splitlines()]
    validate_rows(training)
    need(len(training)==218)
    need({k:sum(r['split']==k for r in training) for k in ('fit','calibration','retrospective_check')}==
         {'fit':74,'calibration':97,'retrospective_check':47})
    scores=[load_json(line) for line in score_raw.splitlines()]
    report,form=assess(windows,scores,training,binding,worker)
    fs=os.statvfs(OUTPUT_PARENT);need(fs.f_bavail*fs.f_frsize>=10*1024**3)
    output=Path(tempfile.mkdtemp(prefix='dfp-saved-assessment-',dir=OUTPUT_PARENT))
    report.update(source_report_sha256=REPORT_SHA,input_sha256=INPUT_SHA,old_dataset_sha256=TRAIN_SHA,
                  private_score_hash_matches_job_manifest=True,score_manifest_independently_sealed=False,
                  private_output=str(output),source_models_unchanged=True)
    from run_frozen_cpu import write
    write(output/'aggregate-review.json',canonical(report))
    write(output/'context-triage-private.json',canonical(form))
    write(output/'evaluation-protocol-draft.json',canonical({'status':'PENDING_OWNER_REFERENCE_AND_ACCEPTANCE',
        'fit_uses':'old_fit_partition_only','threshold_calibration_uses':'separate_reference-supported_calibration_only',
        'independent_evaluation_uses':'separate_reference-supported_cases_with_exposure_accounting',
        'targets':{'minimum_recall':None,'maximum_false_alerts_per_hour':None,'maximum_latency_seconds':None},
        'threshold_selected':False,'final_holdout_opening_allowed':False,'response_allowed':False}))
    for path,expected,cap in ((SCORE_ROOT/'result/aggregate-report.json',REPORT_SHA,1024*1024),
        (SCORE_ROOT/'inputs/windows-private.json',INPUT_SHA,2*1024*1024),(TRAIN,TRAIN_SHA,2*1024*1024),
        (SCORE_ROOT/'result/scores-private.jsonl',hashes['scores-private.jsonl'],2*1024*1024)):
        checked_file(path,expected,cap)
    print(json.dumps(report,sort_keys=True))
    print('SAVED_ASSESSMENT_COMPLETE; no inference/threshold/new capture/runtime changes')


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--review-saved-results',action='store_true');args=p.parse_args()
    try:
        if args.review_saved_results:run()
        else:print('PREVIEW_ONLY; no private reads')
    except Exception as e:
        print(json.dumps({'status':'SAVED_ASSESSMENT_STOP','exception_type':type(e).__name__,
                          'details_withheld':True,'automatic_retry':False}))
        raise SystemExit(1)
