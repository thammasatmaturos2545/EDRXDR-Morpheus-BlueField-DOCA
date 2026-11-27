"""Single-writer CPU intake with an explicit, bounded GPU booking. No training."""
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import sqlite3
import stat
import sys
import tempfile
import time

START = 1795705200  # 26-Nov-2026 22:00 ICT
END = 1795791600    # 27-Nov-2026 22:00 ICT
MAX_BATCHES = 1
ROOT = Path('/mnt/nexus-risk-work-20261121')
SESSION = ROOT / 'dfp-shadow-session-13m3ofei'
STATE = ROOT / 'dfp-intake-only-state-imqazb5t'
TRANSIENT = {'GPU_ACTIVE_BEFORE_JOB', 'GPU_FREE_MEMORY_GUARD', 'BASELINE_MEMORY_GUARD'}


def need(ok, code):
    if not ok:
        raise ValueError(code)


def read(path, cap=1024 * 1024):
    info = path.lstat()
    need(path.resolve() == path and stat.S_ISREG(info.st_mode)
         and info.st_uid == os.getuid() and info.st_mode & 0o077 == 0
         and info.st_size <= cap, 'PRIVATE_FILE')
    return path.read_bytes()


def acquire(lock_path):
    import fcntl
    need(not lock_path.is_symlink() and lock_path.resolve() == lock_path, 'WORKER_LOCK_PATH')
    fd = os.open(lock_path, os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info, current = os.fstat(fd), lock_path.stat()
        need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_mode & 0o077 == 0
             and (info.st_dev, info.st_ino) == (current.st_dev, current.st_ino), 'WORKER_LOCK_IDENTITY')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except BaseException:
        os.close(fd)
        raise


def atomic(path, value):
    need(not path.is_symlink(), 'STATUS_SYMLINK')
    raw = (json.dumps(value, sort_keys=True, allow_nan=False, indent=2) + '\n').encode()
    fd, name = tempfile.mkstemp(prefix='.continuous-', dir=path.parent)
    temporary = Path(name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        need(not path.is_symlink(), 'STATUS_SYMLINK')
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if temporary.exists():
            temporary.unlink()


def uncertain(session):
    path = session / 'attempts.sqlite'
    read(path, 16 * 1024 * 1024)
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5) as db:
        db.execute('PRAGMA query_only=ON')
        return db.execute("SELECT COUNT(*) FROM attempts WHERE state!='committed'").fetchone()[0]


def gpu_mode(now, used, blocked):
    if blocked:
        return 'review_required'
    if not START <= now < END - 300:
        return 'outside_booking'
    if used >= MAX_BATCHES:
        return 'booking_batch_limit'
    return 'booking_available'


class DurableScorer:
    fixture_only = False

    def __init__(self, native, budget, persist):
        self.native, self.budget, self.persist = native, budget, persist

    def preflight(self, now):
        need(gpu_mode(now, self.budget['used'], self.budget['blocked']) == 'booking_available', 'GPU_DISPATCH_GATE')
        return self.native.preflight(now)

    def dispatch(self, rows, folder, batch):
        self.preflight(time.time())
        self.budget['used'] += 1
        self.persist(self.budget)
        return self.native.dispatch(rows, folder, batch)


