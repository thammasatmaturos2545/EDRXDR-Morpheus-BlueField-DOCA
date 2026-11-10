// Explicit read-only acceptance of the pinned stored GPU document. No inference.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),ts=require('typescript');
const file=path.resolve(__dirname,'../src/lib/dfp-gpu-reader.ts');
const source=fs.readFileSync(file,'utf8');
const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;
const mod={exports:{}};
vm.runInNewContext(code,{module:mod,exports:mod.exports,require,Buffer,URL,AbortSignal,TextDecoder,fetch});
mod.exports.readGpuDiagnostic().then(view=>{
  const row=view.observations[0];
  assert.equal(row.observation_id,'317d6147c2dac10bd2e58b3c926cff5aa9a533b2e1e6179e10f8d5b7423bd6d2');
  assert.equal(view.artifact_sha256,'3094f3083f7ac42eff55207a5bc93ecbd2d505773ce4afdcfca2780b4fab4bba');
  assert.equal(row.reconstruction_score,0.3250841498374939);
  assert.equal(row.window_start_utc,'2026-11-10T06:40:00+00:00');
  assert.equal(row.window_end_utc,'2026-11-10T06:45:00+00:00');
  assert.equal(row.device,'cuda:0');assert.equal(row.delivery_class,'historical-shadow');
  console.log(JSON.stringify({status:'PINNED_GPU_OPENSEARCH_READER_ACCEPTANCE_PASS',
    document_id:row.observation_id,document_sha256:view.artifact_sha256,
    reconstruction_error:row.reconstruction_score,device:row.device,gpu_name:row.gpu_name,
    window_start_utc:row.window_start_utc,window_end_utc:row.window_end_utc,
    delivery_class:row.delivery_class,model_or_gpu_started:false,private_references_printed:false}));
}).catch(()=>{console.error('STOP_PINNED_GPU_READER_ACCEPTANCE_NO_PRIVATE_DETAILS');process.exitCode=1;});
