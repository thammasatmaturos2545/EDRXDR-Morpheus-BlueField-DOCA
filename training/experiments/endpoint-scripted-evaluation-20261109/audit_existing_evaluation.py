"""Audit completed scripted evaluation; optional public-source checkpoint. No new capture."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import argparse,hashlib,json,os,stat,subprocess,sys
BASE=Path('/mnt/nexus-copilot-mQTssj')
WORK=BASE/'endpoint-evaluation-mnt-candidate-mjuuxsuz'
RUN=BASE/'endpoint-evaluation-lab-mjuuxsuz/run-evaluation-xc3tggaq'
REPO=Path('/home/saiuser/EDRXDR-Morpheus')
PUBLIC_PINS={'summary_sha256': '40ecb420cc9af58438763e624e57fab6485d6012ac49a5305616aaf3e21f7340', 'cases': {'quiet-r1': {'events_sha256': '894fbba3c44f33e310e39425600a7c25d4e1c46dddf8461c8bd0f2edd2ccb6ff', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'bulk-write-r1': {'events_sha256': '458d264f2502fbe80cf001c2f1f321c5f90e01262c1081abb340967688a36d87', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'rename-only-r1': {'events_sha256': '9173bcfe971bee71f2d3d912e80423d795cb300fe5546b2ee133e5947cf49469', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'rewrite-rename-r1': {'events_sha256': 'ba9624a359de83578d6114c7e6a040ac621d9f1abf678c70c772d7842044e003', 'matches_sha256': 'f8ded150520b08fce3e09c9c2d7be16f561db5c523ba5de572ebe6139914290f'}, 'benign-update-collision-r1': {'events_sha256': 'a2353c0aca6973026c44f423fb8b77ca678e80734ed7e08127bd7cacef4357d8', 'matches_sha256': 'c8f6825bc722a70ad8ec8cf4109fdc8960efa445830c8c0722651095270a6894'}, 'quiet-r2': {'events_sha256': '6f7313c68488afc06207c4790a61ef8e7589c43dc297b75faf5406ff1794b03d', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'bulk-write-r2': {'events_sha256': '7f0caa4483c7d9e031a4e5766b8cbe075d9854ba996ca220056176d7f7704dc6', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'rename-only-r2': {'events_sha256': '67c48893cfc8fc729666bdf4feed9273e7fc81a85bfb5dacc5e0617db7d7f420', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'rewrite-rename-r2': {'events_sha256': '1a33420d07cb68e881314f9553214e0485c2348e8dc5c56c9c9e8ccfa025ce76', 'matches_sha256': '3633ef4e8c7e36ac4c53835deefc496b7b03e02e8b11bdc95379c044d7d00fd9'}, 'benign-update-collision-r2': {'events_sha256': '69eba553a5a0e21ec1abb2d2817bd7dc657bee0555613b9def9a7de59d41fecc', 'matches_sha256': 'f88b95204cf48fe4c582756d5483693dd249d5293e10511af132b4740442ffbb'}, 'quiet-r3': {'events_sha256': '44623bc1533afdbe998e608125345487f3c8fd7d7972c169c7d3692fec373649', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'bulk-write-r3': {'events_sha256': '09460dabecb7af7418206c6946505c8776d4c58f3f12e49b53cbeb08e483573a', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'rename-only-r3': {'events_sha256': '3fa2d223d9bc15b4728da22da76aa9f0c47f500152c84cb579085b22ad8f543a', 'matches_sha256': '37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570'}, 'rewrite-rename-r3': {'events_sha256': '3a0aca9f4f1147a5d666cea5af6dd5ed703b5ba4b4466602062b49df35a04da1', 'matches_sha256': '9cf6eab1048981ccfde6a8e7b307be458ad6761585574de1a9cc805eabf4da72'}, 'benign-update-collision-r3': {'events_sha256': '6e3fb85935f9f12b23052fed78464066186f0080c46f6fe2470f1b2b02eb9ac2', 'matches_sha256': 'c477bdaa05cbf92cc1dfa42fdf18c0497cf6a531c3dd4e029650fb13faa92aad'}}}
SOURCE_PINS={
'endpoint_eval_contract.py':'d2a665bb5a81e5d5062adf07f07e0871dec9f5086f5fc3fe264b93777ad376b6',
'endpoint_lab_linux_20261106.py':'7ea0c6cc836bfb95c38e047c36ebcc4ae26e63e48fdee9b72667a4e104e9e9a8',
'endpoint_lab_rule_20261106.py':'52baf5c3dac644b038246deb5041f1c1d773d47595f616c0b44559d75d273fc6',
'endpoint_lab_simulator_20261106.py':'7a9086db6f1a14573c3652bb287d24d7fa0a76651a9772fd3b2305f65f634486',
'run_endpoint_evaluation.py':'f4ceab8e6c85431ffe334301d00d0251ad2e1284018139cfefc126e3d794df9d',
'test_endpoint_evaluation.py':'c9923a811a0172bd99d23347baf9b6280e4755b5d80b60c33fdec96193d238df'}
def need(ok,code):
    if not ok:raise ValueError(code)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pairs(items):
    out={}
    for k,v in items:need(k not in out,'DUPLICATE_JSON_KEY');out[k]=v
    return out
def decode(raw):
    def reject(_):raise ValueError('NONFINITE_JSON')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=reject)
def read(p,pin=None):
    need(p.resolve()==p,'REDIRECTED_PATH')
    a=p.lstat();need(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and a.st_nlink==1
        and stat.S_IMODE(a.st_mode)==0o600 and a.st_size<=2*1024*1024,'PRIVATE_FILE_SCOPE')
    raw=p.read_bytes();b=p.lstat()
    need((a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns)==(b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns),'FILE_CHANGED')
    need(pin is None or sha(raw)==pin,'HASH_MISMATCH');return raw
parser=argparse.ArgumentParser();parser.add_argument('--checkpoint-public-source',action='store_true');args=parser.parse_args()
os.umask(0o077)
phase='source_pins'
try:
    need(RUN.resolve()==RUN and RUN.is_relative_to(BASE/'endpoint-evaluation-lab-mjuuxsuz'),'RUN_SCOPE')
    prep=decode(read(WORK/'preparation.json'))
    need(prep['source_sha256']==SOURCE_PINS,'SOURCE_MANIFEST_BINDING')
    sources={n:read(WORK/n,d) for n,d in SOURCE_PINS.items()}
    plan_raw=read(WORK/'evaluation-plan.json','aee1b3d58d8d4577f5ce4d2d8bdbc5e6cd4e3bb5b9626c58bcecccf074e50ab4')
    phase='summary_pin'
    summary_raw=read(RUN/'public-summary.json',PUBLIC_PINS['summary_sha256'])
    summary=decode(summary_raw)
    pointer=decode(read(WORK/'completion-pointer-private.json'))
    need(pointer['run_directory']==str(RUN) and pointer['summary_sha256']==PUBLIC_PINS['summary_sha256'],'COMPLETION_POINTER')
    need(decode(read(RUN/'source-bindings.json'))==SOURCE_PINS,'EXECUTED_SOURCE_BINDING')
    sys.path.insert(0,str(WORK))
    from endpoint_eval_contract import schedule,summarize
    from endpoint_lab_rule_20261106 import Rule
    ledger=decode(read(RUN/'scenario-ledger.json'))
    need(ledger==schedule(),'FROZEN_SCENARIO_LEDGER')
    calculated=summarize(summary['case_reports'])
    need(all(summary[k]==v for k,v in calculated.items()),'SUMMARY_ACCOUNTING')
    reports={r['case_id']:r for r in summary['case_reports']}
    names={f'sample-{i:02d}.txt' for i in range(12)}
    counts=Counter();total=0;scenario_results={}
    for item in ledger:
        phase='replay_'+item['case_id']
        parent=RUN/('run-'+item['case_id'])
        need(decode(read(parent/'intent-private.json'))==item,'INTENT_LEDGER')
        pins=PUBLIC_PINS['cases'][item['case_id']]
        events=decode(read(parent/'events-private.json',pins['events_sha256']))
        matches=decode(read(parent/'matches-private.json',pins['matches_sha256']))
        report=decode(read(parent/'case-summary.json'))
        need(report==reports[item['case_id']],'CASE_SUMMARY_BINDING')
        need(len(events)==report['event_count'] and len(matches)==report['rule_matches'],'CASE_COUNTS')
        replay=Rule(names);again=[]
        for i,event in enumerate(events):
            need(set(event)=={'sequence','kind','name','cookie','when','received_at_utc'} and type(event['sequence'])is int and event['sequence']==i,'EVENT_SCHEMA_SEQUENCE')
            need(event['name'] in names or event['name'] in {Path(n).with_suffix('.review').name for n in names},'EVENT_SCOPE')
            t=datetime.fromisoformat(event['received_at_utc'].replace('Z','+00:00'))
            need(t.utcoffset() is not None and t.utcoffset().total_seconds()==0,'UTC_RECEIPT')
            result=replay.feed(event['kind'],event['name'],event['cookie'],event['when'])
            if result is not None:again.append(dict(sequence=i,decision=result))
        need(again==matches,'EXACT_REPLAY')
        need(not (parent/'incomplete-private.json').exists(),'INCOMPLETE_CASE')
        total+=len(events)
        counter=scenario_results.setdefault(item['scenario'],dict(cases=0,matched_cases=0,events=0))
        counter['cases']+=1;counter['matched_cases']+=len(matches);counter['events']+=len(events)
    need(total==333 and summary['controller_signals']==summary['model_calls']==0,'TOTALS')
    phase='final_stability'
    read(RUN/'public-summary.json',PUBLIC_PINS['summary_sha256'])
    report=dict(status='ENDPOINT_EVALUATION_EXISTING_EVIDENCE_REPLAY_PASS',cases=15,records_replayed=total,
        source_pins_verified=True,scenario_ledger_verified=True,case_hashes_verified=15,rule_conformance_mismatches=0,
        scenario_results=scenario_results,scripted_normal_cases=12,scripted_normal_matched_cases=3,
        positive_control_cases=3,positive_control_matched_cases=3,
        elapsed_seconds=summary['elapsed_seconds'],controller_peak_rss_kib=summary['controller_peak_rss_kib'],
        operational_false_alert_rate=None,ransomware_precision=None,ransomware_recall=None,
        general_detection_quality_accepted=False,source_detection_latency_seconds=None,
        semantic_limitation='The frozen rule also matches authorized maintenance with the same file pattern.',
        existing_summary_sha256=PUBLIC_PINS['summary_sha256'],new_capture_started=False,new_model_calls=0,
        controller_signals=0,network_writes=0)
    if args.checkpoint_public_source:
        phase='public_checkpoint'
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip()
        need(head.startswith('6e47839'),'HEAD_CHANGED')
        need(subprocess.run(['git','diff','--cached','--quiet'],cwd=REPO).returncode==0,'EXISTING_STAGED_WORK')
        dest=REPO/'training/experiments/endpoint-scripted-evaluation-20261109'
        handoff=REPO/'training/HANDOFF-ENDPOINT-EVALUATION-20261109.md'
        need(not dest.exists() and not handoff.exists(),'FRESH_CHECKPOINT_REQUIRED')
        dest.mkdir(parents=True)
        normalized={}
        for name,raw in sources.items():
            code=raw.decode('utf-8-sig').replace('\r\n','\n').encode();compile(code,name,'exec')
            (dest/name).write_bytes(code);normalized[name]=sha(code)
        (dest/'.gitattributes').write_text('*.py text eol=lf\n*.json text eol=lf\n')
        (dest/'.gitignore').write_text('__pycache__/\n*.pyc\n')
        (dest/'evaluation-plan.json').write_bytes(plan_raw+b'\n')
        audit_source=Path(__file__).read_bytes()
        (dest/'audit_existing_evaluation.py').write_bytes(audit_source)
        (dest/'aggregate-result.json').write_text(json.dumps(report,indent=2)+'\n')
        (dest/'receipt.json').write_text(json.dumps(dict(baseline_commit=head,executed_source_sha256=SOURCE_PINS,
            repository_source_sha256=normalized,executed_plan_sha256=sha(plan_raw),repository_plan_sha256=sha(plan_raw+b'\n'),audit_helper_sha256=sha(audit_source),original_summary_sha256=PUBLIC_PINS['summary_sha256'],
            private_run_on_vm=str(RUN),operator_offline_tests_passed=8,private_events_or_baselines_copied=False),indent=2)+'\n')
        (dest/'README.md').write_text('''# Endpoint scripted evaluation, 9 November 2026

15 completed scratch-only cases, 333 events replayed against the frozen rule.
Quiet, bulk-write and rename-only: 0/3 matches each. Rewrite-rename: 3/3 matches.
Authorized maintenance using the same rewrite-rename pattern: 3/3 nuisance matches.

This demonstrates reproducibility and the rule's semantic limitation, not independent ransomware precision/recall.
No threshold tuning from these cases, no model/GPU, process signals, publication or Wazuh/service edits.
Inotify lacks writer attribution and original source occurrence timestamps; processing spread is not detection latency.

Source was relocated to a new direct /mnt lab because /var had less than the unchanged 10 GiB free-space guard.
Original /var lab and stopped preflight candidate are preserved. The capture round is complete; do not rerun it automatically.

Offline tests only: `python3 -B test_endpoint_evaluation.py`.
The runner uses frozen VM-specific paths/preparation metadata; this archive is not a portable execution entrypoint.
Private events, filenames, baselines and scenario intent files remain on the VM. Public aggregates and hashes only.
''',encoding='utf-8')
        handoff.write_text(f'''# Endpoint evaluation checkpoint — 9 November 2026

## Result
- 15 complete scripted cases, 333 replay-verified file events, 51.411 seconds elapsed.
- Frozen-rule conformance mismatches: 0.
- Quiet/bulk-write/rename-only matched 0/3 each; rewrite-rename matched 3/3.
- Benign-update collision matched 3/3; these are nuisance matches among 12 scripted normal cases.
- Do not present 3/12 as operational false-alert rate or report general ransomware precision/recall.
- No new model, controller signal, response action or publication in this evaluation.
- Processing spans around 1.25 s are not original detection latency; source occurrence timestamps and writer identity were not measured.

## Scope and evidence
- Owner approved 15 cases, 180 fresh plaintext baseline files, 300-second overall capture bound.
- Relocated to /mnt with approval because /var was below the unchanged 10 GiB free-space guard.
- Private run: {RUN}
- Candidate: {WORK}
- Public summary SHA256: {PUBLIC_PINS['summary_sha256']}
- Existing /var lab and failed preflight remain untouched.

## Next
- Keep investigate-only human review; this rule alone cannot distinguish maintenance from ransomware.
- Do not tune the threshold on this same evaluation or use it to authorize arbitrary process actions.
- Define source/workload context and an independently frozen evaluation before claiming detector quality.
- DFP new-window transport/NEXUS checkpoint remains 6e47839; no continuous service is installed.
- Agent004 paused; Network telemetry/BlueField/AppShield live excluded. Preserve WIP, protected sets and all evidence.
''',encoding='utf-8')
        report['public_checkpoint_prepared']=True
        report['checkpoint_directory']=str(dest)
    print(json.dumps(report,indent=2))
except Exception as e:
    print(json.dumps(dict(status='STOP_ENDPOINT_EXISTING_EVIDENCE_AUDIT',phase=phase,error_type=type(e).__name__,
        private_details_suppressed=True,no_new_capture=True,no_automatic_retry=True)))
    raise SystemExit(1)
