"""Booking budget migration and idle-dispatch fence; never runs a model."""
import sqlite3

LIMIT=108  # 9 booked hours / 5 minutes; still a finite booking budget.


def need(ok,code):
    if not ok:raise ValueError(code)


def replace_once(source,before,after):
    need(source.count(before)==1,'PATCH_ANCHOR_CHANGED')
    return source.replace(before,after)


def runtime_source(source):
    source=replace_once(source,"ROOT = Path('/mnt/nexus-risk-work-20261121')", "MAX_BATCHES = 108\nROOT = Path('/mnt/nexus-risk-work-20261121')")
    source=replace_once(source,'if used >= 12:','if used >= MAX_BATCHES:')
    source=replace_once(source,"0 <= budget['used'] <= 12", "0 <= budget['used'] <= MAX_BATCHES")
    source=replace_once(source,'state, session, now):','state, session, now, paused=False):')
    source=replace_once(source,"mode = gpu_mode(now, budget['used'], budget['blocked'])", "mode = gpu_mode(now, budget['used'], budget['blocked'])\n    if paused:\n        mode = 'activation_hold'")
    return replace_once(source,'report = tick(controller, backend, scorer, budget, persist, STATE, SESSION, time.time())',
        "hold = folder / 'ACTIVATION_HOLD'\n            need(not hold.is_symlink(), 'ACTIVATION_HOLD_SYMLINK')\n            report = tick(controller, backend, scorer, budget, persist, STATE, SESSION, time.time(), paused=hold.exists())")


def backend_source(source):
    return replace_once(source,"need(self.calls<12,'TRIAL_BATCH_LIMIT')", "need(self.calls<108,'TRIAL_BATCH_LIMIT')")


def fixture_source(source):
    need(source.count("'used':12")==2,'FIXTURE_ANCHOR_CHANGED')
    return source.replace("'used':12", "'used':m.MAX_BATCHES")


def unit_source(source,old,new):
    need(source.count(old)==2,'UNIT_TRANSFORM_SCOPE')
    return source.replace(old,new)


def carry_budget(value):
    need(type(value.get('used')) is int and 0<=value['used']<=12
         and value.get('blocked')=='','OLD_BUDGET_REQUIRES_REVIEW')
    return {**value,'maximum':LIMIT,'previous_limit':12}


def fence(path):
    """Hold ledger write-intent lock only while no dispatch is outstanding.

    No INSERT/UPDATE/DELETE is performed. This prevents a new reservation
    between observing idle state and gracefully stopping this one worker.
    """
    need(path.resolve()==path and not path.is_symlink() and path.is_file(),'LEDGER_PATH')
    db=sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=.2,isolation_level=None)
    try:
        try:db.execute('BEGIN IMMEDIATE')
        except sqlite3.OperationalError as error:
            if 'locked' in str(error).lower():db.close();return None
            raise
        if db.execute("SELECT COUNT(*) FROM attempts WHERE state!='committed'").fetchone()[0]:
            db.rollback();db.close();return None
        return db
    except BaseException:db.close();raise
