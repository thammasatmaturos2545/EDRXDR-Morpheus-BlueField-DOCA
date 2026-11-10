"""Pinned existing models, CPU-only, fixed historical input. No fit/collector/sink."""
import faulthandler
import hashlib
import io
import json
import os
from pathlib import Path
import pickle
import sys
from frozen_cpu_contract import validate_plan, validate_scores
from stream_core import FEATURES, canonical, need


def checked(path, expected, cap=128*1024*1024):
    p=Path(path)
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=cap)
    raw=p.read_bytes();need(hashlib.sha256(raw).hexdigest()==expected)
    return raw


def main():
    os.umask(0o077)
    faulthandler.dump_traceback_later(600,exit=True)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='-1' and os.environ.get('NVIDIA_VISIBLE_DEVICES')=='void')
    plan=json.loads(checked('/inputs/plan.json',os.environ['DFP_PLAN_SHA256'],1024*1024))
    windows=json.loads(checked('/inputs/windows-private.json',plan['input_sha256'],2*1024*1024))
    validate_plan(plan,windows)
    for name,expected in plan['worker_sources'].items():
        need(Path(name).name==name and name.endswith('.py'))
        checked('/candidate/'+name,expected,1024*1024)
    manifest=json.loads(checked('/code/source-manifest.json',plan['cpu_source_manifest_sha256'],1024*1024))
    for name,expected in manifest['adapted_sha256'].items():
        p=Path(name);need(not p.is_absolute() and '..' not in p.parts)
        checked('/code/dfencoder_cpu/'+name,expected,1024*1024)
    model_bytes=[checked(m['path'],m['sha256']) for m in plan['models']]
    # All artifact bytes are bound before imports/deserialization.
    sys.path.insert(0,'/code')
    import numpy as np
    import pandas as pd
    import torch
    from dfencoder_cpu import AutoEncoder
    torch.set_num_threads(2);torch.set_num_interop_threads(1)
    def forbidden(*a,**k):raise ValueError('TRAINING_FORBIDDEN')
    for name in ('fit','_train_for_epochs','_fit_batch'):
        if hasattr(AutoEncoder,name):setattr(AutoEncoder,name,forbidden)
    private,aggregates=[],[]
    calls=0
    for number,(entry,raw) in enumerate(zip(plan['models'],model_bytes),1):
        model=pickle.load(io.BytesIO(raw))
        need(type(model) is AutoEncoder and str(model.device)=='cpu')
        need(list(model.numeric_fts)==list(FEATURES) and list(model.num_names)==list(FEATURES))
        need(not model.binary_fts and not model.categorical_fts)
        scaler_fingerprints={};classes={}
        for feature,state in model.numeric_fts.items():
            scaler=state['scaler'];name=type(scaler).__name__
            need(name=='StandardScaler')
            for method in ('fit','fit_transform'):
                if hasattr(type(scaler),method):setattr(type(scaler),method,forbidden)
            classes[name]=classes.get(name,0)+1
            numeric={}
            for key,value in vars(scaler).items():
                if isinstance(value,torch.Tensor):value=value.detach().cpu().numpy()
                if isinstance(value,(np.ndarray,np.number,int,float)) and not isinstance(value,bool):
                    arr=np.asarray(value,dtype=np.float64);need(np.isfinite(arr).all())
                    if 'std' in key.lower():need((arr>=0).all())
                    numeric[key]=arr.tolist()
            need(len(numeric)>=2)
            scaler_fingerprints[feature]=hashlib.sha256(canonical(numeric)).hexdigest()
        selected=[r for r in windows if r['subject_ref']==entry['subject_ref']]
        frame=pd.DataFrame([[r['features'][k] for k in FEATURES] for r in selected],columns=list(FEATURES),dtype=np.float64)
        with torch.inference_mode():
            first=np.asarray(model.get_anomaly_score(frame.copy()),dtype=np.float64);calls+=1
            second=np.asarray(model.get_anomaly_score(frame.copy()),dtype=np.float64);calls+=1
            mse,bce,cce=model.get_anomaly_score_losses(frame.copy());calls+=1
        need(first.shape==second.shape==(len(selected),) and tuple(mse.shape)==(len(selected),6))
        need(bce.numel()==cce.numel()==0)
        validate_scores(first.tolist(),len(selected));validate_scores(second.tolist(),len(selected))
        need(np.allclose(first,second,rtol=1e-6,atol=1e-8))
        means=np.asarray(mse.mean(dim=1).cpu().numpy(),dtype=np.float64)
        need(np.isfinite(means).all() and np.allclose(first,means,rtol=1e-6,atol=1e-8))
        for row,value in zip(selected,first):
            private.append(dict(observation_id=row['observation_id'],subject_ref=entry['subject_ref'],
                model_sha256=entry['sha256'],window_start_utc=row['window_start_utc'],window_end_utc=row['window_end_utc'],
                membership_refs=row['membership_refs'],score=float(value),
                score_semantics='mean_squared_reconstruction_error_transformed_numeric_features',
                delivery_class='historical-frozen-cpu',coverage_accepted=False,quality_accepted=False,
                threshold_selected=False,automated_response_allowed=False,verdict=None))
        aggregates.append(dict(model_number=number,windows=len(selected),minimum=float(first.min()),
            median=float(np.median(first)),maximum=float(first.max()),numeric_scaler_class_counts=classes))
        with Path('/result/scaler-state-private-%d.json'%number).open('xb') as f:
            f.write(canonical(scaler_fingerprints))
        checked(entry['path'],entry['sha256'])
    need(calls==6 and len(private)==62 and not any(n in sys.modules for n in ('cudf','cupy')))
    checked('/inputs/windows-private.json',plan['input_sha256'],2*1024*1024)
    report=dict(status='FROZEN_OBSERVER_CPU_SCORE_PASS_NOT_QUALITY_ACCEPTANCE',scored_windows=62,
        candidate_records=219,unscored_records_not_scored=129,models_loaded=2,score_api_calls=calls,
        repeat_score_parity=True,numeric_loss_mean_parity=True,persisted_scaler_numeric_state_checked=True,
        scaler_fit_provenance_accepted=False,model_artifact_hashes_verified=True,
        account_identity_accepted=False,physical_endpoint_identity_verified=False,
        execution_engine='pinned_dfencoder_cpu_adaptation_direct',
        models=aggregates,device='cpu',gpu_used=False,training_performed=False,
        source_coverage_accepted=False,independent_quality_evaluated=False,threshold_selected=False,
        final_holdout_opened=False,bert_replaced=False,automated_response_allowed=False,
        source_db_sha256=plan['source_db_sha256'],binding_sha256=plan['binding_sha256'],input_sha256=plan['input_sha256'])
    with Path('/result/scores-private.jsonl').open('xb') as f:
        for row in private:f.write(canonical(row)+b'\n')
    with Path('/result/aggregate-report.json').open('xb') as f:f.write(canonical(report)+b'\n')
    faulthandler.cancel_dump_traceback_later()


if __name__=='__main__':
    try:main()
    except Exception as e:
        print('FROZEN_CPU_WORKER_STOP',type(e).__name__,flush=True)
        raise SystemExit(1)
