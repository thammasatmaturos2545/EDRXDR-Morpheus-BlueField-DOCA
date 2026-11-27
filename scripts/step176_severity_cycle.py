
"""Bounded Dev shadow scoring; no Kafka publication or production writes."""
from pathlib import Path
import argparse, fcntl, hashlib, json, os, re
import subprocess, sys, tempfile, time, uuid
from step173_severity_store import Store
from step174_severity_inbox import Inbox

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/".private/dfp"
STATE = BASE/"severity-dynamic-store-0u1b2w8d"
ORIGINAL = Path("/home/saiuser/EDRXDR-Morpheus")
IMAGE = "sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e"
PINS = {'step176_capture_worker.py': '2a2ee40db8b520c16d12dc814aaeb145207cf7ec5225385521332241b5d79533', 'step176_score_worker.py': '81d6f3771d1b2cc563d9e06e11a5481c0015ce7a42b6251b22840c4697563cdf'}

def emit(value):
    print(json.dumps(value, indent=2), flush=True)

def verify_stream():
    p = STATE/"stream-identity-private.json"
    saved = json.loads(p.read_text())
    result = subprocess.run([
        "docker", "exec", "edrxdr-kafka",
        "/opt/kafka/bin/kafka-topics.sh",
        "--bootstrap-server", "localhost:29092",
        "--describe", "--topic", "morpheus-input",
    ], capture_output=True, text=True, timeout=30)
    match = re.search(r"\bTopicId:\s*(\S+)", result.stdout)
    assert result.returncode == 0 and match
    assert match.group(1) == saved["identity"]["topic_id"]

