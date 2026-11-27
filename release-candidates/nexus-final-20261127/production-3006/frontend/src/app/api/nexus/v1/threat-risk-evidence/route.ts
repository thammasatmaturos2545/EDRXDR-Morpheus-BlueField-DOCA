import { NextResponse } from 'next/server';
import { requireHistoryAuth } from '@/lib/history-auth';
import { projectRiskEvidence } from '@/lib/threat-risk-evidence';
import { readExperimentalDfp } from '@/lib/experimental-dfp-bridge';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
const HEADERS = {'Cache-Control':'private, no-store, max-age=0', 'X-Content-Type-Options':'nosniff'};
function reply(value: unknown, status=200) {return NextResponse.json(value,{status,headers:HEADERS});}
export async function POST(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;
  const host = request.headers.get('host');
  const origin = request.headers.get('origin');
  const allowed = ['http://127.0.0.1:3192','http://localhost:3192','http://127.0.0.1:3195','http://localhost:3195','http://127.0.0.1:3196','http://localhost:3196','http://127.0.0.1:3006','http://localhost:3006','http://127.0.0.1:13006','http://localhost:13006'];
  if (!host || !allowed.some(x=>new URL(x).host===host) || request.headers.get('sec-fetch-site')==='cross-site' ||
      (origin !== null && (!allowed.includes(origin) || new URL(origin).host!==host)))
    return reply({error:'Invalid origin or host'},403);
  let ids: string[];
  try {
    if (!request.body) throw new Error('Missing body');
    const reader=request.body.getReader();
    const chunks: Uint8Array[]=[];
    let total=0;
    try {
      while (true) {
        const {done,value}=await reader.read();
        if(done)break;
        total+=value.byteLength;
        if(total>8000){await reader.cancel();throw new Error('Body limit');}
        chunks.push(value);
      }
    } finally {reader.releaseLock();}
    const bytes=new Uint8Array(total);
    let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength;}
    const body=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    if(!body || typeof body!=='object' || Array.isArray(body) || Object.keys(body).length!==1 || !Object.hasOwn(body,'event_uids'))throw new Error('Invalid object');
    ids=body.event_uids;
    if(!Array.isArray(ids)||ids.length<1||ids.length>100||!ids.every(x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x))||new Set(ids).size!==ids.length)throw new Error('Invalid UID list');
  } catch {return reply({error:'Invalid request'},400);}
  try {
    return reply(projectRiskEvidence(await readExperimentalDfp(ids),ids));
  } catch {return reply({error:'Risk evidence unavailable; no assessment produced'},503);}
}
