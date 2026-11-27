from pathlib import Path
import hashlib,json,os,time

def main():
    import gc, ast, inspect, torch
    import live_inference as live
    live.REPORT=Path('/evidence/parity_report.json')
    live.require_run_permission()
    hashes=live.verify_artifacts()
    import morpheus_replay_engine as engine
    import morpheus_context_inference as adapter
    texts=['PAM: Login session opened.','Software protection service scheduled successfully.','Apparmor DENIED']
    def timed(fn,values):
        start=time.perf_counter()
        scores=fn(values,live.CHECKPOINT,live.VOCAB)
        torch.cuda.synchronize()
        return scores,round(time.perf_counter()-start,4)
    original_worker=adapter.ContextSeverityWorker
    models={}
    counts={'model':0,'tokenizer':0}
    class CachedWorker(original_worker):
        def init(self):
            key=(str(Path(self._model_filename).resolve()),self._seq_length)
            if key not in models:
                super().init()
                models[key]=(self._model,self._use_bf16)
                counts['model']+=1
            else:
                self._model,self._use_bf16=models[key]
    adapter.ContextSeverityWorker=CachedWorker
    from transformers import AutoTokenizer
    tokenizers={}
    def cached_tokenizer(checkpoint):
        key=str(Path(checkpoint).resolve())
        if key not in tokenizers:
            tokenizers[key]=AutoTokenizer.from_pretrained(checkpoint,local_files_only=True)
            counts['tokenizer']+=1
        return tokenizers[key]
    tree=ast.parse(inspect.getsource(engine.score_texts))
    class Change(ast.NodeTransformer):
        count=0
        def visit_Call(self,node):
            if isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=='AutoTokenizer' and node.func.attr=='from_pretrained':
                assert len(node.args)==1 and len(node.keywords)==1
                assert node.keywords[0].arg=='local_files_only' and isinstance(node.keywords[0].value,ast.Constant) and node.keywords[0].value.value is True
                self.count+=1
                return ast.copy_location(ast.Call(func=ast.Name(id='cached_tokenizer',ctx=ast.Load()),args=node.args,keywords=[]),node)
            return self.generic_visit(node)
    change=Change()
    tree=ast.fix_missing_locations(change.visit(tree))
    assert change.count==1
    namespace=dict(engine.__dict__,cached_tokenizer=cached_tokenizer)
    exec(compile(tree,'<isolated-cached-replay>','exec'),namespace)
    score=namespace['score_texts']
    score(texts,live.CHECKPOINT,live.VOCAB)
    assert live.verify_artifacts()==hashes
    from warm_protocol import atomic_json, validate_request
    ipc=Path('/ipc')
    assert ipc.is_dir() and not ipc.is_symlink()
    # Existing dispatched jobs are never automatically inferred again.
    for job in ipc.glob('job-*'):
        if (job/'dispatched.json').exists() and not (job/'response.json').exists():
            raise RuntimeError('Unresolved request; reconciliation required')
    atomic_json(ipc/'ready.json',{'pid':os.getpid(),'model':live.CHECKPOINT.name,'artifact_hashes':hashes})
    while True:
        for job in sorted(ipc.glob('job-*')):
            if not job.is_dir() or job.is_symlink() or not (job/'request.json').exists():
                continue
            if (job/'dispatched.json').exists():
                continue
            raw=(job/'request.json').read_bytes()
            request=validate_request(raw,job.name)
            atomic_json(job/'dispatched.json',{'input_sha256':hashlib.sha256(raw).hexdigest()})
            assert live.verify_artifacts()==hashes
            values=score(request['texts'],live.CHECKPOINT,live.VOCAB)
            assert live.verify_artifacts()==hashes
            import math
            assert len(values)==len(request['texts'])
            assert all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in values)
            atomic_json(job/'response.json',{'job_id':request['job_id'],'input_sha256':hashlib.sha256(raw).hexdigest(),'model':live.CHECKPOINT.name,'artifact_hashes':hashes,'scores':values})
        time.sleep(0.02)

if __name__=='__main__':
    os.umask(0o077)
    main()
