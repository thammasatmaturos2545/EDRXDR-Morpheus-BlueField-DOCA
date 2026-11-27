import http from 'node:http';
import {readFileSync} from 'node:fs';
import {createHash,sign,verify} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import {
  generateAuthenticationOptions,
  verifyAuthenticationResponse
} from '@simplewebauthn/server';

process.umask(0o077);

const origin='http://localhost:13187';
const c=JSON.parse(readFileSync('credential-public.json'));
const subject=createHash('sha256').update(JSON.stringify({
  id:c.id,publicKey:c.publicKey
})).digest('hex');

const credential={
  id:c.id,
  publicKey:Buffer.from(c.publicKey,'base64url'),
  counter:c.counter
};

const pub=readFileSync('admin-public.pem');
const priv=readFileSync('admin-private.pem');

if(createHash('sha256').update(pub).digest('hex') !==
'c32ce4702295ebc3c422b849baa46bed32b67232a7d0a3c0646f202a4f170a23')
  throw Error('KEY_MISMATCH');

const db=new DatabaseSync('integration-test.sqlite3');

db.exec(`
  PRAGMA synchronous=FULL;
  CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY,
    challenge TEXT NOT NULL,
    ip TEXT NOT NULL,
    operation TEXT NOT NULL,
    grant_hash TEXT NOT NULL,
    expires INTEGER NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
  )
`);

function grant(){
  const raw=readFileSync('dev-grant-test.json');
  const sig=readFileSync('dev-grant-test.sig');
  if(!verify(null,raw,pub,sig)) throw Error('SIGNATURE_DENIED');

  const g=JSON.parse(raw);
  const now=Math.floor(Date.now()/1000);

  if(g.version!==3 ||
     g.subject!==subject ||
     g.audience!=='NEXUS_DEV_TEST_ONLY' ||
     g.agent_id!=='007' ||
     g.duration_seconds!==300 ||
     g.live_dispatch_allowed!==false ||
     g.automated_response_allowed!==false ||
     g.issued_at>now ||
     g.expires_at<=now ||
     g.expires_at-g.issued_at>600)
    throw Error('GRANT_DENIED');

  return {
    ...g,
    hash:createHash('sha256').update(raw).digest('hex')
  };
}

let busy=false;

const server=http.createServer(async(req,res)=>{
  function reply(status,data){
    res.writeHead(status,{
      'Content-Type':'application/json',
      'Access-Control-Allow-Origin':origin,
      'Cache-Control':'no-store',
      'Vary':'Origin'
    });
    res.end(JSON.stringify(data));
  }

  if(req.headers.host!=='localhost:39290' ||
     req.headers.origin!==origin)
    return reply(403,{reason:'ORIGIN_DENIED'});

  if(req.method==='OPTIONS'){
    res.writeHead(204,{
      'Access-Control-Allow-Origin':origin,
      'Access-Control-Allow-Methods':'POST',
      'Access-Control-Allow-Headers':'Content-Type'
    });
    return res.end();
  }

  if(req.method!=='POST' || busy)
    return reply(403,{reason:'REQUEST_DENIED'});

  busy=true;

  try{
    let raw='';
    for await(const chunk of req){
      raw+=chunk;
      if(Buffer.byteLength(raw)>65536)
        throw Error('BODY_TOO_LARGE');
    }

    const b=JSON.parse(raw);
    const g=grant();

    if(!/^[a-f0-9]{32}$/.test(b.request_id))
      throw Error('INVALID_ID');

    if(req.url==='/prepare'){
      if(!['192.0.2.10','198.51.100.20'].includes(b.ip) ||
         !['block','unblock'].includes(b.operation) ||
         !g.allowed_ips.includes(b.ip) ||
         !g.operations.includes(b.operation))
        throw Error('TARGET_DENIED');

      const options=await generateAuthenticationOptions({
        rpID:'localhost',
        userVerification:'required',
        allowCredentials:[{id:credential.id}]
      });

      db.prepare('INSERT INTO requests VALUES(?,?,?,?,?,?,0)')
        .run(b.request_id,options.challenge,b.ip,b.operation,
             g.hash,Math.min(Date.now()+60000,g.expires_at*1000));

      return reply(200,{ok:true,options});
    }

    if(req.url==='/verify'){
      const p=db.prepare('SELECT * FROM requests WHERE id=?')
        .get(b.request_id);

      if(!p || p.used || p.grant_hash!==g.hash ||
         Date.now()>=p.expires)
        throw Error('CHALLENGE_DENIED');

      if(db.prepare(
        'UPDATE requests SET used=1 WHERE id=? AND used=0 AND expires>?'
      ).run(p.id,Date.now()).changes!==1)
        throw Error('REPLAY_DENIED');

      const v=await verifyAuthenticationResponse({
        response:b.proof,
        expectedChallenge:p.challenge,
        expectedOrigin:origin,
        expectedRPID:'localhost',
        credential,
        requireUserVerification:true
      });

      if(!v.verified) throw Error('PASSKEY_DENIED');

      credential.counter=v.authenticationInfo.newCounter;

      execFileSync('python3',['-I','-B','-c',`
import ast,os,stat,json,time,tempfile,sys
from pathlib import Path
tree=ast.parse(Path("handler-v3.candidate.py").read_text())
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="consume_approval")
def require(condition,reason):
    if not condition: raise ValueError(reason)
scope=dict(os=os,stat=stat,json=json,require=require)
exec(compile(ast.Module(body=[fn],type_ignores=[]),"<isolated-handler>","exec"),scope)
r=dict(agent_id="007",ip=sys.argv[1],operation=sys.argv[2],request_id=sys.argv[3])
with tempfile.TemporaryDirectory() as d:
    base=Path(d)
    path=base/"manual-approval.json"
    path.write_text(json.dumps(dict(r,expires_at=int(time.time())+30)))
    path.chmod(0o600)
    scope["consume_approval"](r,base)
    assert not path.exists()
`,p.ip,p.operation,p.id],{timeout:5000});

      const receipt=JSON.stringify({
        mode:'DEV_INTEGRATION_ONLY',
        subject,
        request_id:p.id,
        grant_hash:g.hash,
        agent_id:'007',
        ip:p.ip,
        operation:p.operation,
        duration_seconds:300,
        handler_test:true,
        dispatch_executed:false,
        expires_at:Math.min(
          Math.floor(Date.now()/1000)+30,g.expires_at
        )
      });

      console.log(p.operation.toUpperCase(),
                  'ENDPOINT_AND_HANDLER: PASS');

      return reply(200,{
        ok:true,
        receipt,
        signature:sign(null,Buffer.from(receipt),priv)
          .toString('base64url')
      });
    }

    throw Error('ROUTE_DENIED');

  }catch(e){
    return reply(403,{reason:e.message});
  }finally{
    busy=false;
  }
});

server.listen(39290,'127.0.0.1',()=>{
  console.log('ENDPOINT_INTEGRATION_READY');
  console.log('LIVE_DISPATCH_ENABLED: NO');
});

setTimeout(()=>process.exit(0),600000);
