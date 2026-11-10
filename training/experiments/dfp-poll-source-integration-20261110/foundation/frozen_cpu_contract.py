"""Pure bounds for the explicitly requested historical CPU scoring batch."""
import math
from stream_core import FEATURES, CONTRACT, HEX, epoch, need
from model_request import WINDOW_FIELDS


def validate_plan(plan, windows):
    need(type(plan) is dict and plan.get('schema') == 'dfp-frozen-observer-cpu-plan-1')
    need(plan.get('mode') == 'frozen_cpu_score_only_no_fit')
    need(plan.get('feature_contract') == CONTRACT and plan.get('feature_order') == list(FEATURES))
    need(plan.get('max_seconds') == 600 and plan.get('max_score_api_calls') == 6)
    for key in ('training_allowed','gpu_allowed','threshold_selection_allowed','automated_response_allowed'):
        need(plan.get(key) is False)
    need(type(windows) is list and len(windows) == 62)
    models=plan.get('models')
    need(type(models) is list and len(models)==2)
    subjects=set()
    for i,m in enumerate(models):
        need(type(m) is dict and set(m)=={'subject_ref','sha256','path'})
        need(type(m['subject_ref']) is str and HEX.fullmatch(m['subject_ref']) and m['subject_ref'] not in subjects)
        need(type(m['sha256']) is str and HEX.fullmatch(m['sha256']))
        need(m['path']=='/models/model-%d.pkl'%i)
        subjects.add(m['subject_ref'])
    ids, memberships=set(),set()
    counts={s:0 for s in subjects}
    for row in windows:
        need(type(row) is dict and set(row)==WINDOW_FIELDS)
        need(row['schema_version']=='dfp-stream-window-candidate-1')
        need(row['feature_contract']==CONTRACT and row['feature_order']==list(FEATURES))
        need(row['subject_ref'] in subjects)
        need(type(row['observation_id']) is str and HEX.fullmatch(row['observation_id']) and row['observation_id'] not in ids)
        ids.add(row['observation_id']);counts[row['subject_ref']]+=1
        need(row['score'] is None and type(row['model_invocations']) is int and row['model_invocations']==0)
        for k in ('source_coverage_accepted','window_complete','threshold_selected','production_ready','automated_response_allowed'):
            need(row[k] is False)
        start,end=epoch(row['window_start_utc']),epoch(row['window_end_utc'])
        need(start%300==0 and end-start==300)
        need(type(row['features']) is dict and set(row['features'])==set(FEATURES))
        need(all(type(v) is int and 0<=v<=1000000 for v in row['features'].values()))
        refs=row['membership_refs'];need(type(refs) is list and 1<=len(refs)<=256)
        need(sum(row['features'].values())==len(refs))
        for ref in refs:
            need(type(ref) is str and HEX.fullmatch(ref) and ref not in memberships)
            memberships.add(ref)
    need(sorted(counts.values())==[10,52] and len(memberships)==219)
    return counts


def validate_scores(scores, expected):
    need(type(scores) is list and len(scores)==expected)
    need(all(type(x) in (int,float) and math.isfinite(x) and x>=0 for x in scores))
    return scores


def validate_report(report, plan):
    need(type(report) is dict and report.get('status')=='FROZEN_OBSERVER_CPU_SCORE_PASS_NOT_QUALITY_ACCEPTANCE')
    need(report.get('scored_windows')==62 and report.get('candidate_records')==219)
    need(report.get('unscored_records_not_scored')==129 and report.get('models_loaded')==2)
    need(report.get('score_api_calls')==6 and report.get('device')=='cpu')
    for key in ('gpu_used','training_performed','source_coverage_accepted','independent_quality_evaluated',
                'threshold_selected','final_holdout_opened','bert_replaced','automated_response_allowed','scaler_fit_provenance_accepted',
                'account_identity_accepted','physical_endpoint_identity_verified'):
        need(report.get(key) is False)
    for key in ('repeat_score_parity','numeric_loss_mean_parity','persisted_scaler_numeric_state_checked','model_artifact_hashes_verified'):
        need(report.get(key) is True)
    for key in ('source_db_sha256','binding_sha256','input_sha256'):
        need(report.get(key)==plan[key])
    models=report.get('models');need(type(models) is list and len(models)==2)
    need(sorted(m.get('windows') for m in models)==[10,52])
    for number,m in enumerate(models,1):
        need(m.get('model_number')==number and m.get('numeric_scaler_class_counts')=={'StandardScaler':6})
        validate_scores([m.get('minimum'),m.get('median'),m.get('maximum')],3)
        need(m['minimum']<=m['median']<=m['maximum'])
