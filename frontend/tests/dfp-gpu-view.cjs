const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..'),clone=v=>JSON.parse(JSON.stringify(v));
function compile(file,custom=require,globals={}) {
  let source=fs.readFileSync(path.join(root,file),'utf8'),code;
  try {const ts=require('typescript');code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText;}
  catch(e) {
    if(e.code!=='MODULE_NOT_FOUND')throw e;
    code=require('node:module').stripTypeScriptTypes(source);
    const names=[...code.matchAll(/export\s+(?:async\s+)?(?:function|const)\s+(\w+)/g)].map(m=>m[1]);
    code=code.replace(/import\s+\{([^}]+)\}\s+from\s+['"]([^'"]+)['"];?/g,(_,names,name)=>`const {${names}}=require(${JSON.stringify(name)});`)
      .replace(/export\s+(?=(?:async\s+)?(?:function|const))/g,'')
      .replace(/import\((['"][^'"]+['"])\)/g,'Promise.resolve(require($1))');
    code+='\nmodule.exports={'+names.join(',')+'};';
  }
  const module={exports:{}};vm.runInNewContext(code,{module,exports:module.exports,require:custom,Buffer,TextDecoder,AbortSignal,URL,fetch,process:{env:{}},...globals});return module.exports;
}
const lib=compile('src/lib/dfp-gpu-reader.ts');
const hash=v=>lib.shadowDocumentHash(v),now=Date.parse('2026-11-10T00:00:00Z');
function fixture() {
  const identity={schema:'dfp-gpu-window-observation-1',execution_ref:'1'.repeat(64),input_sha256:'2'.repeat(64),result_sha256:'3'.repeat(64),model_sha256:'4'.repeat(64),worker_sha256:'5'.repeat(64),gpu_uuid:lib.GPU_UUID};
  const d={schema_version:identity.schema,pipeline_id:'dfp',endpoint_id:'003',source_mode:'shadow',delivery_class:'historical-shadow',identity,
    input_run_ref:'6'.repeat(64),received_at_utc:'2026-11-09T14:00:10+00:00',scored_at_utc:'2026-11-09T14:00:00+00:00',binding_sha256:'7'.repeat(64),
    observation:{window_ref:'8'.repeat(64),subject_ref:'9'.repeat(64),endpoint_id:'003',feature_contract:'linux-journal-auth-observed-counts-engineering-0',
      window_start_utc:'2026-11-09T11:45:00+00:00',window_end_utc:'2026-11-09T11:50:00+00:00',source_mode:'shadow',record_refs:['a'.repeat(64)],score:0,
      score_semantics:'reconstruction-error',threshold_selected:false,coverage_accepted:false,detection_quality_accepted:false,automated_response_allowed:false,verdict:null},
    execution:{device:'cuda:0',gpu_uuid:lib.GPU_UUID,image_sha256:'sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e',worker_sha256:identity.worker_sha256,
      morpheus_execution_mode:'GPU',actual_gpu_forward_verified:true,weights_unchanged:true,input_unchanged:true,pipeline_counters:{source:1,validate:1,score:1,sink:1},gpu_forward_calls:1}};
  for(const k of 'training_performed source_coverage_accepted detection_quality_accepted threshold_selected automated_response_allowed bert_replaced live_deployed semantic_account_mapping_accepted physical_endpoint_identity_verified writer_process_attribution_verified'.split(' '))d[k]=false;
  return {found:true,_index:'edrxdr-dfp-shadow-v1',_id:hash(identity),_source:d};
}
function project(f){return lib.projectGpuDocument(f,hash(f._source),now,f._id);}
class Node {constructor(tag=''){this.tag=tag;this.children=[];this._text='';this.style={};this.isConnected=true;}set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(n=>n.textContent).join(' ');}append(...v){this.children.push(...v);}replaceChildren(...v){this._text='';this.children=[...v];}setAttribute(){}}
async function render(value,status=200){const rootNode=new Node('root'),window={addEventListener(){}};const document={getElementById:()=>rootNode,createElement:t=>new Node(t),createDocumentFragment:()=>new Node('fragment')};
  vm.runInNewContext(fs.readFileSync(path.join(root,'public/nexus/dfp-diagnostic.js'),'utf8'),{window,document,location:{hash:'#dfpdiagnostic'},Date,Intl,AbortController,setTimeout,clearTimeout,fetch:async()=>({status,ok:status===200,json:async()=>value})});
  window.NexusDfpDiagnostic.mount();await new Promise(r=>setImmediate(r));return {root:rootNode,reload:()=>rootNode.children.find(n=>n.tag==='button').onclick()};}
