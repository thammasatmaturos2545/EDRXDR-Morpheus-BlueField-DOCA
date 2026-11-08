const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const original = fs.readFileSync(path.join(__dirname, 'decision-review.cjs'), 'utf8');
const prefix = original.slice(0, original.indexOf('async function main()'));
assert(prefix.length > 0 && prefix.length < original.length);
const helper = { require, __dirname, Buffer, URL, Request, Response, Headers,
  ReadableStream, AbortSignal, setImmediate, setTimeout, clearTimeout,
  console, exports: {}, process: {env:{}} };
vm.runInNewContext(prefix+'\nglobalThis.helpers={Node,fixture,find,tick};', helper);
const {Node, fixture, find, tick} = helper.helpers;
function browser(fetcher) {
  const ids=['status','list','auth','filter','reload','review-login',
    'review-login-name','review-login-password','review-logout'];
  const elements=Object.fromEntries(ids.map(id=>[id,new Node('div')]));
  elements.filter.value='all';
  const scope={document:{getElementById:id=>elements[id],createElement:tag=>new Node(tag)},
    fetch:fetcher,AbortSignal,TextEncoder,Uint8Array,
    btoa:text=>Buffer.from(text,'binary').toString('base64'),
    crypto:{getRandomValues:bytes=>require('node:crypto').webcrypto.getRandomValues(bytes)}};
  for(const key of ['localStorage','sessionStorage']) Object.defineProperty(scope,key,{
    get(){throw Error('Credentials must never enter browser storage');}});
  vm.runInNewContext(fs.readFileSync(path.join(root,'public/nexus/decision-review.js'),'utf8'),scope);
  return elements;
}
const username='synthetic-reviewer';
const password='synthetic-password-ทดสอบ';
const header='Basic '+Buffer.from(username+':'+password,'utf8').toString('base64');
const reply=(status,body)=>({status,ok:status===200,json:async()=>body});
async function login(ui,secret=password){
  ui['review-login-name'].value=username;
  ui['review-login-password'].value=secret;
  await ui['review-login'].events.submit({preventDefault(){}});
}
async function main(){
  let posts=0, rejected=false;
  const ui=browser(async(url,opts)=>{
    assert.equal(url,'/api/nexus/v1/decisions');
    assert.equal(opts.credentials,'omit');
    if(opts.headers?.Authorization!==header || rejected) return reply(401,{error:'AUTH_REQUIRED'});
    if(opts.method==='POST'){
      posts++; const body=JSON.parse(opts.body);
      return reply(200,{response_executed:false,decision:{request_id:body.request_id,alert_revision:body.alert_revision}});
    }
    return reply(200,fixture());
  });
  await tick(); assert.equal(ui.auth.hidden,false);
  await login(ui); assert.equal(ui.list.children.length,1);
  assert.equal(ui['review-login-password'].value,'');
  const save=find(ui.list,n=>n.className==='save');
  const reason=find(ui.list,n=>n.maxLength===500);
  const action=find(ui.list,n=>n.children?.some(c=>c.value==='investigating'));
  assert(save&&reason&&action);
  reason.value='Synthetic named reviewer integration check'; action.value='investigating';
  await save.events.click(); assert.equal(posts,1);
  console.log('PASS explicit UTF-8 reviewer credentials on GET and POST; password input cleared');
  rejected=true;
  await ui.reload.events.click();
  assert.equal(ui.list.children.length,0); assert.equal(ui.auth.hidden,false);
  rejected=false;
  await ui.reload.events.click(); assert.equal(ui.list.children.length,0);
  await login(ui,'wrong-password-123456');
  assert.equal(ui.list.children.length,0); assert.equal(ui['review-login-password'].value,'');
  await login(ui); assert.equal(ui.list.children.length,1);
  ui['review-logout'].events.click();
  assert.equal(ui.list.children.length,0); assert.equal(ui.auth.hidden,false);
  await ui.reload.events.click(); assert.equal(ui.list.children.length,0);
  console.log('PASS bad credentials, auth loss and logout clear session and stale facts without browser credential fallback');
  let release;
  const late=browser(async(url,opts)=>{
    assert.equal(opts.credentials,'omit');
    if(!opts.headers?.Authorization) return reply(401,{});
    return await new Promise(resolve=>{release=resolve;});
  });
  await tick(); const pending=login(late); await tick();
  late['review-logout'].events.click();
  release(reply(200,fixture())); await pending;
  assert.equal(late.list.children.length,0); assert.equal(late.auth.hidden,false);
  console.log('PASS late authenticated response cannot restore facts after logout');
  console.log('NAMED_REVIEW_LOGIN_REGRESSION_PASS; synthetic credentials only; no private store');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
