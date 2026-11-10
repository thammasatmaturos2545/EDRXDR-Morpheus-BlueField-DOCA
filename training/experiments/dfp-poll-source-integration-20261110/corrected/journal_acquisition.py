"""Bounded capture that never treats stderr failures as clean empty output."""
import queue
import subprocess
import threading
import time

class AcquisitionError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)

def stderr_code(raw):
    lower = raw.lower()
    if any(x in lower for x in (b'cannot allocate memory', b'out of memory', b'enomem', b'not enough memory')):
        return 'JOURNAL_MEMORY_ERROR'
    if any(x in lower for x in (b'permission denied', b'access denied')):
        return 'JOURNAL_ACCESS_ERROR'
    return 'JOURNAL_STDERR_REQUIRES_REVIEW' if raw.strip() else None

def bounded_capture(args, timeout=20, cap=16*1024*1024, stderr_cap=65536):
    if not isinstance(args, list) or not args or not all(isinstance(x, str) for x in args):
        raise AcquisitionError('INVALID_COMMAND')
    if not (0 < timeout <= 60 and 0 < cap <= 16*1024*1024 and 0 < stderr_cap <= 65536):
        raise AcquisitionError('INVALID_CAPTURE_BUDGET')
    process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, shell=False)
    messages = queue.Queue(maxsize=16)
    cancelled = threading.Event()
    def put(value):
        while not cancelled.is_set():
            try:
                messages.put(value, timeout=0.05)
                return
            except queue.Full:
                pass
    def pump(label, stream):
        try:
            while not cancelled.is_set():
                block = stream.read1(4096)
                if not block:
                    break
                put((label, block))
        except Exception:
            put(('read_error', b''))
        finally:
            put(('done', label))
    threads = [threading.Thread(target=pump, args=(name, stream), daemon=True)
               for name, stream in (('out', process.stdout), ('err', process.stderr))]
    for thread in threads:
        thread.start()
    chunks = {'out': [], 'err': []}
    sizes = {'out': 0, 'err': 0}
    finished = set()
    deadline = time.monotonic() + timeout
    try:
        while len(finished) < 2:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AcquisitionError('JOURNAL_TIMEOUT')
            try:
                name, data = messages.get(timeout=min(0.05, remaining))
            except queue.Empty:
                continue
            if name == 'read_error':
                raise AcquisitionError('JOURNAL_PIPE_READ_ERROR')
            if name == 'done':
                finished.add(data)
                continue
            sizes[name] += len(data)
            if sizes[name] > (cap if name == 'out' else stderr_cap):
                raise AcquisitionError('JOURNAL_STDOUT_LIMIT' if name == 'out' else 'JOURNAL_STDERR_LIMIT')
            chunks[name].append(data)
        try:
            exit_code = process.wait(timeout=max(0.001, deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            raise AcquisitionError('JOURNAL_TIMEOUT') from None
        error = stderr_code(b''.join(chunks['err']))
        if error:
            raise AcquisitionError(error)
        if exit_code != 0:
            raise AcquisitionError('JOURNAL_EXIT_NONZERO')
        return b''.join(chunks['out'])
    finally:
        cancelled.set()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        for thread in threads:
            thread.join(timeout=2)
        process.stdout.close()
        process.stderr.close()

