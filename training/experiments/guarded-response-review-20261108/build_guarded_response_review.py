"""Build a redacted controlled-response catalog candidate. No live store writes."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, stat, sys, tempfile

os.umask(0o077)
BASE = Path('/mnt/nexus-copilot-mQTssj')
SOURCE = BASE/'guarded-controller-candidate-fxxdj_uv'
RUN = Path('/var/tmp/edrxdr-response-lab/run-guarded-jgwfl8ai')
REPO = Path('/home/saiuser/EDRXDR-Morpheus')
sys.path.insert(0, str(REPO/'frontend/server'))
import decision_review as review
sys.path.insert(0, str(SOURCE))
from endpoint_lab_rule_20261106 import Rule, RULE_ID
sha = lambda raw: hashlib.sha256(raw).hexdigest()
canonical = lambda obj: review.canonical(obj).encode()
def need(ok, message):
    if not ok: raise ValueError(message)
def read(p):
    need(p.resolve() == p, 'Redirected evidence path')
    info=p.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
         and info.st_nlink==1 and info.st_size<=2*1024*1024, 'Evidence scope')
    raw=p.read_bytes(); after=p.stat()
    need((info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)==
         (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns), 'Evidence changed')
    return raw

manifest=review.parse_json(read(SOURCE/'source-sha256.json'))
for name,digest in manifest.items():
    need(Path(name).name==name and sha(read(SOURCE/name))==digest, 'Source binding mismatch')
raw=read(RUN/'audit-private.jsonl')
audit_sha=sha(raw)
need(audit_sha=='fad0d5441107adb1af20e1d698208a7a9930360cb979868e4c8ca9b272e26b8d','Audit pin mismatch')
rows=[review.parse_json(line) for line in raw.splitlines()]
need(0<len(rows)<=256,'Audit record bound; never truncate')
summary=review.parse_json(read(RUN/'public-summary.json'))
need(summary['status']=='GUARDED_ENROLLED_SIMULATOR_RESPONSE_PASS'
     and summary['audit_sha256']==audit_sha
     and summary['rule_response_count']==1 and summary['cleanup_signal_count']==0
     and summary['production_response_enabled'] is False,'Summary mismatch')
cases={r['case']:r for r in summary['cases']}
need(set(cases)=={'quiet','bulk','rename','rewrite-rename'},'Case membership mismatch')
for case,row in cases.items():
    need(row['cleanup_signal_count']==0,'Unexpected cleanup')
    need(row['rule_response_count']==(1 if case=='rewrite-rename' else 0),'Case response mismatch')
    need(row['child_return_code']==(-15 if case=='rewrite-rename' else 0),'Case completion mismatch')
need(cases['rewrite-rename']['renamed_helper_files']==6,'Unexpected changed file count')
find=lambda kind:[(i,r) for i,r in enumerate(rows) if r['event']==kind]
intents,posts,matches,prearms=find('signal_intent'),find('signal_postcondition'),find('lab_rule_match'),find('lab_response_prearmed')
need(len(intents)==len(posts)==len(matches)==1 and len(prearms)==4,'Unexpected response accounting')
ii,intent=intents[0]; pi,post=posts[0]; mi,match=matches[0]
binding=intent['authorization_binding']
need(binding==post['authorization_binding'] and binding['action']=='SIGTERM'
     and intent['purpose']=='rule_response' and intent['decision_ref']==binding['evidence_ref']
     and intent['identity_rechecked'] is True and post['return_code']==-15
     and post['exited_after_signal'] is True and mi<ii<pi,'Signal binding mismatch')
pre=[(i,r) for i,r in prearms if all(r[k]==binding[k] for k in ('run_ref','child_ref'))]
need(len(pre)==1 and pre[0][0]<mi and pre[0][1]['rule_sha256']==manifest['endpoint_lab_rule_20261106.py'],'Prearm mismatch')
need(match['case']=='rewrite-rename' and match['rule']['evidence_sha256']==binding['evidence_ref'],'Rule/evidence mismatch')

# Independently replay every recorded file event in each case; no recorded event is dropped.
names={f'sample-{i:02d}.txt' for i in range(12)}
replayed=[]
for case in ('quiet','bulk','rename','rewrite-rename'):
    rule=Rule(names)
    for i,row in enumerate(rows):
        if row.get('case')==case and row['event']=='file_event':
            decision=rule.feed(row['kind'],row['helper_file_name'],row['rename_cookie'],row['observed_monotonic'])
            if decision is not None: replayed.append((case,decision))
need(replayed==[('rewrite-rename',match['rule'])],'Rule replay mismatch')
refs=[]; records=[]
for i,row in enumerate(rows):
    digest=sha(canonical(row))
    ref=sha(canonical(dict(identity_contract='controlled-response-audit-record-1',audit_sha256=audit_sha,sequence=i,record_sha256=digest)))
    refs.append(ref)
    records.append(dict(record_ref=ref,sequence=i,event=row['event'],source_record_sha256=digest))
artifact=dict(schema_version='controlled-response-evidence-1',source_audit_sha256=audit_sha,
    source_bindings=manifest,records=records,rule_replay_verified=True,
    signal_intent_ref=refs[ii],signal_result_ref=refs[pi],rule_match_ref=refs[mi],
    signal='SIGTERM',child_return_code=-15,renamed_helper_files=6,
    controller_enrolled_child_only=True,writer_process_attributed=False,
    production_response_enabled=False,model_invoked=False)
artifact_raw=canonical(artifact); artifact_sha=sha(artifact_raw)
instant = datetime.fromisoformat(match['utc'].replace('Z', '+00:00'))
need(instant.utcoffset() is not None, 'Audit timezone missing')
when = instant.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
review.timestamp(when)
item=dict(alert_id=sha(canonical(dict(contract='controlled-response-review-1',audit_sha256=audit_sha))),
    endpoint_id='003',pipeline='endpoint-file-behavior',source_mode='controlled-test',
    event_time=when,detected_at=when,detector_id=RULE_ID,detector_version='engineering-1',
    feature_contract='lab-file-processing-events-1',coverage_status='unknown',validation_status='experimental',
    score=match['rule']['matched_distinct_files'],score_semantics='rule-count',
    findings=['Controlled lab rule replay reproduced one rewrite-and-rename match.',
        'The operator-prearmed controller sent SIGTERM to its enrolled simulator child; recorded return code was -15.',
        'The simulator stopped after renaming 6 of 12 helper files; quiet, bulk and rename-only cases had no response.'],
    limitations=['Historical controlled test, not a current production alert or validated ransomware classification.',
        'Inotify does not establish writer-process identity; the target was separately enrolled by the controller.',
        'UTC is controller audit receipt time; the rule uses monotonic processing time.',
        'No DFP/model inference was invoked; no DFP context or score is attached.',
        'This catalog reports a completed lab action and grants no authority for a new action.'],
    evidence_refs=[dict(record_ref=r,identity_contract='controlled-response-audit-record-1',sha256=artifact_sha) for r in refs],
    recommendation=dict(action='investigate',reason='Review the completed controlled-response evidence; do not repeat a process action from this catalog.'))
catalog=dict(schema_version='nexus-human-review-v2',generated_at=datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),
    automated_response_allowed=False,items=[item])
review.validate_catalog(catalog)
need(item['score']==6,'Unexpected rule count')
need(len(artifact_raw)<=512*1024,'Evidence byte bound')
out=Path(tempfile.mkdtemp(prefix='guarded-response-review-candidate-',dir=BASE))
for name,data in [('evidence-private.json',artifact_raw),('catalog-private.json',canonical(catalog))]:
    with (out/name).open('xb') as f:f.write(data)
report=dict(status='GUARDED_RESPONSE_REVIEW_CANDIDATE_PASS',candidate=str(out),catalog_items=1,
    audit_records=len(rows),evidence_refs=len(refs),rule_replay_verified=True,
    intent_result_and_prearm_bound=True,evidence_sha256=artifact_sha,catalog_sha256=sha(canonical(catalog)),
    production_store_accessed=False,published=False,signals_sent_by_builder=0)
(out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
