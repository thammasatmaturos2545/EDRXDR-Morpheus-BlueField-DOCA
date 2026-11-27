"""Bounded experimental batch inference; no training or automatic retry."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import subprocess
import tempfile
import uuid

from step120_window_store import Store, canonical

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/".private/dfp"
STATE = BASE/"step120-live-check-qgvqbo_6/windows.sqlite"
NATIVE = BASE/"step116-h100-native-results-v1"
MODEL = "b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e"
GPU = "GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def checked(path, pin, cap=256*1024*1024):
    assert path.resolve() == path and path.is_file()
    assert not path.is_symlink() and path.stat().st_size <= cap
    with path.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest() == pin

def run_batch(folder, pin):
    os.umask(0o077)
    assert folder.resolve() == folder and folder.parent == BASE
    assert re.fullmatch(r"[0-9a-f]{64}",pin)
    candidate_path = folder/"candidate-windows.jsonl"
    checked(candidate_path,pin,4*1024*1024)
    candidates = [
        json.loads(x) for x in candidate_path.read_bytes().splitlines() if x.strip()
    ]
    assert 1 <= len(candidates) <= 32
    assert len({c["window_key"] for c in candidates}) == len(candidates)
    for c in candidates:
        assert c["snapshot_membership_reconciled"] is True
        assert c["window_closure_approved"] is False
        assert c["production_ready"] is False

    check = subprocess.check_output([
        "nvidia-smi","--id="+GPU,
        "--query-gpu=memory.used,utilization.gpu",
        "--format=csv,noheader,nounits",
    ],text=True).strip()
    memory, utilization = [int(x.strip()) for x in check.split(",")]
    assert memory < 1024 and utilization == 0, "GPU busy; no launch"

    inputs = [
        (NATIVE/"h100-native-model-private.pkl","/model.pkl",MODEL),
        (BASE/"step116-canary-v1/canary-windows.jsonl","/canary.jsonl",
         "013ebcdadc0c118e9dd6cc042a72745c236e1303ca02a32d61db5c55d144d149"),
        (NATIVE/"canary-window-scores-private.jsonl","/expected.jsonl",
         "4da8bff1a402d614debd1dc6606ce1fab0914725455e2ee58495ddcce8a1882d"),
        (candidate_path,"/candidate.jsonl",pin),
    ]
    for path,_,digest in inputs:
        checked(path,digest)

    template = (ROOT/"scripts/step120_gpu_snapshot.py").read_text()
    old = '"07b8d61ca3a20263069fa94624849c57d2a0a6a495a866e5d9681c949d8487b1"'
    assert template.count(old) == 1
    template = template.replace(old,"__import__('sys').argv[1]",1)
    old = "assert len(canary) == len(expected) == 4 and len(candidate) == 1"
    assert template.count(old) == 1
    template = template.replace(old,
        "assert len(canary) == len(expected) == 4 and 1 <= len(candidate) <= 32",1)
    template = template.replace(
        "STEP120_NEW_WINDOW_H100_SNAPSHOT_PASS","STEP121_GPU_BATCH_PASS")
    compile(template,"worker.py","exec")

    image = subprocess.check_output([
        "docker","image","inspect","--format","{{.Id}}",
        "nvcr.io/nvidia/morpheus/morpheus:25.06-runtime"
    ],text=True).strip()
    assert image.startswith("sha256:")
    run = Path(tempfile.mkdtemp(prefix="step121-gpu-batch-",dir=BASE))
    worker = run/"worker.py"
    worker.write_text(template)
    out = run/"results"
    out.mkdir(mode=0o700)

    # Durable dispatch ledger: an uncertain run cannot be silently retried.
    jobs = [sha(canonical([MODEL,c["window_key"],
                          c["window_revision"]]).encode()) for c in candidates]
    store = Store(STATE)
    try:
        with store.db:
            store.db.execute("BEGIN IMMEDIATE")
            store.db.execute("""
                CREATE TABLE IF NOT EXISTS inference_attempts (
                    job TEXT PRIMARY KEY, state TEXT NOT NULL,
                    run_directory TEXT NOT NULL
                )
            """)
            for c,job in zip(candidates,jobs):
                current = store.db.execute(
                    "SELECT revision,status FROM windows WHERE window_key=?",
                    (c["window_key"],)).fetchone()
                assert current == (c["window_revision"],"pending"), \
                    "Window changed or already scored"
                assert not store.db.execute(
                    "SELECT 1 FROM inference_attempts WHERE job=?",
                    (job,)).fetchone(), "Prior attempt exists; review required"
                store.db.execute(
                    "INSERT INTO inference_attempts VALUES (?,'dispatched',?)",
                    (job,str(run)))
    finally:
        store.close()

    name = "nexus-step121-"+uuid.uuid4().hex[:12]
    cmd = [
        "docker","run","--rm","--pull=never","--name",name,
        "--gpus","device="+GPU,
        "--user",f"{os.getuid()}:{os.getgid()}",
        "--network=none","--read-only","--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=4g","--cpus=2","--pids-limit=256",
        "--tmpfs","/tmp:rw,nosuid,nodev,size=512m,mode=1777",
        "-e","HOME=/tmp","-e","PYTHONDONTWRITEBYTECODE=1",
        "-e","CUDA_CACHE_PATH=/tmp/cuda-cache",
        "--mount",f"type=bind,src={worker},dst=/worker.py,readonly",
        "--mount",f"type=bind,src={out},dst=/out",
    ]
    for path,destination,_ in inputs:
        cmd += ["--mount",
                f"type=bind,src={path},dst={destination},readonly"]
    cmd += ["--entrypoint","/opt/conda/envs/morpheus/bin/python",
            image,"-B","/worker.py",pin]
    print("STEP121_RUN_DIRECTORY="+str(run),flush=True)
    try:
        result = subprocess.run(cmd,timeout=180)
    except BaseException:
        subprocess.run(["docker","rm","-f",name],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        raise
    assert result.returncode == 0, "Inference failed; review dispatch ledger"
    for path,_,digest in inputs:
        checked(path,digest)

    summary = json.loads((out/"summary.json").read_bytes())
    assert summary["status"] == "STEP121_GPU_BATCH_PASS"
    assert summary["canary_max_absolute_difference"] == 0
    raw = (out/"window-scores.jsonl").read_bytes()
    assert sha(raw) == summary["result_sha256"]
    scores = [json.loads(x) for x in raw.splitlines() if x.strip()]
    assert len(scores) == len(candidates)

    store = Store(STATE)
    try:
        with store.db:
            store.db.execute("BEGIN IMMEDIATE")
            for c,r,job in zip(candidates,scores,jobs):
                for field in (
                    "window_key","window_revision","window_start_utc",
                    "subject_ref","endpoint_ref","feature_order",
                    "features","membership_refs",
                ):
                    assert r[field] == c[field]
                assert r["model_sha256"] == MODEL
                assert r["model_inference_executed"] is True
                assert r["gpu_backend"] == "native_morpheus_dfp"
                assert r["ai_severity"] is None
                for flag in (
                    "production_ready","automated_response_allowed",
                    "source_coverage_accepted","source_sync_completeness_validated",
                    "eligibility_policy_approved","detection_quality_accepted",
                    "ai_severity_calibrated","window_closure_approved",
                ):
                    assert r[flag] is False
                value = r["raw_anomaly_score"]
                assert type(value) in (int,float)
                assert math.isfinite(value) and value >= 0
                current = store.db.execute(
                    "SELECT revision,status FROM windows WHERE window_key=?",
                    (c["window_key"],)).fetchone()
                assert current == (c["window_revision"],"pending"), \
                    "Revision changed during inference; no scores committed"
                snapshot = store.snapshot(c["window_key"])
                assert snapshot["features"] == c["features"]
                assert snapshot["membership_refs"] == sorted(c["membership_refs"])

                evidence = canonical({
                    "result_sha256":sha(raw), "candidate_sha256":pin,
                    "score":r,
                })
                store.db.execute("INSERT INTO scores VALUES (?,?,?,?)",(
                    c["window_key"],c["window_revision"],MODEL,value))
                store.db.execute("INSERT INTO score_evidence VALUES (?,?,?,?)",(
                    c["window_key"],c["window_revision"],MODEL,evidence))
                store.db.execute(
                    "UPDATE windows SET status='scored' WHERE window_key=?",
                    (c["window_key"],))
                store.db.execute(
                    "UPDATE inference_attempts SET state='committed' WHERE job=?",
                    (job,))
    finally:
        store.close()

    report = {
        "status":"STEP121_GPU_BATCH_DURABLY_COMMITTED",
        "windows":len(scores),
        "event_associations":sum(len(r["membership_refs"]) for r in scores),
        "canary_max_absolute_difference":0.0,
        "run_directory":str(run),
        "scope":"experimental_reconciled_snapshots",
        "calibrated":False, "training_performed":False,
        "production_changed":False,
    }
    (run/"acceptance.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2),flush=True)
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch",required=True)
    parser.add_argument("--sha256",required=True)
    args = parser.parse_args()
    run_batch(Path(args.batch),args.sha256)
