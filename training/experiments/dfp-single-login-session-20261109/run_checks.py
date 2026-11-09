"""Offline source tests only; writes an ignored reconstructed public ZIP, not private data."""
from pathlib import Path
import subprocess,sys,json
root=Path(__file__).resolve().parent
commands=[['build_original_archive.py','--build-source-zip'],['-m','unittest','-v','test_session.py'],[str(root/'original-single-window-shadow.zip'),'--self-test'],['session_runner.py','--offline-check'],['session_runner.py']]
for command in commands:
    # Original Windows self-test creates synthetic temp files under cwd; use repo root to avoid MAX_PATH.
    test_cwd=root.parents[2] if '--self-test' in command else root
    subprocess.run([sys.executable,'-B',*command],cwd=test_cwd,check=True,timeout=45)
print(json.dumps({'status':'PAUSED_HANDOFF_OFFLINE_TESTS_PASS','real_session_started':False,'model_or_journal_accessed':False,'runtime_changes':False}))
