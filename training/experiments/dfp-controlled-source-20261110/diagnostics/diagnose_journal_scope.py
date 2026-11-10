"""Fixed historical journal-scope metadata comparison. No new observation/action."""
import hashlib,json,os,re,subprocess,sys
from pathlib import Path
PACKAGE=Path('/home/saiuser/EDRXDR-Morpheus/training/experiments/dfp-controlled-source-20261110/original')
SESSION=Path('/mnt/nexus-copilot-mQTssj/dfp-controlled20-session-u5jhw1rs')
PINS={'README.md': '74f8e8abd1335b8491212e923bcdec97fda719b83cbf1efa478d5c07961694e3', 'controlled_core.py': 'c80958bac445e6ab60fc540a0721095079e1f52ca39a2c9689949b6c0153ddbd', 'journal_adapter.py': 'f9c9727a1b13e89cdad86dbe0675086d2c9de73404947a8b1a36694e1f984e9e', 'journal_core.py': 'e10f136486dda25f1618d6b2193de15160f833f2c4b04279c16f37da2081df89', 'reference-pins.json': 'c38af02710d523410908bba098de9526e14e5d748b83659e5dea63408d0466c0', 'run_checks.py': 'f514dfcdd3e4e6afd09d81b5ce0ff98f626bd61ffc7037515dd3ef6ca32127c8', 'session.py': 'f28481aae477b576b32c4f6093ec4e215b6b126ed3c09dcd8d9aecf30b4ee806', 'store.py': 'e9d17b04ee383f45fbb7a6709652c0532c94f4aedcf125d700dd0c3f30c98843', 'test_controlled.py': 'e6f1cbeb93d0f42ff555a50a8e8c122424c08bfe3e6587af3993c0eb9fd30c3a'}
RECEIPT_SHA='d9ddf7a34c18e6c30cfd915b6fae970ea9dc1226d3ecdb8f71431fa4fdaa79f7'
DB_SHA='bc2af1c3873105a00293c7b0a8f5775b7ce0519ee4ed4c75bded3d68976c2761'
START='2026-11-09 21:26:49.876648 UTC'
END='2026-11-09 21:46:49.876648 UTC'
PROGRAMS=('sshd','sshd-session','sudo','su','login')
ALLOWED={'__CURSOR','__REALTIME_TIMESTAMP','__MONOTONIC_TIMESTAMP','_BOOT_ID','__SEQNUM','__SEQNUM_ID','_COMM','SYSLOG_IDENTIFIER','_SYSTEMD_UNIT'}
def need(x):
 if not x:raise ValueError('METADATA_SCOPE_REJECTED')
def query(system_only):
 args=['sudo','-n','journalctl']+(['--system'] if system_only else [])+['--no-pager','--quiet','--since',START,'--until',END,'--output=json','--output-fields=__REALTIME_TIMESTAMP,_COMM,SYSLOG_IDENTIFIER,_SYSTEMD_UNIT','--lines=2001']
 terms=[f+'='+p for f in ('_COMM','SYSLOG_IDENTIFIER') for p in PROGRAMS]
 for i,term in enumerate(terms):
  if i:args.append('+')
  args.append(term)
 return args

def summarize(raw):
 lines=raw.splitlines();need(len(lines)<=2000)
 counts={'ssh_family':0,'sudo':0,'su':0,'login':0,'other_or_conflicting':0}
 for line in lines:
  d=json.loads(line);need(type(d) is dict and set(d)<=ALLOWED)
  names={d.get(k) for k in ('_COMM','SYSLOG_IDENTIFIER') if type(d.get(k)) is str}
  labels=set()
  if names&{'sshd','sshd-session'}:labels.add('ssh_family')
  for name in ('sudo','su','login'):
   if name in names:labels.add(name)
  label=next(iter(labels)) if len(labels)==1 else 'other_or_conflicting'
  counts[label]+=1
 return {'rows':len(lines),'family_indicator_counts':counts,'message_requested':False,'raw_values_printed':False}

def main():
 need(sys.platform.startswith('linux') and os.getuid()==os.geteuid()!=0 and sys.stdin.isatty())
 for name,expected in PINS.items():
  p=PACKAGE/name;need(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==expected)
 sys.path.insert(0,str(PACKAGE));import session
 r=session.private_read(SESSION/'receipt.json',65536);need(hashlib.sha256(r).hexdigest()==RECEIPT_SHA)
 db=session.private_read(SESSION/'observations-private.sqlite',64*1024**2);need(hashlib.sha256(db).hexdigest()==DB_SHA)
 print('HISTORICAL_METADATA_ONLY; authenticate sudo locally if asked',flush=True)
 need(subprocess.run(['sudo','-v'],timeout=120).returncode==0)
 result={}
 for label,system_only in [('system_only',True),('all_accessible_journals',False)]:
  result[label]=summarize(session.bounded(query(system_only),timeout=25,cap=4*1024**2))
 need(hashlib.sha256(session.private_read(SESSION/'receipt.json',65536)).hexdigest()==RECEIPT_SHA)
 need(hashlib.sha256(session.private_read(SESSION/'observations-private.sqlite',64*1024**2)).hexdigest()==DB_SHA)
 result.update(status='HISTORICAL_JOURNAL_SELECTION_METADATA_COMPARISON',source_unchanged=True,
  probe_privilege='sudo_journalctl_metadata_only',new_observer_started=False,test_actions_repeated=False,
  keys_weights_or_messages_read=False,model_invocations=0,runtime_changes=False,
  event_retention_or_causal_match_accepted=False)
 print(json.dumps(result,sort_keys=True))
if __name__=='__main__':
 try:main()
 except Exception as e:print(json.dumps({'status':'JOURNAL_SCOPE_DIAGNOSIS_STOP','exception_type':type(e).__name__,'details_withheld':True,'automatic_retry':False}));raise SystemExit(1)
