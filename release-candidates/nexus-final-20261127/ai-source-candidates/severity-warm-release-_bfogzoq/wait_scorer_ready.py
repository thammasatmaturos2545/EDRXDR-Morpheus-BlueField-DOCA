from pathlib import Path
import json,subprocess,time
p=Path('/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/severity-warm-release-_bfogzoq/ipc/ready.json')
for _ in range(600):
    r=subprocess.run(['systemctl','--user','is-active','nexus-severity-warm-scorer.service'],capture_output=True,text=True,timeout=5)
    assert r.stdout.strip() in ('active','activating'), 'Scorer stopped'
    if p.is_file() and not p.is_symlink():
        data=json.loads(p.read_text())
        assert data['model']=='wazuh-severity-context-v2-balanced-20261008T190719Z-1398863' and data['artifact_hashes']
        break
    time.sleep(0.2)
else:
    raise TimeoutError('Warm readiness timeout')
