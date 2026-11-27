"""Bounded read-only source intake and replayable pending-window projection."""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import quote
from collections import Counter
import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import tempfile
import time

from step120_intake import Inbox, canonical
from step120_window_store import Store

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/(
    ".private/dfp/step120-intake-plan-i6ikxe4y/plan-private.json")
PIN = "0a0c3b5d8b6bdd3ef0d45195054f91101d8ad69d628aa7772c4838c924e5cd61"

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def checked_file(p, cap):
    assert p.resolve() == p and p.is_file() and not p.is_symlink()
    info = p.stat()
    assert info.st_uid == os.getuid()
    assert info.st_size <= cap
    return p.read_bytes()

def source(plan):
    p = Path(plan["source"]["path"])
    assert p.resolve() == p and p.is_file() and not p.is_symlink()
    info = p.stat()
    assert (info.st_dev, info.st_ino) == (
        plan["source"]["device"], plan["source"]["inode"])
    con = sqlite3.connect(
        "file:"+quote(str(p), safe="/")+"?mode=ro",
        uri=True, timeout=5)
    con.execute("PRAGMA query_only=ON")
    con.execute("BEGIN")
    return con

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume")
    args = parser.parse_args()
    os.umask(0o077)

    raw = checked_file(PLAN, 1024*1024)
    assert digest(raw) == PIN, "Plan changed"
    plan = json.loads(raw)
    assert plan["schema"] == "step120-intake-plan-v1"
    assert plan["gpu_enabled"] is False
    assert plan["automated_response_allowed"] is False

    base = ROOT/".private/dfp"
    assert base.resolve() == base and base.is_dir()
    assert subprocess.run([
        "git","check-ignore","-q",
        ".private/dfp/step120-live-check/inbox.sqlite"
    ], cwd=ROOT).returncode == 0

    code_pins = {
        name: digest(checked_file(ROOT/"scripts"/name, 256*1024))
        for name in (
            "step120_follow.py", "step120_intake.py",
            "step120_window_store.py")
    }

    if args.resume:
        work = Path(args.resume)
        assert work.resolve() == work and work.parent == base
        assert work.is_dir() and work.stat().st_uid == os.getuid()
        config = json.loads(checked_file(work/"config.json", 128*1024))
        assert config["plan_sha256"] == PIN
        assert config["code_sha256"] == code_pins, "Code changed; review required"
        assert config["source"] == plan["source"]
    else:
        con = source(plan)
        try:
            high = con.execute(
                "SELECT COALESCE(MAX(rowid),0) FROM events").fetchone()[0]
            boundary = (int(time.time())//300+1)*300
        finally:
            con.close()
        work = Path(tempfile.mkdtemp(prefix="step120-live-check-", dir=base))
        config = {
            "schema": "step120-live-intake-v1",
            "plan_sha256": PIN, "code_sha256": code_pins,
            "source": plan["source"],
            "baseline_rowid": high,
            "first_window_epoch": boundary,
            "activated_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        # Initialize durable metadata before publishing config.
        inbox = Inbox(work/"inbox.sqlite")
        try:
            inbox.initialize(config, high)
        finally:
            inbox.close()
        with (work/"config.json").open("x") as f:
            f.write(canonical(config)+"\n")
            f.flush()
            os.fsync(f.fileno())

    import fcntl
    with (work/".lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        inbox = Inbox(work/"inbox.sqlite")
        store = Store(work/"windows.sqlite")
        projection_source = digest(canonical(config).encode())
        print("STEP120_WORK="+str(work), flush=True)
        print("FIRST_FULL_WINDOW_UTC="+datetime.fromtimestamp(
            config["first_window_epoch"], timezone.utc).isoformat(), flush=True)
        print("INTAKE_ONLY; GPU=False; risk=Not_assessed", flush=True)
        deadline = time.monotonic()+1200

        try:
            while time.monotonic() < deadline:
                if (work/"STOP").exists():
                    print("STOP_FILE_DETECTED", flush=True)
                    break
                assert sum(p.stat().st_size for p in work.iterdir()
                           if p.is_file()) < 64*1024*1024, "State size limit"

                cursor = inbox.db.execute(
                    "SELECT cursor FROM metadata WHERE id=1").fetchone()[0]
                con = source(plan)
                try:
                    high = con.execute(
                        "SELECT COALESCE(MAX(rowid),0) FROM events").fetchone()[0]
                    assert high >= cursor, "Source rowid regression"
                    rows = con.execute(
                        "SELECT rowid,event_uid,timestamp_utc,rule_id,"
                        "agent_id,raw_json FROM events "
                        "WHERE rowid>? AND rowid<=? ORDER BY rowid LIMIT 500",
                        (cursor, high)).fetchall()
                finally:
                    con.close()

                inbox.accept(config, cursor, rows, plan,
                             config["first_window_epoch"])

                # Independent projection checkpoint; inbox remains replayable.
                previous = store.db.execute(
                    "SELECT last_rowid FROM checkpoints WHERE source=?",
                    (projection_source,)).fetchone()
                projected = previous[0] if previous else 0
                pending = inbox.db.execute(
                    "SELECT rowid,decision FROM inbox WHERE rowid>? "
                    "ORDER BY rowid LIMIT 500", (projected,)).fetchall()
                if pending:
                    decisions = [json.loads(r[1]) for r in pending]
                    events = [d["event"] for d in decisions
                              if d["status"] == "pending"]
                    store.ingest(projection_source, projected,
                                 pending[-1][0], events)

                statuses = Counter(
                    json.loads(r[0])["status"]
                    for r in inbox.db.execute("SELECT decision FROM inbox"))
                print(json.dumps({
                    "status": "STEP120_INTAKE_POLL",
                    "utc": datetime.now(timezone.utc).isoformat(),
                    "new_source_rows": len(rows),
                    "source_backlog_rows": high-(rows[-1][0] if rows else cursor),
                    "inbox_status_counts": dict(statuses),
                    "pending_windows": store.db.execute(
                        "SELECT COUNT(*) FROM windows WHERE status='pending'"
                    ).fetchone()[0],
                    "scores": 0,
                    "window_closure_approved": False,
                }), flush=True)
                time.sleep(15)
        except KeyboardInterrupt:
            print("STEP120_STOPPED_BY_OWNER", flush=True)
        finally:
            inbox.close()
            store.close()
            print("STEP120_INTAKE_CLOSED; state preserved; no GPU", flush=True)

if __name__ == "__main__":
    main()
