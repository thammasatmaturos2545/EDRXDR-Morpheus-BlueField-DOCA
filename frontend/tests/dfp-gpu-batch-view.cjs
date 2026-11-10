const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const ts=require(process.argv[2]||'typescript'),root=path.resolve(__dirname,'..'),clone=v=>JSON.parse(JSON.stringify(v));let checks=0;
function check(f){f();checks++;}async function rejection(f){await assert.rejects(f);checks++;}
function compile(file,custom=require,globals={}){const code=ts.transpileModule(fs.readFileSync(path.join(root,file),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText.replace(/import\((['"][^'"]+['"])\)/g,'Promise.resolve(require($1))');const module={exports:{}};vm.runInNewContext(code,{module,exports:module.exports,require:custom,Buffer,AbortSignal,TextDecoder,URL,process:{env:{}},...globals});return module.exports;}
const lib=compile('src/lib/dfp-gpu-batch-reader.ts'),now=Date.parse('2026-11-12T00:00:00Z');
function fixture(){const events=JSON.parse(fs.readFileSync(path.join(root,'tests/fixtures/dfp-gpu-batch-synthetic.json'),'utf8'));const raw=events.map(e=>({_id:e.document_id,_index:'edrxdr-dfp-shadow-v1',found:true,_source:e.document}));return {raw,pins:pin(raw)};}
function pin(raw){return {schema:'dfp-three-ui-pins-1',plan_sha256:'c88c219fd5df469e761bac224ff38606da5751c692603ade3f938d437abcbef0',documents:raw.map(r=>({id:r._id,sha256:lib.hash(r._source)}))};}
class Node{constructor(tag=''){this.tag=tag;this.children=[];this._text='';this.style={};this.isConnected=true;}set textContent(v){this._text=String(v);this.children=[];}get textContent(){return this._text+this.children.map(x=>x.textContent).join(' ');}append(...v){this.children.push(...v);}replaceChildren(...v){this._text='';this.children=[...v];}setAttribute(){}}
function context(){const rootNode=new Node('root'),window={addEventListener(){}};const document={getElementById:()=>rootNode,createElement:t=>new Node(t),createDocumentFragment:()=>new Node('fragment')};class FixedDate extends Date{static now(){return now;}}return {rootNode,window,document,Date:FixedDate,Intl};}
async function main(){
 let f=fixture(),view=lib.projectGpuBatch(f.raw,f.pins,now);
 check(()=>{assert.equal(view.total,3);assert.equal(view.record_total,13);assert.equal(view.gpu_batches,1);assert.equal(view.gpu_forward_calls,1);assert.deepEqual(Array.from(view.observations,r=>r.reconstruction_score),[0,1.25,3.5]);});
 check(()=>{const s=JSON.stringify(view);for(const k of ['subject_ref','record_refs','execution_ref','input_sha256'])assert(!s.includes(k));});
 const mutations=[r=>r.pop(),r=>r.reverse(),r=>r[1]=clone(r[0]),r=>r[0]._index='foreign',r=>r[0].found=false,r=>r[0]._source.raw_log='secret',r=>r[0]._source.automated_response_allowed=true,r=>r[0]._source.live_deployed=true,r=>r[0]._source.observation.score=-1,r=>r[0]._source.observation.score=NaN,r=>r[0]._source.observation.score=true,r=>r[0]._source.observation.score_semantics='probability',r=>r[0]._source.observation.verdict='malicious',r=>r[0]._source.observation.record_refs[0]=r[1]._source.observation.record_refs[0],r=>r[0]._source.execution.gpu_forward_calls=3,r=>r[0]._source.execution.pipeline_counters.score=3,r=>r[0]._source.execution.device='cpu',r=>r[0]._source.delivery_class='fresh-shadow',r=>r[0]._source.observation.window_end_utc='2026-11-10T12:21:00Z',r=>r[0]._source.received_at_utc='2027-01-01T00:00:00Z'];
 for(const mutate of mutations){const x=fixture();mutate(x.raw);check(()=>assert.throws(()=>lib.projectGpuBatch(x.raw,pin(x.raw),now)));}
 check(()=>{const x=fixture();x.pins.documents[0].sha256='0'.repeat(64);assert.throws(()=>lib.projectGpuBatch(x.raw,x.pins,now));});
 let calls=[];const out=await lib.readGpuBatchDiagnostic(async(url,options)=>{calls.push([url,options]);return Response.json(f.raw[calls.length-1]);},async()=>f.pins,now);
 check(()=>{assert.equal(out.total,3);assert.equal(calls.length,3);for(let i=0;i<3;i++){assert.equal(calls[i][0],'http://127.0.0.1:9200/edrxdr-dfp-shadow-v1/_doc/'+f.pins.documents[i].id);assert.equal(calls[i][1].method,'GET');assert.equal(calls[i][1].redirect,'error');assert.equal(calls[i][1].cache,'no-store');assert.equal(calls[i][1].signal,calls[0][1].signal);}});
 let count=0;await rejection(()=>lib.readGpuBatchDiagnostic(async()=>{count++;return count===2?new Response('{}',{status:404,headers:{'content-type':'application/json'}}):Response.json(f.raw[0]);},async()=>f.pins,now));check(()=>assert.equal(count,2));
 await rejection(()=>lib.readGpuBatchDiagnostic(async()=>new Response('x'.repeat(512*1024+1),{headers:{'content-type':'application/json'}}),async()=>f.pins,now));
 await rejection(()=>lib.readGpuBatchDiagnostic(async()=>{throw Error('network must not happen');},async()=>({}),now));
 // Private file guard doubles: no real files or environment values are read.
 const pinRaw=Buffer.from(JSON.stringify(f.pins)),pinSha=require('node:crypto').createHash('sha256').update(pinRaw).digest('hex');
 for(const kind of ['mode','owner','links','changed','redirect','hash']){
  let closes=0,statCalls=0,fetches=0;
  const metadata={isFile:()=>true,uid:1000,mode:0o600,nlink:1,size:pinRaw.length,mtimeMs:1,ctimeMs:1,ino:1};
  if(kind==='mode')metadata.mode=0o644;if(kind==='owner')metadata.uid=1001;if(kind==='links')metadata.nlink=2;
  const handle={stat:async()=>{statCalls++;return {...metadata,...(kind==='changed'&&statCalls>1?{ctimeMs:2}:{})};},read:async b=>{pinRaw.copy(b);return {bytesRead:pinRaw.length};},close:async()=>{closes++;}};
  const env={NEXUS_DFP_GPU_BATCH_PINS_PATH:'/mnt/nexus-copilot-mQTssj/dfp-three-ui-pins-synthetic/pins-private.json',NEXUS_DFP_GPU_BATCH_PINS_SHA256:kind==='hash'?'0'.repeat(64):pinSha};
  const guarded=compile('src/lib/dfp-gpu-batch-reader.ts',name=>name==='node:fs/promises'?{open:async()=>handle,realpath:async p=>kind==='redirect'?'/foreign':p}:require(name),{process:{env,getuid:()=>1000}});
  await rejection(()=>guarded.readGpuBatchDiagnostic(async()=>{fetches++;throw Error('no IO');}));
  check(()=>{assert.equal(fetches,0);assert.equal(closes,kind==='redirect'?0:1);});
 }
 const c=context();vm.runInNewContext(fs.readFileSync(path.join(root,'public/nexus/dfp-batch-diagnostic.js'),'utf8'),c);const rendered=c.window.NexusDfpBatchDiagnostic.render(view);
 check(()=>{const s=rendered.textContent;for(const text of ['3 windows','13','batch','forward 1','19:15:00','12:15:00','Reconstruction Error','Automated response OFF','ไม่ใช่ probability'])assert(s.includes(text));});
 for(const mutate of [v=>v.gpu_batches=3,v=>v.gpu_forward_calls=3,v=>v.total=1,v=>v.observations.pop(),v=>v.observations[0].reconstruction_score=-1,v=>v.observations[0].reconstruction_score='<img>',v=>v.quality_metrics_evaluated=true,v=>v.gpu_name='<script>']){const x=clone(view);mutate(x);check(()=>assert.throws(()=>c.window.NexusDfpBatchDiagnostic.render(x)));}
 // Exercise actual patched mount and clearing, with DOM/fetch doubles only.
 let fail=false;const u=context();Object.assign(u,{location:{hash:'#dfpdiagnostic'},AbortController,setTimeout,clearTimeout,fetch:async()=>({status:fail?503:200,ok:!fail,json:async()=>view})});
 vm.runInNewContext(fs.readFileSync(path.join(root,'public/nexus/dfp-batch-diagnostic.js'),'utf8'),u);vm.runInNewContext(fs.readFileSync(path.join(root,'public/nexus/dfp-diagnostic.js'),'utf8'),u);u.window.NexusDfpDiagnostic.mount();await new Promise(r=>setImmediate(r));
 check(()=>assert(u.rootNode.textContent.includes('อ่านผลครบ 3 windows / 13 records')));fail=true;await u.rootNode.children.find(x=>x.tag==='button').onclick();check(()=>{assert(!u.rootNode.textContent.includes('Reconstruction Error'));assert(u.rootNode.textContent.includes('ไม่พร้อมใช้งาน'));});
 let auth=false,reads=0,legacy=0,failRead=false;const env={NEXUS_DFP_DIAGNOSTIC_ENABLED:'1',NEXUS_DFP_DIAGNOSTIC_PROFILE:'gpu-batch-index'};
 const route=compile('src/app/api/nexus/v1/dfp-diagnostic/route.ts',name=>name==='next/server'?{NextResponse:{json:(data,options={})=>({status:options.status||200,data,...options})}}:name==='@/lib/history-auth'?{requireHistoryAuth:async()=>auth?null:{status:401}}:name==='@/lib/dfp-diagnostic'?{readDfpDiagnostic:async()=>{legacy++;}}:name==='@/lib/dfp-gpu-batch-reader'?{readGpuBatchDiagnostic:async()=>{reads++;if(failRead)throw Error('private detail');return view;}}:require(name),{process:{env}});
 const request={url:'http://localhost/api/nexus/v1/dfp-diagnostic'};
 check(()=>assert.equal(reads,0));let response=await route.GET(request);check(()=>{assert.equal(response.status,401);assert.equal(reads,0);});auth=true;
 response=await route.GET({url:request.url+'?id=foreign'});check(()=>{assert.equal(response.status,400);assert.equal(reads,0);});
 response=await route.GET(request);check(()=>{assert.equal(response.status,200);assert.equal(response.headers['Cache-Control'],'no-store');});
 failRead=true;response=await route.GET(request);check(()=>{assert.equal(response.status,503);assert(!JSON.stringify(response).includes('private detail'));assert.equal(legacy,0);});
 env.NEXUS_DFP_DIAGNOSTIC_ENABLED='0';const before=reads;response=await route.GET(request);check(()=>{assert.equal(response.status,503);assert.equal(reads,before);});
 console.log(JSON.stringify({status:'THREE_WINDOW_READER_UI_SYNTHETIC_PASS',checks,real_network_calls:0,model_or_gpu_calls:0,browser_check_pending:true}));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
