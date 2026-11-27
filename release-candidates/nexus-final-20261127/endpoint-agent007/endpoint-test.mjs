import http from 'node:http';
import {readFileSync} from 'node:fs';
import {randomBytes} from 'node:crypto';
import {
  generateAuthenticationOptions,
  verifyAuthenticationResponse
} from '@simplewebauthn/server';

const c = JSON.parse(readFileSync('credential-public.json'));
const credential = {
  id: c.id,
  publicKey: Buffer.from(c.publicKey, 'base64url'),
  counter: c.counter
};

const origin = 'http://localhost:39289';
const token = randomBytes(32).toString('hex');
let pending = null;

const server = http.createServer(async (req, res) => {
  function reply(status, data) {
    res.writeHead(status, {
      'Content-Type':'application/json',
      'Cache-Control':'no-store'
    });
    res.end(JSON.stringify({
      ...data,
      dispatch_executed:false
    }));
  }

  if (req.headers.host !== 'localhost:39289')
    return reply(403, {reason:'HOST_DENIED'});

  if (req.method === 'GET' && req.url === '/bundle.js') {
    res.writeHead(200, {'Content-Type':'application/javascript'});
    return res.end(readFileSync(
      'node_modules/@simplewebauthn/browser/dist/bundle/index.umd.min.js'
    ));
  }

  if (req.method === 'GET' && req.url === '/') {
    res.writeHead(200, {'Content-Type':'text/html'});
    return res.end(`
      <h2>NEXUS Endpoint Verification — TEST ONLY</h2>
      <input id="token" type="password" placeholder="Test token">
      <button onclick="run()">Verify Endpoint</button>
      <pre id="result"></pre>
      <script src="/bundle.js"></script>
      <script>
      async function call(path, body={}) {
        return fetch(path,{
          method:'POST',
          headers:{
            'Content-Type':'application/json',
            'Authorization':'Bearer '+document.getElementById('token').value
          },
          body:JSON.stringify(body)
        }).then(r=>r.json());
      }
      async function run(){
        const out=document.getElementById('result');
        try {
          const p=await call('/prepare');
          if(!p.options) throw Error(p.reason);
          const proof=await SimpleWebAuthnBrowser.startAuthentication({
            optionsJSON:p.options
          });
          const body={request_id:p.request_id,proof};
          const v=await call('/verify',body);
          if(!v.ok) throw Error(v.reason);
          const replay=await call('/verify',body);
          if(replay.reason!=='CHALLENGE_DENIED')
            throw Error('REPLAY_TEST_FAILED');
          out.textContent='ENDPOINT VERIFICATION & REPLAY: PASS';
        } catch(e){out.textContent=e.message;}
      }
      </script>
    `);
  }

  if(req.method !== 'POST' ||
     req.headers.origin !== origin ||
     req.headers.authorization !== 'Bearer '+token)
    return reply(403,{reason:'ACCESS_DENIED'});

  try {
    let raw='';
    for await(const chunk of req){
      raw+=chunk;
      if(Buffer.byteLength(raw)>65536)
        throw Error('BODY_TOO_LARGE');
    }
    const body=JSON.parse(raw);

    if(req.url==='/prepare'){
      const options=await generateAuthenticationOptions({
        rpID:'localhost',
        userVerification:'required',
        allowCredentials:[{id:credential.id}]
      });
      pending={
        request_id:randomBytes(16).toString('hex'),
        challenge:options.challenge,
        expires:Date.now()+60000
      };
      return reply(200,{
        request_id:pending.request_id,options
      });
    }

    if(req.url==='/verify'){
      const p=pending;
      if(!p || Date.now()>=p.expires ||
         body.request_id!==p.request_id)
        return reply(403,{reason:'CHALLENGE_DENIED'});

      pending=null;

      const v=await verifyAuthenticationResponse({
        response:body.proof,
        expectedChallenge:p.challenge,
        expectedOrigin:origin,
        expectedRPID:'localhost',
        credential,
        requireUserVerification:true
      });

      if(!v.verified) throw Error('VERIFICATION_FAILED');

      credential.counter=v.authenticationInfo.newCounter;
      console.log('ENDPOINT_REQUEST_VERIFIED: PASS');
      return reply(200,{ok:true});
    }

    return reply(404,{reason:'ROUTE_DENIED'});
  }catch{
    return reply(403,{reason:'VERIFICATION_DENIED'});
  }
});

server.listen(39289,'127.0.0.1',()=>{
  console.log('ENDPOINT_TEST_READY');
  console.log('TEST_TOKEN:',token);
});

setTimeout(()=>process.exit(0),600000);
