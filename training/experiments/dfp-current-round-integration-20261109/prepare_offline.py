"""Reconstruct the pinned public ZIP only; no model/journal/session execution."""
from pathlib import Path
import hashlib,subprocess,sys
here=Path(__file__).resolve().parent
repo=here.parents[2]
original=repo/'training/experiments/dfp-single-login-session-20261109'
subprocess.run([sys.executable,'-B',str(original/'run_checks.py')],check=True,cwd=original)
raw=(original/'original-single-window-shadow.zip').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='4044265d3e51f0c6eb5fb9f303e0fe035cb2dbbd8afcfef0734db406d6348e45'
p=here/'original-single-window-shadow.zip'
if p.exists(): assert p.read_bytes()==raw
else:
    with p.open('xb') as f:f.write(raw)
print('PUBLIC_SOURCE_ZIP_READY; no private data or model execution')
