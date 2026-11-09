"""Verified ZIP; preview by default. User controls any VM execution."""
import hashlib
import json
import re
import sys
import unittest
import zipfile


def main():
    expected={'__main__.py','shadow_contract.py','shadow_worker.py','run_shadow.py','test_shadow.py',
              'journal_adapter.py','adapter_core.py','cpu_backend.py','binding_contract.py',
              'inspect_account_binding.py','README.md'}
    with zipfile.ZipFile(__loader__.archive) as archive:
        manifest=json.loads(archive.read('MANIFEST.json'))['files']
        if set(manifest)!=expected or set(archive.namelist())!=expected|{'MANIFEST.json'}:
            raise ValueError('PACKAGE_FILE_SET')
        for name,digest in manifest.items():
            if hashlib.sha256(archive.read(name)).hexdigest()!=digest:
                raise ValueError('PACKAGE_FILE_DIGEST')
    if sys.argv[1:]==['--self-test']:
        result=unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromName('test_shadow'))
        if not result.wasSuccessful(): raise ValueError('SYNTHETIC_TESTS_FAILED')
        print(json.dumps(dict(status='SYNTHETIC_SHADOW_TESTS_PASS_NOT_VM_EXECUTION',tests=result.testsRun,
                              passed=result.testsRun-len(result.skipped),skipped=len(result.skipped),
                              model_loaded=False,journal_read=False,response_executed=False)))
    else:
        import run_shadow
        run_shadow.main()


if __name__=='__main__':
    try:
        main()
    except BaseException as exc:
        if isinstance(exc,SystemExit) and exc.code in (0,None):
            raise
        code=str(exc) if type(exc) is ValueError and re.fullmatch('[A-Z0-9_]+',str(exc)) else type(exc).__name__
        print(json.dumps(dict(status='STOP_KEEP_NEW_EVIDENCE_NO_AUTOMATIC_RETRY',code=code,
            private_values_printed=False,live_dashboard_not_changed_by_this_package=True,
            no_response_action_exists_in_this_package=True)))
        sys.exit(1)
