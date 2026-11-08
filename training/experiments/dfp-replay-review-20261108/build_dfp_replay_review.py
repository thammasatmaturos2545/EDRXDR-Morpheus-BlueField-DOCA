"""Offline pinned DFP replay diagnostics; no inference, threshold or publication."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, sys, tempfile
os.umask(0o077)
REPO=Path('/home/saiuser/EDRXDR-Morpheus')
BASE=Path('/mnt/nexus-copilot-mQTssj')
SCORES=BASE/'dfp-observed-nativecpu-1y1bkx6w/results/scores-private.json'
BINDING=BASE/'dfp-model-binding-ypgy8kyc/binding-private.json'
SCORES_SHA='65d17be6af0b84b31584567940c9539eea41eeda826b390ba201da12676f7272'
BINDING_SHA='81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d'
sys.path.insert(0,str(REPO/'frontend/server'))
import decision_review as review
sys.path.insert(0,str(REPO/'training/experiments/dfp-replay-context-20261108'))
from dfp_context import select_context, stamp
sha=lambda raw:hashlib.sha256(raw).hexdigest()
canonical=lambda value:review.canonical(value).encode()
def need(ok,message):
    if not ok:raise ValueError(message)
def pinned(path,digest):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=2*1024*1024,'Input path/bound')
    raw=path.read_bytes();need(sha(raw)==digest,'Input pin mismatch');return raw

data=review.parse_json(pinned(SCORES,SCORES_SHA))
pinned(BINDING,BINDING_SHA)
need(data['binding_sha256']==BINDING_SHA,'External model binding mismatch')
need(data['detection_quality_accepted'] is False and data['automated_response_allowed'] is False,'Unsupported promotion')
rows=data['scores']
need(len(rows)==62 and len(data['models'])==2,'Pinned cohort mismatch')
models={r['subject_ref']:r['model_sha256'] for r in data['models']}
need(len(models)==2 and set(models)=={r['subject_ref'] for r in rows},'Account model mismatch')
selected=[]
for subject in sorted(models):
    row=max((r for r in rows if r['subject_ref']==subject),key=lambda r:stamp(r['window_end_utc']))
    # Pure validator checks every row and all cross-account membership on each call.
    result=select_context(rows,models,dict(endpoint_id='003',subject_ref=subject,
        event_time_utc=row['window_end_utc'],source_mode='replay'))
    need(result['status']=='matched_replay_context','Replay selection mismatch')
    need(result['context']['window_ref']==row['window_ref'] and result['context']['score']==row['score'],'Score binding mismatch')
    selected.append(row)
    held=select_context(rows,models,dict(endpoint_id='003',subject_ref=subject,
        event_time_utc=row['window_end_utc'],source_mode='controlled-test'))
    need(held['status']=='unavailable','Replay promoted to current context')

records=[]; refs={}
for row in rows:
    ref=sha(canonical(dict(identity_contract='pinned-dfp-score-row-1',source_sha256=SCORES_SHA,
        window_ref=row['window_ref'],row_sha256=sha(canonical(row)))))
    refs[row['window_ref']]=ref
    records.append(dict(record_ref=ref,score_row=row,model_sha256=models[row['subject_ref']]))
artifact=dict(schema_version='pinned-dfp-replay-review-evidence-1',scores_sha256=SCORES_SHA,
    binding_sha256=BINDING_SHA,records=records,
    selection='latest recorded window per account by UTC end time; no score-based selection',
    threshold_selected=False,detection_quality_accepted=False,automated_response_allowed=False)
artifact_raw=canonical(artifact);artifact_sha=sha(artifact_raw)
need(len(artifact_raw)<=512*1024,'Evidence limit')
items=[]
for row in selected:
    z=lambda value:stamp(value).isoformat().replace('+00:00','Z')
    item=dict(alert_id=sha(canonical(dict(contract='dfp-replay-diagnostic-review-1',
        source_sha256=SCORES_SHA,window_ref=row['window_ref'],model_sha256=models[row['subject_ref']]))),
        endpoint_id='003',pipeline='dfp',source_mode='replay',
        event_time=z(row['window_end_utc']),detected_at=z(row['window_end_utc']),
        detector_id='dfp-auth-native-cpu-replay',detector_version='engineering-0',
        feature_contract=row['feature_contract'],coverage_status='incomplete',validation_status='experimental',
        score=row['score'],score_semantics='reconstruction-error',
        findings=['Historical DFP replay diagnostic; this entry is not an alert-threshold crossing.',
            'Selected the latest recorded window for one account by UTC end time; accounts and their models are kept separate.',
            'Window: '+z(row['window_start_utc'])+' to '+z(row['window_end_utc'])+'.',
            'The displayed number is the saved native reconstruction loss, without scaling or probability conversion.'],
        limitations=['Historical replay from November 4-5; it is not current DFP context for the November 8 controlled file finding.',
            'No threshold, attack verdict, representative normal baseline or independent detection-quality acceptance is established.',
            'Window coverage is incomplete; no missing or empty window was fabricated.',
            'The displayed detection time represents the source window end, not an independently recorded inference execution time.',
            'No new inference, training, process response or account-to-writer mapping was performed.'],
        evidence_refs=[dict(record_ref=refs[row['window_ref']],identity_contract='pinned-dfp-score-row-1',sha256=artifact_sha)],
        recommendation=dict(action='investigate',reason='Inspect historical diagnostic provenance only; this entry does not recommend or authorize containment.'))
    items.append(item)
catalog=dict(schema_version='nexus-human-review-v2',generated_at=datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),
    automated_response_allowed=False,items=items)
review.validate_catalog(catalog)
need(len({r['alert_id'] for r in items})==2,'Duplicate review identity')
out=Path(tempfile.mkdtemp(prefix='dfp-replay-review-candidate-',dir=BASE))
for name,raw in [('catalog-private.json',canonical(catalog)),('evidence-private.json',artifact_raw)]:
    with (out/name).open('xb') as f:f.write(raw)
report=dict(status='DFP_REPLAY_DIAGNOSTIC_REVIEW_CANDIDATE_PASS',candidate=str(out),
    source_windows_validated=len(rows),accounts_kept_separate=len(models),diagnostic_items=len(items),
    source_membership_refs_preserved=sum(len(r['record_refs']) for r in rows),
    selection='latest window per account; not highest score',scores_unchanged=True,
    evidence_sha256=artifact_sha,catalog_sha256=sha(canonical(catalog)),
    current_context_attached=False,new_inference_or_training=False,production_store_accessed=False,published=False)
(out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
