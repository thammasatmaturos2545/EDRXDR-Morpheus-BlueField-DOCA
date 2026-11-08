const assert=require('node:assert/strict');
const fs=require('node:fs'); const path=require('node:path');
const vm=require('node:vm'); const ts=require('typescript');
const root=path.resolve(__dirname,'..');
function compile(file, overrides={}, globals={}) {
  const full=path.join(root,file);
  const code=ts.transpileModule(fs.readFileSync(full,'utf8'),{
    compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}
  }).outputText;
  const mod={exports:{}};
  const resolve=id=>Object.hasOwn(overrides,id)?overrides[id]:
    id.startsWith('@/')?compile('src/'+id.slice(2)+'.ts',overrides,globals):
    id.startsWith('.')?compile(path.relative(root,path.resolve(path.dirname(full),id))+'.ts',overrides,globals):require(id);
  vm.runInNewContext(code,{module:mod,exports:mod.exports,require:resolve,
    URL,AbortSignal,Buffer,process:{env:{}},console,...globals});
  return mod.exports;
}
const lib=compile('src/lib/nexus-soc.ts');
const uid='a'.repeat(64);
const wazuh={alerts:[{event_uid:uid,rule_id:'123',rule_level:8,
  timestamp:'2026-11-08T10:00:00Z',description:'Synthetic Wazuh fixture',
  agent_name:'synthetic-host',mitre_tactic:'Synthetic source tactic'}]};
const ai={events:[{schema_version:'live-severity-1',event_uid:uid,
  source_type:'wazuh',processing_mode:'live',
  analysis_engine:'nvidia-morpheus-context-severity-v1',
  model_name:'wazuh-severity-context-v2-balanced-20261008T190719Z-1398863',
  high_severity_score:0.9,threshold:0.5,predicted_label:'high_severity',
  source_topic:'wazuh-alerts',source_partition:0,source_offset:1,
  input_topic:'morpheus-input',input_partition:0,input_offset:1,
  scored_at_utc:'2026-11-08T10:01:00Z',production_ready:false,
  automated_response_allowed:false}]};
const options={generatedAt:'2026-11-08T11:00:00Z'};
const legacy=lib.buildNexusSnapshot(wazuh,ai,options);
assert.equal(legacy.alerts[0].evidence.ai_score,0.9);
const newer=lib.buildNexusSnapshot(wazuh,ai,{...options,
  analysisProfile:'endpoint-evidence',lookupStatuses:{[uid]:'matched'}});
assert.equal(newer.alerts[0].evidence.ai_score,null);
assert.equal(newer.alerts[0].evidence.ai_model,null);
assert.equal(newer.alerts[0].evidence.ai_status,'unavailable');
assert.equal(newer.alerts[0].severity,legacy.alerts[0].severity);
assert.equal(newer.alerts[0].tactic,legacy.alerts[0].tactic);
assert.equal(newer.alerts.length,legacy.alerts.length);
assert.equal(newer.summary.events_total,legacy.summary.events_total);
assert.equal(newer.meta.analysis_contract.file_rule_findings_in_snapshot_counts,false);
assert.equal(newer.meta.analysis_contract.dfp_context_attached_to_snapshot,false);
assert.equal(newer.meta.analysis_contract.accepted_live_cutover,false);
assert.equal(lib.buildNexusSnapshot(wazuh,{invalid:true},{...options,
  analysisProfile:'endpoint-evidence'}).alerts[0].evidence.ai_score,null);
assert.throws(()=>lib.buildNexusSnapshot(wazuh,ai,{analysisProfile:'unknown'}));
console.log('PASS explicit profile, legacy compatibility, no score relabeling and unchanged Wazuh severity/counts/tactic');
async function run(profile) {
  const calls=[];let enrich=0;
  const environment=profile===undefined?{}:{NEXUS_SNAPSHOT_ANALYSIS_PROFILE:profile};
  const route=compile('src/app/api/nexus/v1/snapshot/route.ts',{
    'next/server':{NextResponse:{json:(body,init={})=>({body,status:init.status||200})}},
    '@/lib/nexus-soc':lib,
    '@/lib/uid-lookup':{augmentWithUidLookup:async()=>{
      enrich++;return {wazuh,statuses:{[uid]:'matched'},evidence:[]};}},
    '@/lib/uid-lookup-server':{searchUidLookup(){throw Error('Unexpected direct lookup');},
      readUidSources(){throw Error('Unexpected direct lookup');}},
  },{process:{env:environment},fetch:async url=>{
    calls.push(url);return {ok:true,json:async()=>url.endsWith('/api/wazuh')?wazuh:ai};
  }});
  return {reply:await route.GET({url:'http://local/api/nexus/v1/snapshot'}),calls,enrich};
}
(async()=>{
  let result=await run('endpoint-evidence');
  assert.equal(result.reply.status,200);assert.equal(result.calls.length,1);
  assert(result.calls[0].endsWith('/api/wazuh'));assert.equal(result.enrich,0);
  assert.equal(result.reply.body.meta.uid_lookup.requested,0);
  result=await run();assert.equal(result.reply.status,200);
  assert.equal(result.calls.length,2);assert.equal(result.enrich,1);
  result=await run('unknown');assert.equal(result.reply.status,503);
  assert.equal(result.calls.length,0);assert.equal(result.enrich,0);
  console.log('PASS endpoint profile skips legacy AI and UID IO; default retains legacy; invalid profile fails before IO');
  console.log('SNAPSHOT_ANALYSIS_PROFILE_TEST_PASS; synthetic only; no runtime cutover');
})().catch(e=>{console.error(e);process.exitCode=1;});
