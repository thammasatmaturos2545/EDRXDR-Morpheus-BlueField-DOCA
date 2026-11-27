import { createHash } from 'node:crypto';
import { constants } from 'node:fs';
import { open, realpath } from 'node:fs/promises';
type O=Record<string,unknown>;
const INDEX='edrxdr-dfp-shadow-v1', SCHEMA='dfp-gpu-batch-window-observation-1';
const UUID='GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11';
const FLAGS='training_performed source_coverage_accepted detection_quality_accepted threshold_selected automated_response_allowed bert_replaced live_deployed semantic_account_mapping_accepted physical_endpoint_identity_verified writer_process_attribution_verified'.split(' ');
const fields='schema_version pipeline_id endpoint_id source_mode delivery_class identity input_run_ref received_at_utc scored_at_utc binding_sha256 observation execution'.split(' ').concat(FLAGS);
function need(v:unknown):asserts v {if(!v)throw Error('DFP batch unavailable');}
function obj(v:unknown):v is O{return !!v&&typeof v==='object'&&!Array.isArray(v);}
function exact(v:unknown,keys:string):v is O{return obj(v)&&Object.keys(v).sort().join('|')===keys.split(' ').sort().join('|');}
function hex(v:unknown):v is string{return typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);}
export function canonical(v:unknown):string {
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
 if(obj(v))return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
 need(typeof v!=='number'||Number.isFinite(v));const s=JSON.stringify(v);need(s!==undefined);return s;
}
export const hash=(v:unknown)=>createHash('sha256').update(canonical(v)).digest('hex');
function time(v:unknown):number {
 need(typeof v==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(v));
 const t=Date.parse(v);need(Number.isFinite(t)&&new Date(t).toISOString().slice(0,19)===v.slice(0,19));return t;
}
export function validatePins(v:unknown):asserts v is O&{documents:O[]} {
 need(exact(v,'schema plan_sha256 documents')&&v.schema==='dfp-three-ui-pins-1'&&v.plan_sha256==='c88c219fd5df469e761bac224ff38606da5751c692603ade3f938d437abcbef0');
 need(Array.isArray(v.documents)&&v.documents.length===3);
 const ids=new Set();for(const p of v.documents){need(exact(p,'id sha256')&&hex(p.id)&&hex(p.sha256)&&!ids.has(p.id));ids.add(p.id);}
}
export function projectGpuBatch(raw:unknown,pins:unknown,now=Date.now()) {
 validatePins(pins);need(Array.isArray(raw)&&raw.length===3&&Number.isFinite(now));
 const members=new Set<string>(),windows=new Set<string>();let shared='',subject='',model='',scoredAt='',receivedAt='';
 const observations=raw.map((response,i)=>{
  const pin=pins.documents[i];need(obj(response)&&response.found===true&&response._index===INDEX&&response._id===pin.id);
  const d=response._source;need(obj(d)&&Object.keys(d).sort().join('|')===[...fields].sort().join('|')&&hash(d)===pin.sha256);
  need(d.schema_version===SCHEMA&&d.pipeline_id==='dfp'&&d.endpoint_id==='003'&&d.source_mode==='shadow'&&d.delivery_class==='historical-shadow');
  for(const k of FLAGS)need(d[k]===false);
  const identity=d.identity,s=d.observation,e=d.execution;
  need(exact(identity,'schema execution_ref input_sha256 result_sha256 model_sha256 worker_sha256 gpu_uuid')&&identity.schema===SCHEMA&&identity.gpu_uuid===UUID);
  for(const k of ['execution_ref','input_sha256','result_sha256','model_sha256','worker_sha256'])need(hex(identity[k]));
  need(hex(d.input_run_ref)&&hex(d.binding_sha256));
  need(exact(s,'window_ref subject_ref endpoint_id feature_contract window_start_utc window_end_utc source_mode record_refs score score_semantics threshold_selected coverage_accepted detection_quality_accepted automated_response_allowed verdict'));
  need(hex(s.window_ref)&&hex(s.subject_ref)&&s.endpoint_id==='003'&&s.source_mode==='replay'&&s.feature_contract==='linux-journal-auth-observed-counts-engineering-0');
  need(hash([SCHEMA,identity,s.window_ref])===pin.id&&!windows.has(s.window_ref));windows.add(s.window_ref);
  need(typeof s.score==='number'&&Number.isFinite(s.score)&&s.score>=0&&s.score_semantics==='reconstruction-error'&&s.verdict===null);
  for(const k of ['threshold_selected','coverage_accepted','detection_quality_accepted','automated_response_allowed'])need(s[k]===false);
  const refs=s.record_refs;need(Array.isArray(refs)&&refs.length===[4,4,5][i]);
  for(const ref of refs){need(hex(ref)&&!members.has(ref));members.add(ref);}
  need(exact(e,'device gpu_uuid image_sha256 worker_sha256 morpheus_execution_mode actual_gpu_forward_verified weights_unchanged input_unchanged pipeline_counters gpu_forward_calls'));
  need(e.device==='cuda:0'&&e.gpu_uuid===UUID&&e.image_sha256==='sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e'&&e.worker_sha256===identity.worker_sha256&&e.morpheus_execution_mode==='GPU'&&e.actual_gpu_forward_verified===true&&e.weights_unchanged===true&&e.input_unchanged===true&&e.gpu_forward_calls===1);
  need(exact(e.pipeline_counters,'source validate score sink')&&Object.values(e.pipeline_counters).every(x=>x===1));
  const batch=hash([identity,e,d.binding_sha256,d.input_run_ref]);
  if(i===0){shared=batch;subject=s.subject_ref;model=identity.model_sha256 as string;scoredAt=d.scored_at_utc as string;receivedAt=d.received_at_utc as string;}
  need(batch===shared&&s.subject_ref===subject&&d.scored_at_utc===scoredAt&&d.received_at_utc===receivedAt);
  const start=time(s.window_start_utc),end=time(s.window_end_utc),scored=time(d.scored_at_utc),received=time(d.received_at_utc);
  need(start===Date.parse(['2026-11-10T12:15:00Z','2026-11-10T12:25:00Z','2026-11-10T12:30:00Z'][i])&&end-start===300000&&end<=scored&&scored<=received&&received<=now&&received-end>240000);
  return {window_number:i+1,window_start_utc:s.window_start_utc,window_end_utc:s.window_end_utc,reconstruction_score:s.score,membership_count:refs.length};
 });
 need(members.size===13);
 return {schema_version:'dfp-gpu-batch-diagnostic-view-1',processing_mode:'saved_gpu_batch_shadow_result',source:INDEX,agent_id:'003',read_complete:true,total:3,record_total:13,
  gpu_batches:1,gpu_forward_calls:1,artifact_sha256:hash(pins),production_ready:false,automated_response_allowed:false,quality_metrics_evaluated:false,threshold_selected:false,bert_replaced:false,
  score_semantics:'reconstruction-error',coverage_status:'unknown',delivery_class:'historical-shadow',freshness:'historical',model_sha256:model,scored_at_utc:scoredAt,received_at_utc:receivedAt,
  device:'cuda:0',gpu_name:'NVIDIA H100 80GB HBM3',gpu_uuid:UUID,morpheus_mode:'GPU',observations};
}
async function loadPins(){
 const path=process.env.NEXUS_DFP_GPU_BATCH_PINS_PATH||'',pin=process.env.NEXUS_DFP_GPU_BATCH_PINS_SHA256||'';
 need(/^\/mnt\/nexus-copilot-mQTssj\/dfp-three-ui-pins-[a-zA-Z0-9_]+\/pins-private\.json$/.test(path)&&hex(pin));
 need(await realpath(path)===path);const f=await open(path,constants.O_RDONLY|constants.O_NOFOLLOW);
 try {const a=await f.stat();need(a.isFile()&&a.uid===process.getuid?.()&&(a.mode&0o777)===0o600&&a.nlink===1&&a.size<=16384);
  const bytes=Buffer.alloc(a.size+1);const {bytesRead}=await f.read(bytes,0,bytes.length,0);const b=await f.stat();
  need(bytesRead===a.size&&a.size===b.size&&a.mtimeMs===b.mtimeMs&&a.ctimeMs===b.ctimeMs&&a.ino===b.ino);
  const raw=bytes.subarray(0,bytesRead);need(createHash('sha256').update(raw).digest('hex')===pin);
  const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));validatePins(value);return value;
 }finally{await f.close();}
}
export async function readGpuBatchDiagnostic(fetcher:typeof fetch=fetch,pinLoader:()=>Promise<unknown>=loadPins,now=Date.now()) {
 const pins=await pinLoader();validatePins(pins);const signal=AbortSignal.timeout(10000),raw:unknown[]=[];
 for(const pin of pins.documents){
  const response=await fetcher(`http://127.0.0.1:9200/${INDEX}/_doc/${pin.id}`,{method:'GET',cache:'no-store',redirect:'error',headers:{Accept:'application/json'},signal});
  need(response.ok&&response.headers.get('content-type')?.includes('application/json')&&response.body);
  const size=Number(response.headers.get('content-length')||0);need(Number.isFinite(size)&&size>=0&&size<=512*1024);
  const reader=response.body.getReader(),chunks:Uint8Array[]=[];let total=0;
  try{while(true){const r=await reader.read();if(r.done)break;total+=r.value.byteLength;need(total<=512*1024);chunks.push(r.value);}}
  finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
  raw.push(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks))));
 }
 return projectGpuBatch(raw,pins,now);
}
