"""Linux-only watch and pidfd helpers, restricted to a controller-created child."""
import ctypes
import os
from pathlib import Path
import select
import signal
import struct
import time
from endpoint_lab_rule_20261106 import need

IN_CLOSE_WRITE = 0x00000008
IN_MOVED_FROM = 0x00000040
IN_MOVED_TO = 0x00000080
IN_DELETE_SELF = 0x00000400
IN_MOVE_SELF = 0x00000800
IN_UNMOUNT = 0x00002000
IN_Q_OVERFLOW = 0x00004000
IN_IGNORED = 0x00008000
IN_ONLYDIR = 0x01000000
IN_DONT_FOLLOW = 0x02000000
IN_ISDIR = 0x40000000

def decode_events(raw, expected_watch):
    need(type(raw) is bytes and len(raw) <= 65536, 'WATCH_READ_LIMIT')
    events, offset = [], 0
    while offset < len(raw):
        need(offset + 16 <= len(raw), 'INCOMPLETE_WATCH_HEADER')
        wd, mask, cookie, length = struct.unpack_from('=iIII', raw, offset)
        offset += 16
        need(length <= 512 and offset + length <= len(raw), 'INVALID_WATCH_NAME_LENGTH')
        name_raw = raw[offset:offset + length].split(b'\0', 1)[0]
        offset += length
        need(not (mask & (IN_Q_OVERFLOW | IN_DELETE_SELF | IN_MOVE_SELF | IN_UNMOUNT | IN_IGNORED)),
             'WATCH_LOST_OR_OVERFLOW_NO_RESPONSE')
        need(wd == expected_watch, 'UNEXPECTED_WATCH_DESCRIPTOR')
        if mask & IN_ISDIR:
            continue
        try:
            name = name_raw.decode('utf-8', errors='strict')
        except UnicodeError:
            raise ValueError('INVALID_LAB_EVENT_NAME') from None
        for bit, kind in ((IN_CLOSE_WRITE, 'close_write'), (IN_MOVED_FROM, 'move_from'), (IN_MOVED_TO, 'move_to')):
            if mask & bit:
                events.append((kind, name, cookie))
    return events

class Watch:
    def __init__(self, directory):
        need(directory.is_dir() and directory.resolve() == directory, 'WATCH_DIRECTORY_SCOPE')
        libc = ctypes.CDLL('libc.so.6', use_errno=True)
        libc.inotify_init1.argtypes = [ctypes.c_int]
        libc.inotify_init1.restype = ctypes.c_int
        libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        libc.inotify_add_watch.restype = ctypes.c_int
        self.fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        need(self.fd >= 0, 'INOTIFY_UNAVAILABLE')
        mask = IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_DELETE_SELF | IN_MOVE_SELF | IN_ONLYDIR | IN_DONT_FOLLOW
        self.wd = libc.inotify_add_watch(self.fd, os.fsencode(directory), mask)
        if self.wd < 0:
            os.close(self.fd)
            raise ValueError('INOTIFY_WATCH_UNAVAILABLE')

    def read(self, timeout=0.1):
        if not select.select([self.fd], [], [], timeout)[0]:
            return []
        raw = os.read(self.fd, 65536)
        need(raw, 'WATCH_CLOSED_UNEXPECTEDLY')
        return decode_events(raw, self.wd)

    def close(self):
        os.close(self.fd)

def process_identity(pid):
    root = Path('/proc') / str(pid)
    text = (root / 'stat').read_text()
    fields = text[text.rindex(')') + 2:].split()
    uid_line = next(line for line in (root / 'status').read_text().splitlines() if line.startswith('Uid:'))
    return dict(start_ticks=int(fields[19]), parent_pid=int(fields[1]),
        uids=tuple(map(int, uid_line.split()[1:])), cwd=str((root / 'cwd').resolve()),
        executable=str((root / 'exe').resolve()), command=(root / 'cmdline').read_bytes(),
        pid_namespace=os.readlink(root / 'ns/pid'),
        boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())

class BoundChild:
    def __init__(self, child, expected_command, directory, executable):
        need(hasattr(os, 'pidfd_open') and hasattr(signal, 'pidfd_send_signal'), 'PIDFD_REQUIRED_NO_PID_FALLBACK')
        need(child.poll() is None and child.pid != os.getpid(), 'LIVE_CHILD_REQUIRED')
        self.child = child
        self.pidfd = os.pidfd_open(child.pid, 0)
        try:
            self.initial = process_identity(child.pid)
            self.deadline = time.monotonic() + 12
            self.signalled = False
            need(self.initial['parent_pid'] == os.getpid() and self.initial['uids'] == (os.getuid(),) * 4
                 and self.initial['cwd'] == str(directory) and self.initial['executable'] == str(executable)
                 and self.initial['command'] == b'\0'.join(os.fsencode(x) for x in expected_command) + b'\0'
                 and self.initial['pid_namespace'] == os.readlink('/proc/self/ns/pid'), 'CHILD_ENROLLMENT_MISMATCH')
        except BaseException:
            os.close(self.pidfd)
            raise

    def matches(self):
        if self.child.poll() is not None:
            return False
        try:
            return process_identity(self.child.pid) == self.initial
        except (OSError, ValueError, StopIteration):
            return False

    def stop_once(self, audit, purpose, decision_ref=None, abort_requested=None):
        need(purpose in ('rule_response', 'failed_test_cleanup') and not self.signalled,
             'ACTION_ALREADY_ATTEMPTED_OR_UNKNOWN')
        need(time.monotonic() <= self.deadline and self.matches(), 'CHILD_IDENTITY_OR_LEASE_CHANGED')
        audit('signal_intent', purpose=purpose, decision_ref=decision_ref,
              signal='SIGTERM', identity_rechecked=True)
        need(time.monotonic() <= self.deadline and self.matches()
             and (abort_requested is None or not abort_requested()), 'PRE_SIGNAL_GATE_CHANGED')
        self.signalled = True
        signal.pidfd_send_signal(self.pidfd, signal.SIGTERM, None, 0)
        code = self.child.wait(timeout=3)
        audit('signal_postcondition', purpose=purpose, return_code=code,
              exited_after_signal=True)
        need(code == -signal.SIGTERM, 'SIGNAL_POSTCONDITION_REQUIRES_REVIEW')
        return code

    def close(self):
        os.close(self.pidfd)
