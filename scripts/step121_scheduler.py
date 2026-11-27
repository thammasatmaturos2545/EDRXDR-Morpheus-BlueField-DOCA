"""Bounded experimental scheduler; no service installation or production writes."""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import fcntl
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time

from step121_ready_queue import once
from step121_score_batch import run_batch

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/".private/dfp/step120-live-check-qgvqbo_6"

def launch_allowed(report, remaining, batches):
    return (
        report.get("status") == "STEP121_READY_QUEUE_PREVIEW"
        and report.get("ready_windows",0) > 0
        and not report.get("blocked_windows")
        and remaining >= 200
        and batches < 3
    )

def emit(status, **fields):
    print(json.dumps({
        "status":status,
        "utc":datetime.now(timezone.utc).isoformat(),
        **fields,
    }),flush=True)

def stats(activated):
    p = WORK/"windows.sqlite"
    con = sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=5)
    con.execute("PRAGMA query_only=ON")
    con.execute("BEGIN")
    try:
        counts = dict(con.execute(
            "SELECT status,COUNT(*) FROM windows GROUP BY status"))
        after_activation = 0
        for (payload,) in con.execute("SELECT payload FROM events"):
            if json.loads(payload)["timestamp"] >= activated:
                after_activation += 1
        return {
            "current_window_status_counts":counts,
            "events_after_scheduler_activation":after_activation,
        }
    finally:
        con.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    args = parser.parse_args()
    if args.self_test:
        ready = {
            "status":"STEP121_READY_QUEUE_PREVIEW",
            "ready_windows":1, "blocked_windows":[],
        }
        assert launch_allowed(ready,200,0)
        assert not launch_allowed(ready,199,0)
        assert not launch_allowed(ready,1200,3)
        assert not launch_allowed({**ready,"ready_windows":0},1200,0)
        assert not launch_allowed(
            {**ready,"blocked_windows":[{}]},1200,0)
        assert not launch_allowed(
            {"status":"STEP121_QUEUE_WAITING"},1200,0)
        print("STEP121_SCHEDULER_GATES_PASS")
        return

    os.umask(0o077)
    assert WORK.resolve() == WORK and WORK.is_dir()
    with (WORK/".scheduler.lock").open("a+b") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Confirm no existing intake writer before starting our own.
        with (WORK/".lock").open("a+b") as intake_lock:
            fcntl.flock(intake_lock,fcntl.LOCK_EX | fcntl.LOCK_NB)

        activated = time.time()
        deadline = time.monotonic()+1200
        batches = 0
        log_path = WORK/(
            "scheduler-intake-"+datetime.now(timezone.utc).strftime(
                "%Y%m%dT%H%M%S%fZ")+".log")
        with log_path.open("x") as log:
            child = subprocess.Popen([
                sys.executable,"-B",
                str(ROOT/"scripts/step120_follow.py"),
                "--resume",str(WORK),
            ],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            try:
                emit("STEP121_SCHEDULER_STARTED",
                     maximum_seconds=1200,maximum_gpu_batches=3,
                     intake_log=str(log_path),
                     scope="experimental_reconciled_snapshots",
                     ai_risk="Not assessed",production_changed=False)
                time.sleep(3)
                while time.monotonic() < deadline:
                    if child.poll() is not None:
                        raise RuntimeError(
                            "Intake exited; inspect private intake log")
                    if (WORK/"STOP").exists():
                        emit("STEP121_STOP_FILE_DETECTED")
                        break

                    report = once()
                    if report.get("blocked_windows"):
                        raise RuntimeError(
                            "Membership reconciliation blocked; review required")
                    remaining = deadline-time.monotonic()
                    if launch_allowed(report,remaining,batches):
                        emit("STEP121_AUTOMATIC_BATCH_START",
                             ready_windows=report["ready_windows"])
                        result = run_batch(
                            Path(report["batch_directory"]),
                            report["candidate_sha256"])
                        batches += 1
                        emit("STEP121_AUTOMATIC_BATCH_COMMITTED",
                             windows=result["windows"],
                             event_associations=result["event_associations"],
                             gpu_batches_this_run=batches)

                    emit("STEP121_SCHEDULER_POLL",
                         queue_status=report["status"],
                         ready_windows=report.get("ready_windows",0),
                         gpu_batches_this_run=batches,
                         **stats(activated))
                    time.sleep(15)
            except KeyboardInterrupt:
                emit("STEP121_STOPPED_BY_OWNER")
            finally:
                if child.poll() is None:
                    child.send_signal(signal.SIGINT)
                    try:
                        child.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
                emit("STEP121_SCHEDULER_CLOSED",
                     state_preserved=True,production_changed=False)

if __name__ == "__main__":
    main()