async function main(){
  assert.equal(lib.GPU_ID,'317d6147c2dac10bd2e58b3c926cff5aa9a533b2e1e6179e10f8d5b7423bd6d2');
  assert.equal(lib.GPU_DOCUMENT_SHA256,'3094f3083f7ac42eff55207a5bc93ecbd2d505773ce4afdcfca2780b4fab4bba');
  { const fresh=fixture();
    fresh._source.observation.window_start_utc='2026-11-10T06:40:00+00:00';
    fresh._source.observation.window_end_utc='2026-11-10T06:45:00+00:00';
    fresh._source.observation.score=0.3250841498374939;
    fresh._source.scored_at_utc='2026-11-10T07:10:00+00:00';
    fresh._source.received_at_utc='2026-11-10T07:20:00+00:00';
    const value=lib.projectGpuDocument(fresh,hash(fresh._source),Date.parse('2026-11-10T08:00:00Z'),fresh._id);
    assert.equal(value.observations[0].reconstruction_score,0.3250841498374939);
    const rendered=(await render(value)).root.textContent;
    for(const text of ['13:40:00','13:45:00','06:40:00','06:45:00','0.3250841498374939','Reconstruction Error','Automated response OFF'])assert(rendered.includes(text),text);
    assert(!rendered.includes('32.5%'));
  }
  console.log('PASS November 10 pin, native score and UTC/Thai historical window display');
  for(const score of [0,.026102807372808456,200]){const f=fixture();f._source.observation.score=score;const v=project(f);assert.equal(v.observations[0].reconstruction_score,score);assert.equal(v.observations[0].freshness,'historical');assert(!JSON.stringify(v).includes('record_refs'));assert(!JSON.stringify(v).includes('subject_ref'));}
  console.log('PASS native zero/large loss preserved; late GPU scoring remains historical; browser omits account and member references');
  const mutations=[f=>f._source.full_log='secret',f=>f._source.automated_response_allowed=true,f=>f._source.execution.device='cpu',f=>f._source.execution.gpu_uuid='foreign',f=>f._source.execution.gpu_forward_calls=2,
    f=>f._source.execution.pipeline_counters.score=true,f=>f._source.delivery_class='fresh-shadow',f=>f._source.observation.score=-1,f=>f._source.observation.score=NaN,f=>f._source.observation.record_refs=['a'.repeat(64),'a'.repeat(64)],f=>f._source.observation.score_semantics='probability',f=>f._source.received_at_utc='2026-11-09T10:00:00Z'];
  for(const mutate of mutations){let f=fixture();mutate(f);assert.throws(()=>project(f));}
  let f=fixture();assert.throws(()=>lib.projectGpuDocument(f,'0'.repeat(64),now,f._id));assert.throws(()=>lib.projectGpuDocument(f,hash(f._source),now,'0'.repeat(64)));
  console.log('PASS strict GPU schema, provenance, false flags, identities, hash, memberships and time-order rejection');
  let requested=false;await assert.rejects(()=>lib.readGpuDiagnostic(async(url,opts)=>{requested=true;assert.equal(url,`http://127.0.0.1:9200/edrxdr-dfp-shadow-v1/_doc/${lib.GPU_ID}`);assert.equal(opts.method,'GET');assert.equal(opts.cache,'no-store');assert.equal(opts.redirect,'error');return Response.json(f);}));assert(requested);
  await assert.rejects(()=>lib.readGpuDiagnostic(async()=>new Response('x'.repeat(512*1024+1),{headers:{'content-type':'application/json'}})));
  console.log('PASS fixed pinned GET-only document, no fallback, bounded response');
  let view=project(f);let ui=await render(view);assert(ui.root.textContent.includes('Reconstruction Error'));assert(ui.root.textContent.includes('NVIDIA H100'));assert(ui.root.textContent.includes('cuda:0'));assert(ui.root.textContent.includes('18:45:00'));assert(ui.root.textContent.includes('11:45:00'));assert(ui.root.textContent.includes('ผลย้อนหลัง'));assert(ui.root.textContent.includes('ไม่ใช่เปอร์เซ็นต์'));assert(ui.root.textContent.includes('Automated response OFF'));
  console.log('PASS GPU device, error score, UTC/Thai time, historical and response-OFF labels');
  for(const change of [v=>v.observations[0].gpu_name='<img onerror=evil>',v=>v.observations[0].device='cpu',v=>v.observations[0].freshness='fresh',v=>v.bert_replaced=true]){const v=clone(view);change(v);const r=await render(v);assert(!r.root.textContent.includes('Reconstruction Error'));assert(r.root.textContent.includes('ไม่พร้อมใช้งาน'));}
  view.observations[0].gpu_name='<script>';await ui.reload();assert(!ui.root.textContent.includes('Reconstruction Error'));
  console.log('PASS invalid GPU payload fails closed; reload removes stale facts; untrusted strings not rendered');
  let authorized=false,reads=0,oldReads=0,fail=false;const env={NEXUS_DFP_DIAGNOSTIC_ENABLED:'1',NEXUS_DFP_DIAGNOSTIC_PROFILE:'gpu-shadow-index'};
  const route=compile('src/app/api/nexus/v1/dfp-diagnostic/route.ts',name=>name==='next/server'?{NextResponse:{json:(data,init={})=>({status:init.status||200,data,headers:init.headers})}}:
    name==='@/lib/history-auth'?{requireHistoryAuth:async()=>authorized?null:{status:401}}:
    name==='@/lib/dfp-diagnostic'?{readDfpDiagnostic:async()=>{oldReads++;}}:
    name==='@/lib/dfp-gpu-reader'?{readGpuDiagnostic:async()=>{reads++;if(fail)throw Error('private detail');return project(f);}}:require(name),{process:{env}});
  const request={url:'http://localhost/api/nexus/v1/dfp-diagnostic'};
  assert.equal((await route.GET(request)).status,401);assert.equal(reads,0);authorized=true;
  assert.equal((await route.GET({url:request.url+'?id=other'})).status,400);assert.equal(reads,0);
  let response=await route.GET(request);assert.equal(response.status,200);assert.equal(response.headers['Cache-Control'],'no-store');fail=true;response=await route.GET(request);assert.equal(response.status,503);assert(!JSON.stringify(response).includes('private detail'));assert.equal(oldReads,0);
  console.log('PASS authentication before IO, query rejection, no-store GPU route and no CPU fallback on failure');
  console.log('DFP_GPU_DASHBOARD_SYNTHETIC_ACCEPTANCE_PASS; no VM/GPU/private data/network');
}
main().catch(e=>{console.error(e);process.exitCode=1});