def tick(controller, backend, scorer, budget, persist, state, session, now, paused=False):
    if uncertain(session):
        budget['blocked'] = 'UNCERTAIN_ATTEMPT_REVIEW_REQUIRED'
        persist(budget)
    mode = gpu_mode(now, budget['used'], budget['blocked'])
    if paused:
        mode = 'activation_hold'
    try:
        report = controller.cycle(state, session, now=now,
                                  scorer=scorer if mode == 'booking_available' else None)
    except Exception as error:
        # A dispatch or commit error never gets an automatic GPU retry. Intake
        # can continue so failures do not stop collection of newer evidence.
        reason = str(error) if isinstance(error, ValueError) else type(error).__name__
        pending = uncertain(session)
        if pending or reason not in TRANSIENT:
            budget['blocked'] = reason[:120]
            persist(budget)
            mode = 'review_required'
        else:
            mode = 'resource_wait'
        report = controller.cycle(state, session, now=time.time(), scorer=None)
        report['scoring_wait_reason'] = reason[:120]
    need(report['production_changed'] is False and report['source_database_written'] is False
         and report['ai_risk'] == 'Not assessed', 'REPORT_SCOPE')
    report.update(worker_mode='reservation_aware_continuous_intake', worker_pid=os.getpid(),
                  gpu_mode=mode, gpu_batches_this_booking=budget['used'],
                  gpu_review_required=budget['blocked'], booking_end_utc='2026-11-27T15:00:00+00:00',
                  new_dispatch_cutoff_utc='2026-11-27T14:55:00+00:00',
                  intake_continues_outside_booking=True, continuous_live_scoring_accepted=False)
    return report


def main():
    os.umask(0o077)
    need(socket.gethostname() == 'oa-hgx-h100-bu-02' and Path.home() == Path('/home/saiuser')
         and os.getuid() != 0, 'VM02_ACCOUNT')
    folder = Path(__file__).resolve().parent
    config = json.loads(read(folder / 'service-config.json'))
    need(config['booking_start_epoch'] == START and config['booking_end_epoch'] == END
         and config['state'] == str(STATE) and config['session'] == str(SESSION), 'SERVICE_CONFIG_SCOPE')
    for name, pin in config['pins'].items():
        need(Path(name).name == name and hashlib.sha256(read(folder / name)).hexdigest() == pin, 'CODE_PIN')
    sys.path.insert(0, str(folder))
    import controller
    import gpu_backend as backend
    backend.START, backend.END = START, END
    for path in (STATE, SESSION):
        need(path.resolve() == path and not path.is_symlink(), 'STATE_SCOPE')
    fd = acquire(SESSION / '.worker.lock')
    try:
        original = controller.intake.load_state(STATE)
        need(original['baseline_rowid'] == 74638 and original['source_plan']['binding']['agent_id'] == '003', 'BINDING_BASELINE')
        need(hashlib.sha256((STATE / 'config-private.json').read_bytes()).hexdigest() == config['state_config_sha256'], 'STATE_CONFIG_CHANGED')
        budget_path = folder / 'booking-budget.json'
        budget = json.loads(read(budget_path))
        need(type(budget['used']) is int and 0 <= budget['used'] <= MAX_BATCHES
             and isinstance(budget['blocked'], str), 'BUDGET')
        native = backend.NativeScorer(STATE)
        native.baseline = config['protected']
        persist = lambda value: atomic(budget_path, value)
        scorer = DurableScorer(native, budget, persist)
        atomic(folder / 'started.json', {'status':'DFP_CONTINUOUS_SINGLE_WRITER_LOCKED',
               'worker_pid':os.getpid(), 'checked_at_epoch':time.time(),
               'baseline_rowid':74638, 'gpu_batches_this_booking':budget['used']})
        stopping = [False]
        def stop(signum, frame):
            stopping[0] = True
            raise KeyboardInterrupt('Managed DFP stop')
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        while not stopping[0]:
            marker = SESSION / 'STOP'
            need(not marker.is_symlink(), 'STOP_SYMLINK')
            if marker.exists():
                break
            hold = folder / 'ACTIVATION_HOLD'
            need(not hold.is_symlink(), 'ACTIVATION_HOLD_SYMLINK')
            report = tick(controller, backend, scorer, budget, persist, STATE, SESSION, time.time(), paused=hold.exists())
            atomic(SESSION / 'status.json', report)
            time.sleep(15)
    except KeyboardInterrupt:
        pass
    finally:
        os.close(fd)


if __name__ == '__main__':
    main()
