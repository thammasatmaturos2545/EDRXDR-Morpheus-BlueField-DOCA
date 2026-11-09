import { createHash } from 'node:crypto';
type Obj = Record<string, unknown>;
export const SHADOW_INDEX = 'edrxdr-dfp-shadow-v1';

const scoreFields = 'window_ref subject_ref endpoint_id feature_contract window_start_utc window_end_utc source_mode record_refs score score_semantics threshold_selected coverage_accepted detection_quality_accepted automated_response_allowed verdict'.split(' ');
function need(v: unknown): asserts v { if (!v) throw Error('Invalid DFP shadow evidence'); }
function obj(v: unknown): v is Obj { return !!v && typeof v === 'object' && !Array.isArray(v); }
function exact(v: Obj, keys: string[]) { return Object.keys(v).sort().join('|') === [...keys].sort().join('|'); }
function hex(v: unknown): v is string { return typeof v === 'string' && /^[a-f0-9]{64}$/.test(v); }
function canonical(v: unknown): string {
  if (Array.isArray(v)) return '[' + v.map(canonical).join(',') + ']';
  if (obj(v)) return '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}';
  const result = JSON.stringify(v); need(result !== undefined); return result;
}
export function shadowDocumentHash(v: unknown) { return createHash('sha256').update(canonical(v)).digest('hex'); }
function time(v: unknown): number {
  need(typeof v === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(v));
  const t = Date.parse(v); need(Number.isFinite(t));
  need(new Date(t).toISOString().slice(0,19) === v.slice(0,19)); return t;
}
export const GPU_ID = '7df9662378a9d4e6bd399804428c5260a3935a3e93a419b1410aa0d821eaf51b';
export const GPU_DOCUMENT_SHA256 = '7ef3f4b3100429b202c5cee72fa37a9f87be3daa58def8dd49c6f0507251e15f';
export const GPU_UUID = 'GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11';
const gpuFields = 'schema_version pipeline_id endpoint_id source_mode delivery_class identity input_run_ref received_at_utc scored_at_utc binding_sha256 observation execution training_performed source_coverage_accepted detection_quality_accepted threshold_selected automated_response_allowed bert_replaced live_deployed semantic_account_mapping_accepted physical_endpoint_identity_verified writer_process_attribution_verified'.split(' ');
export function projectGpuDocument(raw: unknown, expectedHash: string, now = Date.now(), expectedId: string = GPU_ID) {
  need(hex(expectedHash) && hex(expectedId) && obj(raw) && raw.found === true && raw._index === SHADOW_INDEX && raw._id === expectedId);
  const d = raw._source; need(obj(d) && exact(d, gpuFields) && shadowDocumentHash(d) === expectedHash);
  need(d.schema_version === 'dfp-gpu-window-observation-1' && d.pipeline_id === 'dfp' && d.endpoint_id === '003' && d.source_mode === 'shadow' && d.delivery_class === 'historical-shadow');
  for (const k of 'training_performed source_coverage_accepted detection_quality_accepted threshold_selected automated_response_allowed bert_replaced live_deployed semantic_account_mapping_accepted physical_endpoint_identity_verified writer_process_attribution_verified'.split(' ')) need(d[k] === false);
  const identity=d.identity, s=d.observation, execution=d.execution;
  need(obj(identity) && exact(identity,'schema execution_ref input_sha256 result_sha256 model_sha256 worker_sha256 gpu_uuid'.split(' ')) && identity.schema===d.schema_version);
  for (const k of ['execution_ref','input_sha256','result_sha256','model_sha256','worker_sha256']) need(hex(identity[k]));
  need(identity.gpu_uuid===GPU_UUID && shadowDocumentHash(identity)===expectedId && hex(d.input_run_ref) && hex(d.binding_sha256));
  need(obj(execution) && exact(execution,'device gpu_uuid image_sha256 worker_sha256 morpheus_execution_mode actual_gpu_forward_verified weights_unchanged input_unchanged pipeline_counters gpu_forward_calls'.split(' ')));
  need(execution.device==='cuda:0' && execution.gpu_uuid===GPU_UUID && execution.morpheus_execution_mode==='GPU' && execution.worker_sha256===identity.worker_sha256);
  need(execution.image_sha256==='sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e');
  need(execution.actual_gpu_forward_verified===true && execution.weights_unchanged===true && execution.input_unchanged===true && execution.gpu_forward_calls===1);
  need(obj(execution.pipeline_counters) && exact(execution.pipeline_counters,['source','validate','score','sink']) && Object.values(execution.pipeline_counters).every(v=>v===1));
  need(obj(s) && exact(s,scoreFields) && hex(s.subject_ref) && hex(s.window_ref) && s.endpoint_id==='003' && s.source_mode==='shadow');
  need(s.feature_contract==='linux-journal-auth-observed-counts-engineering-0' && s.score_semantics==='reconstruction-error');
  need(typeof s.score==='number' && Number.isFinite(s.score) && s.score>=0 && s.verdict===null);
  for (const k of ['threshold_selected','coverage_accepted','detection_quality_accepted','automated_response_allowed']) need(s[k]===false);
  const refs=s.record_refs;need(Array.isArray(refs) && refs.length>=1 && refs.length<=256 && refs.every(hex) && new Set(refs).size===refs.length);
  const start=time(s.window_start_utc),end=time(s.window_end_utc),scored=time(d.scored_at_utc),received=time(d.received_at_utc);
  // Historical GPU reprocessing may score long after capture. Never treat it as a fresh event.
  need(Number.isFinite(now) && start%300000===0 && end-start===300000 && end<=scored && scored<=received && received<=now && received-end>240000);
  return {schema_version:'dfp-gpu-diagnostic-view-1',processing_mode:'saved_gpu_shadow_result',source:SHADOW_INDEX,
    agent_id:'003',read_complete:true,total:1,artifact_sha256:expectedHash,production_ready:false,
    automated_response_allowed:false,quality_metrics_evaluated:false,threshold_selected:false,bert_replaced:false,
    score_semantics:'reconstruction-error',observations:[{observation_id:expectedId,window_start_utc:s.window_start_utc,
      window_end_utc:s.window_end_utc,scored_at_utc:d.scored_at_utc,received_at_utc:d.received_at_utc,reconstruction_score:s.score,
      membership_count:refs.length,model_sha256:identity.model_sha256,delivery_class:'historical-shadow',freshness:'historical',
      device:'cuda:0',gpu_name:'NVIDIA H100 80GB HBM3',gpu_uuid:GPU_UUID,morpheus_mode:'GPU',gpu_forward_verified:true}]};
}
export async function readGpuDiagnostic(fetcher: typeof fetch = fetch) {
  const expectedHash=GPU_DOCUMENT_SHA256, expectedId=GPU_ID;
  const response=await fetcher(`http://127.0.0.1:9200/${SHADOW_INDEX}/_doc/${expectedId}`, {
    method:'GET',cache:'no-store',redirect:'error',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});
  need(response.ok && response.headers.get('content-type')?.includes('application/json') && response.body);
  const length=Number(response.headers.get('content-length')||0); need(Number.isFinite(length)&&length>=0&&length<=512*1024);
  const reader=response.body.getReader(); const chunks:Uint8Array[]=[]; let size=0;
  try { while(true) { const part=await reader.read(); if(part.done) break; size+=part.value.byteLength; need(size<=512*1024); chunks.push(part.value); } }
  finally { await reader.cancel().catch(()=>{}); reader.releaseLock(); }
  return projectGpuDocument(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks))),expectedHash,Date.now(),expectedId);
}
