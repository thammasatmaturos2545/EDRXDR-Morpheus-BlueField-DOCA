import os
import stat
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from private_store import metadata_ok, resource_ok, PrivateStore
from stream_core import Stream
from ordered_adapter import apply_batch
from test_ordered_adapter import batch
from test_observer_bridge import projection


class GuardTests(unittest.TestCase):
    def test_private_owner_mode_and_links(self):
        meta=SimpleNamespace(st_uid=42,st_mode=stat.S_IFREG|0o600,st_nlink=1)
        metadata_ok(meta,42)
        for changes in ({'st_uid':43},{'st_mode':stat.S_IFREG|0o644},{'st_nlink':2},
                        {'st_mode':stat.S_IFLNK|0o600}):
            with self.assertRaises(ValueError):metadata_ok(SimpleNamespace(**(vars(meta)|changes)),42)

    def test_private_directory_required(self):
        metadata_ok(SimpleNamespace(st_uid=42,st_mode=stat.S_IFDIR|0o700),42,True)
        with self.assertRaises(ValueError):metadata_ok(SimpleNamespace(st_uid=42,st_mode=stat.S_IFDIR|0o755),42,True)

    def test_disk_headroom_and_state_cap(self):
        resource_ok(20*1024*1024,0,1024*1024,10*1024*1024)
        with self.assertRaises(ValueError):resource_ok(11*1024*1024,0,1024*1024,10*1024*1024)
        with self.assertRaises(ValueError):resource_ok(20*1024*1024,2*1024*1024,1024*1024,0)

    def test_event_and_delivery_caps_rollback(self):
        first=batch([projection()]);s=Stream(':memory:',first['source_ref'],limits=dict(events=1,deliveries=1,outbox=1,pending=1))
        try:
            apply_batch(s,first)
            with self.assertRaises(ValueError):apply_batch(s,batch([projection(journal_record_ref='7'*64)],1))
            self.assertEqual(s.summary()['durable_input_next_offset'],1)
            self.assertEqual(s.summary()['durable_provenance_rows'],1)
        finally:s.close()

    def test_pending_backpressure_rolls_back_watermark(self):
        rows=[projection(),projection(journal_record_ref='7'*64,event_time_utc='2026-11-10T00:06:00Z',poll_observed_at_utc='2026-11-10T00:06:30Z')]
        prepared=batch(rows);s=Stream(':memory:',prepared['source_ref'],limits=dict(events=10,deliveries=10,outbox=10,pending=1))
        try:
            apply_batch(s,prepared)
            with self.assertRaises(ValueError):s.close_windows('2026-11-10T00:10:00Z')
            self.assertEqual(s.pending(),[])
            self.assertIsNone(s.db.execute('SELECT watermark FROM meta').fetchone()[0])
        finally:s.close()

    def test_precommit_guard_failure_rolls_back_input_and_proof(self):
        prepared=batch([projection()]);s=Stream(':memory:',prepared['source_ref'])
        def stop():raise ValueError('SYNTHETIC_LOW_DISK')
        s.commit_guard=stop
        try:
            with self.assertRaises(ValueError):apply_batch(s,prepared)
            self.assertEqual(s.summary()['durable_input_next_offset'],0)
            self.assertEqual(s.summary()['durable_provenance_rows'],0)
            self.assertEqual(s.summary()['dispositions'],{})
        finally:s.close()

    def test_platform_guard_prevents_windows_open(self):
        if os.name=='posix':self.skipTest('Windows rejection test')
        with self.assertRaises(ValueError):PrivateStore('/not-opened','c'*64,limits={},max_state_bytes=1024*1024,min_free_bytes=0)


@unittest.skipUnless(os.name=='posix' and os.path.isdir('/proc/self/fd'), 'Linux filesystem integration pending')
class LinuxFilesystemTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='dfp-synthetic-guard-')
        self.directory=self.tmp.name
        os.chmod(self.directory,0o700)
        self.prepared=batch([projection()])

    def tearDown(self):self.tmp.cleanup()

    def open(self):
        return PrivateStore(self.directory,self.prepared['source_ref'],
                            limits=dict(events=100,deliveries=100,outbox=100,pending=100),
                            max_state_bytes=1024*1024,min_free_bytes=0)

    def test_real_lock_and_restart_private_store(self):
        owner=self.open()
        try:
            owner.apply(self.prepared)
            with self.assertRaises(BlockingIOError):self.open()
        finally:owner.close()
        owner=self.open()
        try:
            owner.apply(self.prepared)
            self.assertEqual(owner.store.summary()['durable_provenance_rows'],1)
        finally:owner.close()

    def test_symlink_database_is_not_opened(self):
        outside=Path(self.directory)/'do-not-touch'
        outside.write_bytes(b'UNCHANGED')
        os.symlink(outside,Path(self.directory)/'state.sqlite')
        with self.assertRaises(ValueError):self.open()
        self.assertEqual(outside.read_bytes(),b'UNCHANGED')

    def test_public_mode_and_sidecar_refused(self):
        db=Path(self.directory)/'state.sqlite';db.write_bytes(b'')
        os.chmod(db,0o644)
        with self.assertRaises(ValueError):self.open()
        os.chmod(db,0o600)
        side=Path(self.directory)/'state.sqlite-journal';side.write_bytes(b'RETAIN')
        with self.assertRaises(ValueError):self.open()
        self.assertEqual(side.read_bytes(),b'RETAIN')


if __name__=='__main__':unittest.main(verbosity=2)
