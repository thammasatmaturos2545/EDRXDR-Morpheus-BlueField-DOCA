"""Linux-only private state wrapper. No collector, model or service entry point.

Excludes hostile same-UID/root actors. A separate account/service sandbox is
needed for that threat model. Real Linux filesystem integration remains untested.
"""
import os
import stat
from stream_core import Stream, need
from ordered_adapter import apply_batch


def metadata_ok(meta, uid, directory=False):
    need(meta.st_uid == uid)
    need(stat.S_ISDIR(meta.st_mode) if directory else stat.S_ISREG(meta.st_mode))
    need(stat.S_IMODE(meta.st_mode) == (0o700 if directory else 0o600))
    if not directory:
        need(meta.st_nlink == 1)


def resource_ok(free_bytes, state_bytes, max_state_bytes, min_free_bytes):
    need(all(type(x) is int and x >= 0 for x in (free_bytes, state_bytes, max_state_bytes, min_free_bytes)))
    need(max_state_bytes >= 1024 * 1024)
    need(state_bytes <= max_state_bytes)
    # Reserve journal/recovery headroom separately from the owner's free guard.
    need(free_bytes >= min_free_bytes + 2 * max_state_bytes)


class PrivateStore:
    def __init__(self, directory, source_ref, *, limits, max_state_bytes, min_free_bytes):
        need(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW') and os.path.isdir('/proc/self/fd'))
        need(type(directory) is str and directory.startswith('/') and '\x00' not in directory)
        need(type(max_state_bytes) is int and 1024*1024 <= max_state_bytes <= 200*1024*1024)
        need(type(min_free_bytes) is int and min_free_bytes >= 0)
        import fcntl
        self.fcntl = fcntl
        self.dirfd = self.lockfd = self.dbfd = None
        self.store = None
        self.max_bytes, self.min_free = max_state_bytes, min_free_bytes
        try:
            # No symlink components, including ancestors. Never chmod caller data.
            parts = directory.split('/')[1:]
            need(parts and all(p not in ('', '.', '..') for p in parts))
            self.dirfd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            for part in parts:
                fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.dirfd)
                os.close(self.dirfd)
                self.dirfd = fd
            metadata_ok(os.fstat(self.dirfd), os.getuid(), True)
            self.lockfd = self.open_private('stream.lock')
            fcntl.flock(self.lockfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.reject_sidecars()
            self.preflight()
            self.dbfd = self.open_private('state.sqlite')
            self.db_identity = (os.fstat(self.dbfd).st_dev, os.fstat(self.dbfd).st_ino)
            self.store = Stream('/proc/self/fd/%d/state.sqlite' % self.dirfd, source_ref, limits=limits)
            need(self.store.db.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'delete')
            page_size = self.store.db.execute('PRAGMA page_size').fetchone()[0]
            page_limit = max_state_bytes // page_size
            need(self.store.db.execute('PRAGMA max_page_count=%d' % page_limit).fetchone()[0] <= page_limit)
            self.verify_identity()
            self.store.check_limits()
            self.store.commit_guard = self.verify_identity
        except BaseException:
            self.close()
            raise

    def open_private(self, name):
        flags = os.O_RDWR | os.O_NOFOLLOW
        try:
            fd = os.open(name, flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=self.dirfd)
        except FileExistsError:
            fd = os.open(name, flags, dir_fd=self.dirfd)
        try:
            metadata_ok(os.fstat(fd), os.getuid())
            return fd
        except BaseException:
            os.close(fd)
            raise

    def reject_sidecars(self):
        # Pending recovery is a review condition; never delete journal/WAL files.
        for name in ('state.sqlite-journal', 'state.sqlite-wal', 'state.sqlite-shm'):
            try:
                os.stat(name, dir_fd=self.dirfd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            need(False)

    def preflight(self):
        metadata_ok(os.fstat(self.dirfd), os.getuid(), True)
        fs = os.fstatvfs(self.dirfd)
        try:
            meta = os.stat('state.sqlite', dir_fd=self.dirfd, follow_symlinks=False)
            metadata_ok(meta, os.getuid())
            size = meta.st_size
        except FileNotFoundError:
            size = 0
        resource_ok(fs.f_bavail * fs.f_frsize, size, self.max_bytes, self.min_free)

    def verify_identity(self):
        self.preflight()
        meta = os.stat('state.sqlite', dir_fd=self.dirfd, follow_symlinks=False)
        need((meta.st_dev, meta.st_ino) == self.db_identity)

    def apply(self, prepared):
        self.verify_identity()
        apply_batch(self.store, prepared)
        self.verify_identity()

    def close_windows(self, watermark):
        self.verify_identity()
        self.store.close_windows(watermark)
        self.verify_identity()

    def close(self):
        try:
            if self.store is not None:
                self.store.close()
                self.store = None
        finally:
            for name in ('dbfd', 'lockfd', 'dirfd'):
                fd = getattr(self, name, None)
                if fd is not None:
                    os.close(fd)
                    setattr(self, name, None)