def run_container(helper, work, gpu):
    path = ROOT/"scripts"/helper
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PINS[helper]
    (work/"runner.py").write_bytes(raw)
    name = "nexus-severity-cycle-"+uuid.uuid4().hex[:12]
    args = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--network", "none" if gpu else "edrxdr-net",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--read-only", "--tmpfs", "/tmp:rw,size=1g",
        "--shm-size", "1g",
    ]
    if gpu:
        args += ["--gpus", "device=GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11"]
    for setting in (
        "PYTHONDONTWRITEBYTECODE=1",
        "PYTHONPATH=/queue:/scripts:/replay:/worker",
        "HF_HUB_OFFLINE=1", "TRANSFORMERS_OFFLINE=1",
        "HF_HOME=/tmp/huggingface", "CUPY_CACHE_DIR=/tmp/cupy",
        "HOME=/tmp", "LIVE_INFERENCE_RUN_ALLOWED=1",
    ):
        args += ["-e", setting]
    mounts = [
        (ROOT/"scripts", "/queue", True),
        (ORIGINAL/"morpheus", "/worker", True),
        (STATE, "/state", gpu),
        (work, "/work", False),
    ]
    if gpu:
        mounts += [
            (ORIGINAL/"training", "/scripts", True),
            (ORIGINAL/"replay", "/replay", True),
            (ORIGINAL/"reports/morpheus-raw-offline-check-20261008T203523Z-1803526",
             "/evidence", True),
        ]
        args += [
            "--mount",
            "type=volume,source=edrxdr-model-output,target=/models,readonly",
        ]
    for source, destination, readonly in mounts:
        args += [
            "--mount",
            f"type=bind,source={source},target={destination}"
            + (",readonly" if readonly else ""),
        ]
    args += [
        "--entrypoint", "/opt/conda/envs/morpheus/bin/python",
        IMAGE, "-B", "/work/runner.py",
    ]
    with (work/"runtime-private.log").open("x") as log:
        process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
        try:
            code = process.wait(timeout=300 if gpu else 110)
        except BaseException:
            subprocess.run(
                ["docker", "rm", "-f", name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=20,
            )
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                pass
            raise
    assert code == 0, "Container failed; inspect private runtime log: "+str(work)

def cycle(number):
    verify_stream()
    queue = Inbox(STATE/"inbox.sqlite")
    try:
        unresolved = queue.db.execute(
            "SELECT COUNT(*) FROM attempts WHERE state='dispatched'"
        ).fetchone()[0]
        assert unresolved == 0, "Unresolved GPU attempt; manual reconciliation required"
    finally:
        queue.close()

    capture = Path(tempfile.mkdtemp(prefix="severity-auto-capture-", dir=BASE))
    run_container("step176_capture_worker.py", capture, False)
    verify_stream()
    receipt = json.loads((capture/"receipt.json").read_text())
    assert receipt["status"] in (
        "KAFKA_CHECKPOINT_RESUME_CAPTURE_PASS",
        "KAFKA_RESUME_MORE_CAPTURE_REQUIRED",
    )

    queue = Inbox(STATE/"inbox.sqlite")
    try:
        pending = queue.db.execute(
            "SELECT COUNT(*) FROM inbox WHERE state='pending'"
        ).fetchone()[0]
        if not pending:
            emit({"status": "SEVERITY_CYCLE_IDLE", "cycle": number,
                  "checkpoint_capture": receipt["status"],
                  "production_changed": False})
            return

        work = Path(tempfile.mkdtemp(prefix="severity-auto-score-", dir=BASE))
        attempt = uuid.uuid4().hex
        (work/"attempt-private.json").write_text(json.dumps({
            "attempt_id": attempt,
            "expected_evidence_file": str(work/"results-private.json"),
        }))
        claimed = queue.claim(attempt, limit=8)
        assert claimed
        records = [row["payload"] for row in claimed]
        (work/"input-private.json").write_text(json.dumps(records))
    finally:
        queue.close()

    emit({"status": "SEVERITY_CYCLE_GPU_STARTED", "cycle": number,
          "events": len(claimed), "private_directory": str(work)})
    run_container("step176_score_worker.py", work, True)
    evidence = work/"results-private.json"
    raw = evidence.read_bytes()
    result = json.loads(raw)
    assert result["input_sha256"] == hashlib.sha256(
        (work/"input-private.json").read_bytes()
    ).hexdigest()
    rows = result["scores"]
    assert len(rows) == len(claimed)
    assert len({r["event_uid"] for r in rows}) == len(rows)
    expected = {r["uid"]: r["payload"] for r in claimed}
    assert {r["event_uid"] for r in rows} == set(expected)
    for row in rows:
        for field in (
            "source_topic", "source_partition", "source_offset",
            "input_topic", "input_partition", "input_offset",
        ):
            assert row[field] == expected[row["event_uid"]][field]

    pin = hashlib.sha256(raw).hexdigest()
    store = Store(STATE/"scores.sqlite")
    queue = Inbox(STATE/"inbox.sqlite")
    try:
        imported = store.ingest_shadow(evidence, pin)
        queue.complete(attempt, pin)
        total = store.db.execute("SELECT COUNT(*) FROM scores").fetchone()[0]
        pending = queue.db.execute(
            "SELECT COUNT(*) FROM inbox WHERE state='pending'"
        ).fetchone()[0]
    finally:
        store.close()
        queue.close()

    checked = subprocess.run([
        sys.executable, "-I", "-B", str(STATE/"read_scores.py"),
        json.dumps(list(expected)),
    ], capture_output=True, text=True, timeout=15)
    assert checked.returncode == 0, "Import complete; reader review required"
    visible = json.loads(checked.stdout)
    assert len(visible["scores"]) == len(rows)
    assert all(r["score_origin"] == "new_event_shadow" for r in visible["scores"])
    report = {
        "status": "SEVERITY_AUTOMATIC_CYCLE_PASS",
        "cycle": number,
        "new_scores": imported["inserted"],
        "total_store_records": total,
        "pending_inbox_events": pending,
        "checkpoint_capture": receipt["status"],
        "production_changed": False,
        "permanent_service_installed": False,
    }
    (work/"receipt-final.json").write_text(json.dumps(report, indent=2)+"\n")
    emit(report)

def main():
    os.umask(0o077)
    import signal
    def stop_requested(signum, frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, stop_requested)
    parser = argparse.ArgumentParser()
    parser.add_argument("--cycles", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.cycles <= 3:
        parser.error("cycles must be 1..3")
    lock_path = STATE/".worker.lock"
    assert not lock_path.is_symlink()
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for number in range(1, args.cycles+1):
            cycle(number)
            if number < args.cycles:
                time.sleep(15)
    emit({"status": "BOUNDED_SEVERITY_WORKER_FINISHED",
          "cycles": args.cycles, "production_changed": False})

if __name__ == "__main__":
    main()
