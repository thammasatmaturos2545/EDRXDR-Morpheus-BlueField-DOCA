"""Invented fixtures only. Never use these keys, identifiers, or paths live."""
import os
import sys
from pathlib import Path
from unittest.mock import patch


def windows_test_shim():
    if sys.platform != 'win32':
        return
    # Windows functional crypto tests cannot certify POSIX ownership/mode.
    # This shim is confined to synthetic tests, never coordinator.py/runner.
    import encrypted_cursor_vault as legacy
    original = legacy.need
    def guard(ok, reason):
        if reason in {'PRIVATE_PARENT_REQUIRED', 'DATABASE_NOT_PRIVATE', 'DATABASE_PERMISSION_FAILURE'}:
            return
        original(ok, reason)
    patch.object(legacy, 'need', guard).start()
    patch.object(os, 'geteuid', lambda: 0, create=True).start()


def batch(start=0, n=2):
    from observer_bridge import SCHEMA
    from ordered_adapter import prepare_batch
    from stream_core import digest
    rows = []
    for i in range(start, start+n):
        rows.append(dict(schema_version=SCHEMA, journal_record_ref=digest(['synthetic-row', i]),
            event_time_utc='2026-11-10T00:01:00Z', poll_observed_at_utc='2026-11-10T00:01:30Z',
            query_snapshot_sha256=digest(['synthetic-snapshot', start]), query_row=i+1,
            status='candidate_mapping_only_not_scored', reason='unverified_journal_format_identity_and_coverage',
            event_kind='ssh_auth_success', subject_role='candidate_account',
            subject_ref='b'*64, actor_ref=None, target_ref='b'*64, attempt_ref=None, source_ip_ref=None,
            model_scored=False, window_complete=False, source_coverage_accepted=False, training_eligible=False,
            identity_scope='bounded_journal_observation_candidate_not_legacy_event_uid'))
    prepared = prepare_batch(rows, digest(rows), 'c'*64, 'a'*64, ['b'*64], start)
    return prepared, ['SYNTHETIC-PRIVATE-CURSOR-'+str(i) for i in range(start, start+n)], (None if start == 0 else 'SYNTHETIC-PRIVATE-CURSOR-'+str(start-1))


def stores(root, hook=None):
    from coordinator import Coordinator, Manifest
    from encrypted_cursor_vault_v2 import EncryptedCursorVault
    from key_provider import KeyProvider
    from stream_core import Stream
    root = Path(root)
    os.chmod(root, 0o700)
    source = batch()[0]['source_ref']
    provider = KeyProvider({('synthetic-old', 1): b'O'*32, ('synthetic-new', 2): b'N'*32}, ('synthetic-old', 1))
    vault = EncryptedCursorVault(root/'vault.sqlite', source, provider, ('synthetic-old', 1))
    stream = Stream(str(root/'stream.sqlite'), source)
    manifest = Manifest(root/'manifest.sqlite', source, 'd'*64)
    return Coordinator(manifest, vault, stream, hook), provider


def close(c):
    c.m.close()
    c.v.close()
    c.s.close()


if __name__ == '__main__':
    windows_test_shim()
    root, stage = sys.argv[1:]
    def die(point):
        if point == stage:
            os._exit(19)
    c, _ = stores(root, die)
    if stage == 'inside_vault_transaction':
        c.v.db.create_function('fixture_crash', 0, lambda: os._exit(19))
        c.v.db.execute('CREATE TEMP TRIGGER fixture_crash BEFORE INSERT ON evidence BEGIN SELECT fixture_crash(); END')
    elif stage == 'inside_stream_transaction':
        c.s.commit_guard = lambda: os._exit(19)
    elif stage == 'inside_manifest_transaction':
        c.m.db.create_function('fixture_crash', 0, lambda: os._exit(19))
        c.m.db.execute('CREATE TEMP TRIGGER fixture_crash BEFORE INSERT ON transitions BEGIN SELECT fixture_crash(); END')
    c.run(*batch()[:2], before_cursor=batch()[2])
    close(c)
