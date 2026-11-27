/* Local synthetic contracts; never runs a Python reader, GPU, or server. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {stripTypeScriptTypes}=require('node:module');
const ROOT=path.resolve(__dirname,'../src');
const uri=source=>'data:text/javascript;base64,'+Buffer.from(source).toString('base64');
const modules=new Map();
function transpile(source) {
  if(typeof stripTypeScriptTypes==='function')return stripTypeScriptTypes(source,{mode:'transform'});
  const ts=require('typescript');
  const result=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});
  if(result.diagnostics?.some(row=>row.category===ts.DiagnosticCategory.Error))throw new Error('Contract fixture TypeScript compilation failed');
  return result.outputText;
}
async function moduleUrl(file,overrides={}) {
  const cacheKey=file+JSON.stringify(overrides);
  if(modules.has(cacheKey))return modules.get(cacheKey);
  let source=transpile(fs.readFileSync(file,'utf8'));
  const matches=[...source.matchAll(/(['"])(@\/lib\/[^'"]+|next\/server|node:child_process)\1/g)];
  for(const match of matches) {
    if(match[2].startsWith('node:')&&overrides[match[2]]===undefined)continue;
    const replacement=overrides[match[2]]??await moduleUrl(path.join(ROOT,match[2].replace('@/','')+'.ts'));
    source=source.replaceAll(match[0],JSON.stringify(replacement));
  }
  const result=uri(source);modules.set(cacheKey,result);return result;
}
const cases=[];
async function test(name,fn){await fn();cases.push(name);}
const ids=['a'.repeat(64),'b'.repeat(64),'c'.repeat(64)];
function score(uid,value,model) {
  return {event_uid:uid,model_sha256:model,raw_anomaly_score:value,score_origin:'private_candidate_job',
    score_scope:'subject_5min_window',gpu_backend:'native_morpheus_dfp',ai_severity:null,ai_risk_level:null,risk_level:null,
    risk_status:'not_assessed',risk_evidence_contract:'risk-lineage-v0-draft',source_coverage_accepted:false,
    source_sync_completeness_validated:false,eligibility_policy_approved:false,window_revision:1,
    window_start_utc:'2026-11-22T09:00:00+00:00',lineage:{window_key_sha256:'1'.repeat(64),
      subject_ref_sha256:'2'.repeat(64),endpoint_ref_sha256:'3'.repeat(64),result_sha256_reference:'4'.repeat(64),
      candidate_sha256_reference:'5'.repeat(64),experimental_job_scope_sha256:'6'.repeat(64),
      store_membership_checked:true,store_subject_endpoint_match_checked:true,current_window_revision_checked:true,
      artifact_files_rehashed:false,agent_model_scope_approved:false,source_membership_reconciled_at_read:true,store_kind:'private_candidate_job'}};
}
function envelope(requested,rows=[],pending=[]) {
  return {source:'dfp_private_candidate_store',experimental:true,calibrated:false,source_gates_approved:false,
    snapshot_only:true,continuous_scoring_implemented:false,scores:rows,
    statuses:requested.map(event_uid=>({event_uid,status:rows.some(row=>row.event_uid===event_uid)?'scored_snapshot':pending.includes(event_uid)?'pending_window':'not_in_store'}))};
}
(async()=>{
  const risk=await import(await moduleUrl(path.join(ROOT,'lib/threat-risk-evidence.ts')));
  const merge=await import(await moduleUrl(path.join(ROOT,'lib/dfp-private-evidence.ts')));
  const reader=await import(await moduleUrl(path.join(ROOT,'lib/experimental-shadow-reader.ts')));
  const old=envelope(ids,[score(ids[0],.1,risk.MODEL)]);
  const fresh=envelope(ids,[score(ids[1],.2,risk.MODEL)]);
  await test('merge disjoint private trials preserves raw scores',()=>{
    const result=merge.mergePrivateDfpEvidence(old,fresh,ids);
    assert.deepEqual(result.scores.map(row=>row.raw_anomaly_score),[.1,.2]);
    assert.deepEqual(result.statuses.map(row=>row.status),['scored_snapshot','scored_snapshot','not_in_store']);
  });
  await test('unknown event does not acquire a zero or low score',()=>{
    const result=merge.mergePrivateDfpEvidence(envelope(ids),envelope(ids),ids);
    assert.equal(result.scores.length,0);
    assert.ok(risk.projectRiskEvidence(result,ids).items.every(row=>row.risk_level===null));
  });
  await test('pending window preserved',()=>{
    const result=merge.mergePrivateDfpEvidence(envelope(ids),envelope(ids,[],[ids[1]]),ids);
    assert.equal(risk.projectRiskEvidence(result,ids).items[1].risk_status,'pending');
  });
  await test('overlap refused even when values look identical',()=>assert.throws(()=>merge.mergePrivateDfpEvidence(old,old,ids),/Overlapping/));
  await test('wrong model refused',()=>assert.throws(()=>merge.mergePrivateDfpEvidence(old,envelope(ids,[score(ids[1],.2,'f'.repeat(64))]),ids)));
  await test('assessed risk cannot be smuggled through a raw score',()=>{
    const bad=score(ids[1],.2,risk.MODEL);bad.risk_level='high';
    assert.throws(()=>merge.mergePrivateDfpEvidence(old,envelope(ids,[bad]),ids));
  });
  await test('legacy and combined private evidence remain compatible',()=>{
    const legacy=envelope(ids,[score(ids[2],.3,risk.MODEL)]);legacy.source='step120_dynamic_store';legacy.scores[0].score_origin='step120_store';
    const result=risk.mergeDfpEvidence(legacy,merge.mergePrivateDfpEvidence(old,fresh,ids),ids);
    assert.equal(result.scores.length,3);assert.ok(risk.projectRiskEvidence(result,ids).items.every(row=>row.risk_level===null));
  });
  await test('reader disabled by default',()=>assert.equal(reader.shadowReaderConfig({}),null));
  await test('disabled reader does not access filesystem or execute helper',async()=>assert.equal(await reader.readVerifiedShadowScores(ids,{NEXUS_DFP_SHADOW_READER_ENABLED:'0'}),null));
  const settings={NEXUS_DFP_SHADOW_READER_ENABLED:'1',NEXUS_DFP_SHADOW_READER_PATH:'/mnt/nexus-risk-work-20261121/dfp-shadow-reader-abc12345/shadow_reader.py',NEXUS_DFP_SHADOW_READER_SHA256:'a'.repeat(64)};
  await test('explicit pinned reader configuration accepted',()=>assert.equal(reader.shadowReaderConfig(settings).sha256,'a'.repeat(64)));
  for(const invalid of ['/home/saiuser/reader.py','/mnt/nexus-risk-work-20261121/dfp-shadow-reader-abc12345/../reader.py','https://example.com/reader.py'])
    await test('reject unapproved reader location '+invalid,()=>assert.throws(()=>reader.shadowReaderConfig({...settings,NEXUS_DFP_SHADOW_READER_PATH:invalid})));
  await test('enabled reader requires an exact SHA256',()=>assert.throws(()=>reader.shadowReaderConfig({...settings,NEXUS_DFP_SHADOW_READER_SHA256:'short'})));
  const overrides={
    'next/server':uri("export const NextResponse={json:(value,init)=>Response.json(value,init)};"),
    '@/lib/history-auth':uri("export async function requireHistoryAuth(request){return request.headers.get('authorization')==='Basic fixture'?null:new Response('Authentication required',{status:401})}"),
    '@/lib/experimental-dfp-bridge':uri("export async function readExperimentalDfp(ids){globalThis.__nexusReaderCalls++;return globalThis.__nexusProvider(ids)}"),
  };
  globalThis.__nexusProvider=requested=>envelope(requested);
  for(const routeName of ['experimental-dfp-event-scores','threat-risk-evidence']) {
    const route=await import(await moduleUrl(path.join(ROOT,'app/api/nexus/v1',routeName,'route.ts'),overrides));
    function request(headers={},body=JSON.stringify({event_uids:[ids[0]]})) {
      return new Request('http://127.0.0.1:3195/api/test',{method:'POST',headers:{host:'127.0.0.1:3195',origin:'http://127.0.0.1:3195',authorization:'Basic fixture','content-type':'application/json',...headers},body});
    }
    await test(routeName+' accepts authenticated same-origin Preview3195',async()=>{
      const response=await route.POST(request());assert.equal(response.status,200);assert.match(response.headers.get('cache-control'),/no-store/);
    });
    await test(routeName+' keeps existing3192 access',async()=>assert.equal((await route.POST(request({host:'localhost:3192',origin:'http://localhost:3192'}))).status,200));
    await test(routeName+' accepts isolated candidate3196 only with matching origin',async()=>assert.equal((await route.POST(request({host:'127.0.0.1:3196',origin:'http://127.0.0.1:3196'}))).status,200));
    await test(routeName+' refuses origin3195 against candidate3196',async()=>assert.equal((await route.POST(request({host:'127.0.0.1:3196'}))).status,403));
    await test(routeName+' requires authentication',async()=>{
      globalThis.__nexusReaderCalls=0;assert.equal((await route.POST(request({authorization:'wrong'}))).status,401);assert.equal(globalThis.__nexusReaderCalls,0);
    });
    await test(routeName+' rejects cross-port origin',async()=>assert.equal((await route.POST(request({origin:'http://127.0.0.1:3192'}))).status,403));
    await test(routeName+' rejects foreign origin',async()=>assert.equal((await route.POST(request({origin:'https://example.com'}))).status,403));
    await test(routeName+' rejects cross-site requests',async()=>assert.equal((await route.POST(request({'sec-fetch-site':'cross-site'}))).status,403));
    await test(routeName+' rejects duplicate UIDs before invoking reader',async()=>{
      globalThis.__nexusReaderCalls=0;assert.equal((await route.POST(request({},JSON.stringify({event_uids:[ids[0],ids[0]]})))).status,400);assert.equal(globalThis.__nexusReaderCalls,0);
    });
    await test(routeName+' bounds request body',async()=>assert.equal((await route.POST(request({},'x'.repeat(8001)))).status,400));
    await test(routeName+' unavailable evidence never becomes an assessment',async()=>{
      globalThis.__nexusProvider=()=>{throw new Error('fixture backend unavailable')};
      assert.equal((await route.POST(request())).status,503);globalThis.__nexusProvider=requested=>envelope(requested);
    });
    for(const port of [3006,13006]) {
      for(const host of ['127.0.0.1','localhost']) {
        await test(routeName+' production same-origin '+host+':'+port,async()=>{
          const origin='http://'+host+':'+port;
          const response=await route.POST(request({host:host+':'+port,origin}));
          assert.equal(response.status,200);
          const data=await response.json();
          assert.equal(data.calibrated,false);
          if(routeName==='threat-risk-evidence')assert.ok(data.items.every(row=>row.risk_level===null&&row.risk_score===null));
        });
      }
      await test(routeName+' production cannot bypass authentication '+port,async()=>{
        globalThis.__nexusReaderCalls=0;
        assert.equal((await route.POST(request({host:'127.0.0.1:'+port,origin:'http://127.0.0.1:'+port,authorization:'wrong'}))).status,401);
        assert.equal(globalThis.__nexusReaderCalls,0);
      });
      await test(routeName+' production denies cross-site '+port,async()=>assert.equal((await route.POST(request({host:'127.0.0.1:'+port,origin:'http://127.0.0.1:'+port,'sec-fetch-site':'cross-site'}))).status,403));
      await test(routeName+' production denies mismatched tunnel origin '+port,async()=>assert.equal((await route.POST(request({host:'127.0.0.1:'+port,origin:'http://127.0.0.1:'+(port===3006?13006:3006)}))).status,403));
    }
    for(const host of ['example.com:3006','0.0.0.0:3006','127.0.0.1:3197']) {
      await test(routeName+' refuses unapproved host '+host,async()=>assert.equal((await route.POST(request({host,origin:'http://'+host}))).status,403));
    }
  }
  const savedEnvironment={};
  const environmentNames=['NODE_ENV','NEXUS_DFP_STORE_ENABLED','NEXUS_SEVERITY_STORE_ENABLED','NEXUS_DFP_STORE_ALLOWED_ORIGINS','NEXUS_SEVERITY_ALLOWED_ORIGINS'];
  for(const name of environmentNames)savedEnvironment[name]=process.env[name];
  try {
    process.env.NODE_ENV='production';process.env.NEXUS_DFP_STORE_ENABLED='1';process.env.NEXUS_SEVERITY_STORE_ENABLED='1';
    const origins=[3006,13006,3196].flatMap(port=>['127.0.0.1','localhost'].map(host=>'http://'+host+':'+port));
    process.env.NEXUS_DFP_STORE_ALLOWED_ORIGINS=origins.join(',');process.env.NEXUS_SEVERITY_ALLOWED_ORIGINS=origins.join(',');
    const legacyOverrides={...overrides,'node:child_process':uri(`export function execFile(executable,args,options,callback){
      globalThis.__legacyReaderCalls++;try{callback(null,{stdout:JSON.stringify(globalThis.__legacyProvider(args))})}catch(error){callback(error)}}`)};
    for(const name of ['dfp-step120-store-event-scores','severity-score-store-event-scores']) {
      const route=await import(await moduleUrl(path.join(ROOT,'app/api/nexus/v1',name,'route.ts'),legacyOverrides));
      globalThis.__legacyProvider=args=>{
        const requested=JSON.parse(args.at(-1));
        if(name==='dfp-step120-store-event-scores')return {source:'step120_dynamic_store',experimental:true,calibrated:false,source_gates_approved:false,snapshot_only:true,continuous_scoring_implemented:false,scores:[],statuses:requested.map(event_uid=>({event_uid,status:'not_in_store'}))};
        return {source:'verified_severity_score_store',processing_mode:'mixed_verified_checks',production_ready:false,automated_response_allowed:false,scores:[],statuses:requested.map(event_uid=>({event_uid,status:'not_in_store'}))};
      };
      function legacyRequest(host,origin,extra={}) {
        return new Request('http://127.0.0.1:3196/api/test',{method:'POST',headers:{host,origin,authorization:'Basic fixture','content-type':'application/json',...extra},body:JSON.stringify({event_uids:[ids[0]]})});
      }
      for(const port of [3006,13006]) {
        for(const host of ['127.0.0.1','localhost']) {
          await test(name+' preserves legacy evidence on production '+host+':'+port,async()=>{
            globalThis.__legacyReaderCalls=0;
            const response=await route.POST(legacyRequest(host+':'+port,'http://'+host+':'+port));
            assert.equal(response.status,200);assert.equal(globalThis.__legacyReaderCalls,1);
            assert.equal((await response.json()).scores.length,0);
          });
        }
        await test(name+' no legacy read without production authentication '+port,async()=>{
          globalThis.__legacyReaderCalls=0;
          assert.equal((await route.POST(legacyRequest('127.0.0.1:'+port,'http://127.0.0.1:'+port,{authorization:'wrong'}))).status,401);
          assert.equal(globalThis.__legacyReaderCalls,0);
        });
        await test(name+' legacy rejects mismatched tunnel origin '+port,async()=>assert.equal((await route.POST(legacyRequest('127.0.0.1:'+port,'http://127.0.0.1:'+(port===3006?13006:3006)))).status,403));
        await test(name+' legacy rejects production cross-site '+port,async()=>assert.equal((await route.POST(legacyRequest('127.0.0.1:'+port,'http://127.0.0.1:'+port,{'sec-fetch-site':'cross-site'}))).status,403));
      }
      const setting=name==='dfp-step120-store-event-scores'?'NEXUS_DFP_STORE_ALLOWED_ORIGINS':'NEXUS_SEVERITY_ALLOWED_ORIGINS';
      process.env[setting]='http://example.com:3006';
      await test(name+' legacy rejects non-loopback configured origin',async()=>assert.equal((await route.POST(legacyRequest('example.com:3006','http://example.com:3006'))).status,503));
      process.env[setting]=origins.join(',');
    }
  } finally {
    for(const name of environmentNames) {
      if(savedEnvironment[name]===undefined)delete process.env[name];else process.env[name]=savedEnvironment[name];
    }
  }
  console.log(JSON.stringify({status:'DFP_V3_SHADOW_CONTRACT_FIXTURES_PASS',passed:cases.length,
    actual_next_server_started:false,python_reader_executed:false,gpu_used:false,production_changed:false},null,2));
})().catch(error=>{console.error(error);process.exitCode=1});
