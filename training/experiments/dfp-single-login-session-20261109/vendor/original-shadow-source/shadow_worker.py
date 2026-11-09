"""One pinned saved model, genuine native Morpheus CPU pipeline, no train/threshold/action."""
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import pickle
import sys
from adapter_core import FEATURES, need, score_batch
from shadow_contract import validate_input, verify_score
from inspect_account_binding import canonical, sha


def checked(path, expected):
    p = Path(path)
    need(p.is_file() and not p.is_symlink() and p.stat().st_size <= 2*1024*1024, 'WORKER_INPUT_PATH')
    raw = p.read_bytes()
    need(sha(raw) == expected, 'WORKER_INPUT_HASH')
    return raw


def main():
    os.umask(0o077)
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('NVIDIA_VISIBLE_DEVICES') == 'void',
         'GPU_VISIBILITY_REQUIRED_OFF')
    plan_raw = checked('/run-plan/runtime.json', os.environ['RUNTIME_PLAN_SHA256'])
    plan = json.loads(plan_raw)
    need(plan['schema'] == 'dfp-single-window-shadow-plan-1'
         and plan['ordered_features'] == list(FEATURES) and len(plan['models']) == 1, 'CPU_PLAN_SCOPE')
    for item in plan['source_files'] + plan['payload_files']:
        checked(item['path'], item['sha256'])
    input_raw = checked('/run-input/window-private.json', plan['input_sha256'])
    bundle = json.loads(input_raw)
    entry = plan['models'][0]
    row = validate_input(bundle, entry, datetime.now(timezone.utc))
    sys.path.insert(0, '/code')
    import numpy as np
    import pandas as pd
    import torch
    from dfencoder_cpu import AutoEncoder
    from cpu_backend import CPUModelAdapter
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    def forbidden_training(*args, **kwargs):
        raise ValueError('TRAINING_FORBIDDEN')
    for method in ('fit','_train_for_epochs','_fit_batch'):
        if hasattr(AutoEncoder, method):
            setattr(AutoEncoder, method, forbidden_training)
    model = pickle.load(io.BytesIO(checked(entry['path'], entry['sha256'])))
    need(type(model) is AutoEncoder and str(model.device) == 'cpu', 'PINNED_CPU_MODEL_REQUIRED')
    backend = CPUModelAdapter(model)
    with torch.inference_mode():
        direct = score_batch([row], entry['subject_ref'], backend, score_semantics='reconstruction-error')
    from morpheus.config import Config, CppConfig, ExecutionMode, PipelineModes
    from morpheus.messages import MessageMeta
    from morpheus.pipeline.linear_pipeline import LinearPipeline
    from morpheus.pipeline.stage_decorator import source, stage
    CppConfig.set_should_use_cpp(False)
    received = []
    counts = dict(source_batches=0, validated_batches=0, scored_batches=0, sink_batches=0)
    @source(name='new-auth-window', execution_modes=(ExecutionMode.CPU,))
    def emit() -> MessageMeta:
        counts['source_batches'] += 1
        yield MessageMeta(pd.DataFrame([row]))
    @stage(name='closed-account-window-contract', execution_modes=(ExecutionMode.CPU,))
    def check(message: MessageMeta) -> MessageMeta:
        need(message.get_data().to_dict(orient='records') == [row], 'PIPELINE_INPUT_CHANGED')
        validate_input(bundle, entry, datetime.now(timezone.utc))
        counts['validated_batches'] += 1
        return message
    @stage(name='saved-model-cpu-shadow', execution_modes=(ExecutionMode.CPU,))
    def score(message: MessageMeta) -> MessageMeta:
        with torch.inference_mode():
            values = score_batch(message.get_data().to_dict(orient='records'), entry['subject_ref'],
                                 backend, score_semantics='reconstruction-error')
        counts['scored_batches'] += 1
        return MessageMeta(pd.DataFrame(values))
    @stage(name='private-shadow-sink', execution_modes=(ExecutionMode.CPU,))
    def sink(message: MessageMeta) -> MessageMeta:
        received.extend(message.get_data().to_dict(orient='records'))
        counts['sink_batches'] += 1
        return message
    config = Config()
    config.execution_mode = ExecutionMode.CPU
    config.mode = PipelineModes.OTHER
    config.num_threads = 1
    config.pipeline_batch_size = config.model_max_batch_size = 1
    pipeline = LinearPipeline(config)
    pipeline.set_source(emit(config))
    for stage_function in (check, score, sink):
        pipeline.add_stage(stage_function(config))
    pipeline.run()
    need(len(received) == 1 and all(n == 1 for n in counts.values()), 'PIPELINE_COUNTS')
    verify_score(received[0], row)
    need({k:v for k,v in direct[0].items() if k != 'score'} ==
         {k:v for k,v in received[0].items() if k != 'score'} and
         bool(np.isclose(direct[0]['score'], received[0]['score'], rtol=1e-6, atol=1e-8)), 'DIRECT_PARITY')
    scored_at = datetime.now(timezone.utc)
    validate_input(bundle, entry, scored_at)
    result = {'schema':'dfp-single-window-shadow-scores-private-1', 'run_ref':bundle['run_ref'],
        'input_sha256':sha(input_raw), 'binding_sha256':bundle['binding_sha256'],
        'model_sha256':entry['sha256'], 'scored_at_utc':scored_at.isoformat(),
        'score':received[0], 'actual_morpheus_pipeline_executed':True,
        'real_saved_model_loaded':True, 'counters':counts,
        'direct_vs_pipeline_absolute_delta':abs(direct[0]['score']-received[0]['score']),
        'model_inference_calls':2, 'semantic_account_mapping_accepted':False,
        'physical_endpoint_identity_verified':False, 'writer_process_attribution_verified':False,
        'source_coverage_accepted':False, 'threshold_selected':False,
        'detection_quality_accepted':False, 'automated_response_allowed':False,
        'training_performed':False, 'gpu_requested':False, 'bert_replaced':False,
        'live_deployed':False}
    # Immutable input and source recheck after inference, before writing any success result.
    checked('/run-input/window-private.json', plan['input_sha256'])
    for item in plan['source_files'] + plan['payload_files'] + plan['models']:
        checked(item['path'], item['sha256'])
    raw = canonical(result) + b'\n'
    with Path('/results/score-private.json').open('xb') as stream:
        stream.write(raw)
    print('RESULT_JSON=' + json.dumps({'status':'NATIVE_CPU_FRESH_SHADOW_WORKER_COMPLETE',
        'score_file_sha256':sha(raw), 'actual_morpheus_pipeline_executed':True,
        'model_inference_calls':2, 'pipeline_batches':counts,
        'native_reconstruction_error':received[0]['score'],
        'direct_vs_pipeline_absolute_delta':result['direct_vs_pipeline_absolute_delta']}), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        # Third party/pickle errors may include private paths or rows; never print exception text/traceback.
        print('STOP_JSON={"status":"CPU_SHADOW_WORKER_STOPPED","private_values_printed":false}', flush=True)
        sys.exit(1)
