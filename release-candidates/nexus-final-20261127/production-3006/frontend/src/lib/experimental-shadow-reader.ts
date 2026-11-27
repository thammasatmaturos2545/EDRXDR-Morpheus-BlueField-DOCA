import {createHash} from 'node:crypto';
import {lstat,readFile,realpath} from 'node:fs/promises';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {projectRiskEvidence} from '@/lib/threat-risk-evidence';

type Env=Record<string,string|undefined>;
const execute=promisify(execFile);

export function shadowReaderConfig(env:Env) {
  const enabled=env.NEXUS_DFP_SHADOW_READER_ENABLED;
  if(enabled===undefined||enabled==='0')return null;
  if(enabled!=='1')throw new Error('Invalid experimental reader switch');
  const path=env.NEXUS_DFP_SHADOW_READER_PATH;
  const sha256=env.NEXUS_DFP_SHADOW_READER_SHA256;
  if(!path||!/^\/mnt\/nexus-risk-work-20261121\/dfp-shadow-reader-[a-z0-9_]{6,32}\/shadow_reader\.py$/.test(path)
    ||!sha256||!/^[a-f0-9]{64}$/.test(sha256))throw new Error('Invalid experimental reader configuration');
  return {path,sha256};
}

/** Never starts inference. Missing/invalid enabled evidence fails closed. */
export async function readVerifiedShadowScores(ids:string[],env:Env=process.env) {
  const config=shadowReaderConfig(env);
  if(config===null)return null;
  if(!Array.isArray(ids)||ids.length<1||ids.length>100||!ids.every(id=>typeof id==='string'&&/^[a-f0-9]{64}$/.test(id))
    ||new Set(ids).size!==ids.length)throw new Error('Invalid DFP event identifiers');
  const stats=await lstat(config.path);
  if(!stats.isFile()||stats.isSymbolicLink()||stats.size>65536||(stats.mode&0o077)!==0
    ||(typeof process.getuid==='function'&&stats.uid!==process.getuid())
    ||await realpath(config.path)!==config.path)throw new Error('Experimental reader file unavailable');
  const source=await readFile(config.path);
  if(createHash('sha256').update(source).digest('hex')!==config.sha256)throw new Error('Experimental reader hash mismatch');
  const current=await lstat(config.path);
  if(current.ino!==stats.ino||current.size!==stats.size||current.mtimeMs!==stats.mtimeMs)
    throw new Error('Experimental reader changed during verification');
  const output=await execute('/usr/bin/python3',['-I','-B',config.path,JSON.stringify(ids)],{timeout:8000,maxBuffer:1048576});
  const data=JSON.parse(output.stdout);
  if(data.source!=='dfp_private_candidate_store')throw new Error('Unexpected experimental reader provider');
  projectRiskEvidence(data,ids);
  return data;
}
