export const MODEL = 'b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e';
export const POLICY = 'threat-risk-evidence-contract-v0-draft';
const hex = (x: unknown) => typeof x === 'string' && /^[0-9a-f]{64}$/.test(x);
function need(ok: unknown): asserts ok { if (!ok) throw new Error('Invalid risk evidence'); }
function object(x: unknown): Record<string, unknown> {
  need(x !== null && typeof x === 'object' && !Array.isArray(x));
  return x as Record<string, unknown>;
}
export function projectRiskEvidence(input: unknown, ids: string[]) {
  need(ids.length >= 1 && ids.length <= 100 && ids.every(hex) && new Set(ids).size === ids.length);
  const data = object(input);
  need(['step120_dynamic_store','dfp_private_candidate_store','dfp_combined_experimental_store'].includes(String(data.source)) && data.experimental === true && data.calibrated === false);
  need(data.source_gates_approved === false && data.snapshot_only === true && data.continuous_scoring_implemented === false);
  need(Array.isArray(data.statuses) && data.statuses.length === ids.length);
  need(Array.isArray(data.scores) && data.scores.length <= ids.length);
  const statuses = new Map<string, string>();
  for (const raw of data.statuses) {
    const item = object(raw);
    need(typeof item.event_uid === 'string' && ids.includes(item.event_uid) && !statuses.has(item.event_uid));
    need(['scored_snapshot', 'pending_window', 'not_in_store'].includes(String(item.status)));
    statuses.set(item.event_uid, String(item.status));
  }
  const scores = new Map<string, Record<string, unknown>>();
  for (const raw of data.scores) {
    const item = object(raw);
    need(typeof item.event_uid === 'string' && statuses.get(item.event_uid) === 'scored_snapshot' && !scores.has(item.event_uid));
    need(item.model_sha256 === MODEL);
    need(data.source === 'step120_dynamic_store' ? item.score_origin === 'step120_store' :
      data.source === 'dfp_private_candidate_store' ? item.score_origin === 'private_candidate_job' :
      ['step120_store','private_candidate_job'].includes(String(item.score_origin)));
    need(typeof item.raw_anomaly_score === 'number' && Number.isFinite(item.raw_anomaly_score) && item.raw_anomaly_score >= 0);
    need(item.score_scope === 'subject_5min_window');
    const cpu = item.ai_status === 'experimental_cpu_scored_uncalibrated';
    if (cpu) {
      need(item.score_origin === 'private_candidate_job');
      need(item.inference_device === 'cpu');
      need(item.inference_backend === 'native_morpheus_dfp_cpu');
      need(item.gpu_inference_executed === false);
      need(!Object.hasOwn(item, 'gpu_backend'));
    } else {
      need(item.gpu_backend === 'native_morpheus_dfp');
      need(item.inference_device !== 'cpu');
      need(!Object.hasOwn(item, 'inference_backend'));
    }
    need(item.ai_severity === null && item.ai_risk_level === null && item.risk_level === null);
    need(item.risk_status === 'not_assessed' && item.risk_evidence_contract === 'risk-lineage-v0-draft');
    need(['source_coverage_accepted', 'source_sync_completeness_validated', 'eligibility_policy_approved'].every(k => item[k] === false));
    need(typeof item.window_revision === 'number' && Number.isSafeInteger(item.window_revision) && item.window_revision > 0);
    need(typeof item.window_start_utc === 'string' && Number.isFinite(Date.parse(item.window_start_utc)));
    const lineage = object(item.lineage);
    need(['window_key_sha256', 'subject_ref_sha256', 'endpoint_ref_sha256', 'result_sha256_reference', 'candidate_sha256_reference'].every(k => hex(lineage[k])));
    need(lineage.store_membership_checked === true && lineage.store_subject_endpoint_match_checked === true && lineage.current_window_revision_checked === true);
    need(lineage.artifact_files_rehashed === false && lineage.agent_model_scope_approved === false);
    if(item.score_origin === 'private_candidate_job') {
      need(lineage.source_membership_reconciled_at_read === true &&
        lineage.store_kind === 'private_candidate_job');
      if (cpu) {
        need(hex(lineage.cpu_evidence_sha256));
        need(!Object.hasOwn(lineage, 'experimental_job_scope_sha256'));
        need(lineage.score_artifact_files_rehashed === true);
      } else {
        need(hex(lineage.experimental_job_scope_sha256));
        need(!Object.hasOwn(lineage, 'cpu_evidence_sha256'));
      }
    }
    scores.set(item.event_uid, item);
  }
  const blockers = ['agent_model_scope_unverified', 'artifact_file_integrity_not_rechecked', 'source_and_window_gates_unapproved', 'risk_policy_and_calibration_unapproved'];
  const items = ids.map(event_uid => {
    const status = statuses.get(event_uid);
    need(status);
    const score = scores.get(event_uid);
    need((status === 'scored_snapshot') === Boolean(score));
    return {
      event_uid, risk_status: status === 'pending_window' ? 'pending' : status === 'not_in_store' ? 'insufficient_evidence' : 'not_assessed',
      risk_level: null, risk_score: null, policy_version: POLICY,
      reasons: score ? blockers : [status === 'pending_window' ? 'dfp_window_pending' : 'no_stored_dfp_score'],
      evidence: score ? {raw_dfp_score: score.raw_anomaly_score, model_sha256: MODEL,
        window_start_utc: score.window_start_utc, window_revision: score.window_revision,
        ...(score.inference_device === 'cpu' ? {
          inference_device: 'cpu',
          inference_backend: 'native_morpheus_dfp_cpu',
          gpu_inference_executed: false
        } : {}),
        lineage: score.lineage} : null,
    };
  });
  return {source: 'threat_risk_evidence_candidate', policy_version: POLICY, experimental: true,
    calibrated: false, production_ready: false, automated_response_allowed: false,
    snapshot_only: true, continuous_dfp_approved: false, items};
}

export function mergeDfpEvidence(oldInput: unknown, newInput: unknown, ids: string[]) {
  const oldData = object(oldInput), newData = object(newInput);
  need(oldData.source === 'step120_dynamic_store' && newData.source === 'dfp_private_candidate_store');
  projectRiskEvidence(oldData, ids); projectRiskEvidence(newData, ids);
  const oldStatuses = new Map((oldData.statuses as Record<string,string>[]).map(x=>[x.event_uid,x.status]));
  const newStatuses = new Map((newData.statuses as Record<string,string>[]).map(x=>[x.event_uid,x.status]));
  const oldScores = new Map((oldData.scores as Record<string,unknown>[]).map(x=>[x.event_uid,x]));
  const newScores = new Map((newData.scores as Record<string,unknown>[]).map(x=>[x.event_uid,x]));
  const statuses: {event_uid:string,status:string}[] = [];
  const scores: Record<string,unknown>[] = [];
  for(const id of ids) {
    const oldStatus=oldStatuses.get(id)!, newStatus=newStatuses.get(id)!;
    // Overlap is ambiguous until reconciled. Never silently choose a store.
    need(oldStatus === 'not_in_store' || newStatus === 'not_in_store');
    const useNew=newStatus !== 'not_in_store';
    const status=useNew?newStatus:oldStatus;
    statuses.push({event_uid:id,status});
    if(status === 'scored_snapshot') scores.push((useNew?newScores:oldScores).get(id)!);
  }
  const combined={source:'dfp_combined_experimental_store',experimental:true,calibrated:false,
    source_gates_approved:false,snapshot_only:true,continuous_scoring_implemented:false,statuses,scores};
  projectRiskEvidence(combined, ids);
  return combined;
}
