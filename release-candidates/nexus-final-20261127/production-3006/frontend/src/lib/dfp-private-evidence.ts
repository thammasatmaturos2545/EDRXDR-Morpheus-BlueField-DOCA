import {projectRiskEvidence} from '@/lib/threat-risk-evidence';

/** Merge disjoint private trials; an overlap needs explicit reconciliation. */
export function mergePrivateDfpEvidence(oldInput: unknown, newInput: unknown, ids: string[]) {
  projectRiskEvidence(oldInput,ids);
  projectRiskEvidence(newInput,ids);
  const oldData=oldInput as {source:string;statuses:{event_uid:string;status:string}[];scores:Record<string,unknown>[]};
  const newData=newInput as typeof oldData;
  if(oldData.source!=='dfp_private_candidate_store'||newData.source!=='dfp_private_candidate_store')
    throw new Error('Unexpected private DFP provider');
  const oldStatuses=new Map(oldData.statuses.map(row=>[row.event_uid,row.status]));
  const newStatuses=new Map(newData.statuses.map(row=>[row.event_uid,row.status]));
  const oldScores=new Map(oldData.scores.map(row=>[row.event_uid,row]));
  const newScores=new Map(newData.scores.map(row=>[row.event_uid,row]));
  const scores:Record<string,unknown>[]=[];
  const statuses=ids.map(event_uid=>{
    const oldStatus=oldStatuses.get(event_uid)!;
    const newStatus=newStatuses.get(event_uid)!;
    if(oldStatus!=='not_in_store'&&newStatus!=='not_in_store')throw new Error('Overlapping private DFP evidence');
    const useNew=newStatus!=='not_in_store';
    const status=useNew?newStatus:oldStatus;
    if(status==='scored_snapshot')scores.push((useNew?newScores:oldScores).get(event_uid)!);
    return {event_uid,status};
  });
  const combined={source:'dfp_private_candidate_store',experimental:true,calibrated:false,
    source_gates_approved:false,snapshot_only:true,continuous_scoring_implemented:false,statuses,scores};
  projectRiskEvidence(combined,ids);
  return combined;
}
