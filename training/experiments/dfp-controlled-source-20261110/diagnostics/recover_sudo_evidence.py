"""Recover only historical source-format evidence; original receipts remain unchanged."""
from pathlib import Path
import hashlib,json,os,pwd,sys,subprocess,tempfile
from collections import Counter
from datetime import datetime
PACKAGE=Path('/home/saiuser/EDRXDR-Morpheus/training/experiments/dfp-controlled-source-20261110/original')
SESSION=Path('/mnt/nexus-copilot-mQTssj/dfp-controlled20-session-u5jhw1rs')
PINS={'README.md': '74f8e8abd1335b8491212e923bcdec97fda719b83cbf1efa478d5c07961694e3', 'controlled_core.py': 'c80958bac445e6ab60fc540a0721095079e1f52ca39a2c9689949b6c0153ddbd', 'journal_adapter.py': 'f9c9727a1b13e89cdad86dbe0675086d2c9de73404947a8b1a36694e1f984e9e', 'journal_core.py': 'e10f136486dda25f1618d6b2193de15160f833f2c4b04279c16f37da2081df89', 'reference-pins.json': 'c38af02710d523410908bba098de9526e14e5d748b83659e5dea63408d0466c0', 'run_checks.py': 'f514dfcdd3e4e6afd09d81b5ce0ff98f626bd61ffc7037515dd3ef6ca32127c8', 'session.py': 'f28481aae477b576b32c4f6093ec4e215b6b126ed3c09dcd8d9aecf30b4ee806', 'store.py': 'e9d17b04ee383f45fbb7a6709652c0532c94f4aedcf125d700dd0c3f30c98843', 'test_controlled.py': 'e6f1cbeb93d0f42ff555a50a8e8c122424c08bfe3e6587af3993c0eb9fd30c3a'}
RECEIPT_SHA='d9ddf7a34c18e6c30cfd915b6fae970ea9dc1226d3ecdb8f71431fa4fdaa79f7'
DB_SHA='bc2af1c3873105a00293c7b0a8f5775b7ce0519ee4ed4c75bded3d68976c2761'
START='2026-11-09 21:26:49.876648 UTC'
END='2026-11-09 21:46:49.876648 UTC'
def need(x):
 if not x:raise ValueError('HISTORICAL_RECOVERY_REJECTED')
def inspect_formats(raw,principal,adapter,core):
 lines=raw.splitlines();need(len(lines)==8)
 all_kinds=Counter();own=Counter();reasons=Counter();other=0
 for line in lines:
  d=json.loads(line);need(type(d) is dict and set(d)<=core.FIELDS)
  t=int(d['__REALTIME_TIMESTAMP'])/1000000
  need(datetime.fromisoformat('2026-11-09T21:26:49.876648+00:00').timestamp()<=t<=datetime.fromisoformat('2026-11-09T21:46:49.876648+00:00').timestamp())
  programs={d.get(k) for k in ('_COMM','SYSLOG_IDENTIFIER') if d.get(k) in core.PROGRAMS}
  projection=adapter.project(d.get('MESSAGE'),next(iter(programs)) if len(programs)==1 else None)
  decision=adapter.route(projection)
  if decision['status']=='candidate_mapping_only_not_scored':
   all_kinds[decision['event_kind']]+=1
   if projection['data'].get(decision['subject_field'])==principal:own[decision['event_kind']]+=1
   else:other+=1
  else:reasons[decision['reason']]+=1
 flags=core.action_flags(raw,principal)
 return dict(historical_rows=len(lines),parsed_format_kind_counts_all_subjects=dict(all_kinds),
  current_principal_candidate_kind_counts=dict(own),other_subject_candidate_rows=other,
  unsupported_reason_counts=dict(reasons),ssh_success_format_matches=flags['ssh_success'],
  sudo_true_format_matches=flags['sudo_true'])

def main():
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--check-existing-messages',action='store_true');a=p.parse_args()
 if not a.check_existing_messages:print('PREVIEW_ONLY; no source reads');return
 need(sys.platform.startswith('linux') and os.getuid()==os.geteuid()!=0 and sys.stdin.isatty())
 for name,expected in PINS.items():
  path=PACKAGE/name;need(not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest()==expected)
 sys.path.insert(0,str(PACKAGE));import session,journal_adapter,controlled_core
 for name,expected,cap in [('receipt.json',RECEIPT_SHA,65536),('observations-private.sqlite',DB_SHA,64*1024**2)]:
  need(hashlib.sha256(session.private_read(SESSION/name,cap)).hexdigest()==expected)
 print('HISTORICAL_8_RECORD_FORMAT_CHECK; no new observation or test action. Authenticate sudo locally if asked.',flush=True)
 need(subprocess.run(['sudo','-v'],timeout=120).returncode==0)
 args=['sudo','-n','journalctl','--no-pager','--quiet','--since',START,'--until',END,
  '--output=json','--output-fields='+','.join(sorted(controlled_core.FIELDS)),'--lines=2001']
 terms=[f+'='+p for f in ('_COMM','SYSLOG_IDENTIFIER') for p in controlled_core.PROGRAMS]
 for i,term in enumerate(terms):
  if i:args.append('+')
  args.append(term)
 raw=session.bounded(args,timeout=25,cap=4*1024**2)
 result=inspect_formats(raw,pwd.getpwuid(os.getuid()).pw_name,journal_adapter,controlled_core)
 result.update(status='HISTORICAL_QUERY_SCOPE_RECOVERY_NOT_NEW_CAPTURE',
  original_capture_receipt_changed=False,original_capture_record_count=3,
  original_capture_still_incomplete=True,original_receipt_sha256=RECEIPT_SHA,original_db_sha256=DB_SHA,
  messages_read_locally=True,raw_text_values_or_private_references_exported=False,
  keys_weights_read=False,model_invocations=0,new_observer_started=False,test_actions_repeated=False,
  recovered_after_round=True,causal_session_link_independently_verified=False,
  source_coverage_accepted=False,quality_accepted=False,reference_labels_created=False,
  threshold_selected=False,bert_replaced=False,automated_response_allowed=False,runtime_changes=False)
 for name,expected,cap in [('receipt.json',RECEIPT_SHA,65536),('observations-private.sqlite',DB_SHA,64*1024**2)]:
  need(hashlib.sha256(session.private_read(SESSION/name,cap)).hexdigest()==expected)
 parent=Path('/mnt/nexus-copilot-mQTssj');need(parent.resolve()==parent)
 fs=os.statvfs(parent);need(fs.f_bavail*fs.f_frsize>=10*1024**3)
 os.umask(0o077);out=Path(tempfile.mkdtemp(prefix='dfp-controlled20-recovery-',dir=parent))
 result['private_output']=str(out)
 session.new(out/'aggregate-recovery.json',result)
 print(json.dumps(result,sort_keys=True))
 print('RECOVERY_REPORT_SHA256',hashlib.sha256(session.private_read(out/'aggregate-recovery.json',65536)).hexdigest())
if __name__=='__main__':
 try:main()
 except Exception as e:print(json.dumps({'status':'HISTORICAL_RECOVERY_STOP','exception_type':type(e).__name__,'details_withheld':True,'automatic_retry':False}));raise SystemExit(1)
