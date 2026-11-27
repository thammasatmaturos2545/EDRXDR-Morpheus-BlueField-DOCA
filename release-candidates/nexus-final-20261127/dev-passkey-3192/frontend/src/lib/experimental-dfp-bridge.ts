import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mergeDfpEvidence } from '@/lib/threat-risk-evidence';
import {mergePrivateDfpEvidence} from '@/lib/dfp-private-evidence';
import {readVerifiedShadowScores} from '@/lib/experimental-shadow-reader';
const execute = promisify(execFile);
export async function readExperimentalDfp(ids: string[]) {
  const paths = [
    '/mnt/nexus-risk-work-20261121/endpoint-score-column-h4ru63bq/risk_lineage_reader_candidate.py',
    '/mnt/nexus-risk-work-20261121/dfp-ui-bridge-candidate-kp27xo33/candidate_reader.py',
  ];
  const [outputs,shadow] = await Promise.all([
    Promise.all(paths.map(path=>execute('/usr/bin/python3',
      ['-I','-B',path,JSON.stringify(ids)],{timeout:8000,maxBuffer:1048576}))),
    readVerifiedShadowScores(ids),
  ]);
  const privateEvidence=JSON.parse(outputs[1].stdout);
  return mergeDfpEvidence(JSON.parse(outputs[0].stdout),
    shadow===null?privateEvidence:mergePrivateDfpEvidence(privateEvidence,shadow,ids),ids);
}
