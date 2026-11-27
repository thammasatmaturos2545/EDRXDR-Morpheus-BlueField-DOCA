import { createHash } from 'node:crypto';
type Obj = Record<string, unknown>;
export const SHADOW_INDEX = 'edrxdr-dfp-shadow-v1';
export const SHADOW_ID = 'cd32b42c1eea48f055f53f78fdfb31bc168c09bc6de2b86c187998b7ca20aeeb';
const fields = 'schema_version pipeline_id endpoint_id identity source_mode delivery_class received_at_utc scored_at_utc input_sha256 result_sha256 binding_sha256 model_sha256 observation source_coverage_accepted detection_quality_accepted threshold_selected automated_response_allowed semantic_account_mapping_accepted physical_endpoint_identity_verified writer_process_attribution_verified bert_replaced production_ready'.split(' ');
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
export function projectShadowDocument(raw: unknown, expectedHash: string, now = Date.now(), expectedId: string = SHADOW_ID) {
  need(hex(expectedHash) && hex(expectedId) && obj(raw) && raw.found === true && raw._index === SHADOW_INDEX && raw._id === expectedId);
  const d = raw._source; need(obj(d) && exact(d, fields) && shadowDocumentHash(d) === expectedHash);
  need(d.schema_version === 'dfp-shadow-observation-1' && d.pipeline_id === 'dfp' && d.endpoint_id === '003' && d.source_mode === 'shadow');
  need(d.delivery_class === 'historical-shadow' || d.delivery_class === 'fresh-shadow');
  for (const k of ['source_coverage_accepted','detection_quality_accepted','threshold_selected','automated_response_allowed','semantic_account_mapping_accepted','physical_endpoint_identity_verified','writer_process_attribution_verified','bert_replaced','production_ready']) need(d[k] === false);
  const identity = d.identity, s = d.observation;
  need(obj(identity) && exact(identity, 'contract run_ref window_ref subject_ref model_sha256 input_sha256 result_sha256'.split(' ')));
  need(identity.contract === d.schema_version && shadowDocumentHash(identity) === expectedId);
  for (const k of ['run_ref','window_ref','subject_ref','model_sha256','input_sha256','result_sha256']) need(hex(identity[k]));
  for (const k of ['model_sha256','input_sha256','result_sha256']) need(d[k] === identity[k]);
  need(hex(d.binding_sha256) && obj(s) && exact(s, scoreFields));
  need(s.subject_ref === identity.subject_ref && s.window_ref === identity.window_ref && s.endpoint_id === '003' && s.source_mode === 'shadow');
  need(s.feature_contract === 'linux-journal-auth-observed-counts-engineering-0' && s.score_semantics === 'reconstruction-error');
  need(typeof s.score === 'number' && Number.isFinite(s.score) && s.score >= 0 && s.verdict === null);
  for (const k of ['threshold_selected','coverage_accepted','detection_quality_accepted','automated_response_allowed']) need(s[k] === false);
  const refs=s.record_refs; need(Array.isArray(refs) && refs.length>=1 && refs.length<=256 && refs.every(hex) && new Set(refs).size===refs.length);
  const start=time(s.window_start_utc), end=time(s.window_end_utc), scored=time(d.scored_at_utc), received=time(d.received_at_utc);
  need(Number.isFinite(now) && start%300000===0 && end-start===300000 && end<=scored && scored<=received && received<=now && scored-end<=240000);
  need(d.delivery_class === (received-end<=240000 ? 'fresh-shadow' : 'historical-shadow'));
  const freshness = d.delivery_class === 'historical-shadow' ? 'historical' : now-end<=240000 ? 'fresh' : 'stale';
  return { schema_version:'dfp-shadow-diagnostic-view-1', processing_mode:'saved_shadow_result', source:SHADOW_INDEX,
    agent_id:'003', read_complete:true, total:1, artifact_sha256:expectedHash, production_ready:false,
    automated_response_allowed:false, quality_metrics_evaluated:false, threshold_selected:false, bert_replaced:false,
    score_semantics:'reconstruction-error', observations:[{observation_id:expectedId,window_start_utc:s.window_start_utc,
      window_end_utc:s.window_end_utc,scored_at_utc:d.scored_at_utc,reconstruction_score:s.score,
      membership_count:refs.length,model_sha256:d.model_sha256,delivery_class:d.delivery_class,freshness}] };
}
export async function readShadowDiagnostic(expectedHash: string, fetcher: typeof fetch = fetch, expectedId: string = SHADOW_ID) {
  need(hex(expectedHash) && hex(expectedId));
  const response=await fetcher(`http://127.0.0.1:9200/${SHADOW_INDEX}/_doc/${expectedId}`, {
    method:'GET',cache:'no-store',redirect:'error',headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});
  need(response.ok && response.headers.get('content-type')?.includes('application/json') && response.body);
  const length=Number(response.headers.get('content-length')||0); need(Number.isFinite(length)&&length>=0&&length<=512*1024);
  const reader=response.body.getReader(); const chunks:Uint8Array[]=[]; let size=0;
  try { while(true) { const part=await reader.read(); if(part.done) break; size+=part.value.byteLength; need(size<=512*1024); chunks.push(part.value); } }
  finally { await reader.cancel().catch(()=>{}); reader.releaseLock(); }
  return projectShadowDocument(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks))),expectedHash,Date.now(),expectedId);
}
