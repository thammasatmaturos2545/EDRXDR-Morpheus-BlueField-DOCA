"""Read-only projection of current-revision experimental DFP evidence."""
from pathlib import Path
import json, math, os, re, sqlite3, sys

ROOT = Path(__file__).resolve().parents[1]
DB = Path("/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step120-live-check-qgvqbo_6/windows.sqlite")
MODEL = "b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e"
HEX = re.compile(r"[0-9a-f]{64}")

def main():
    assert len(sys.argv) == 2 and len(sys.argv[1]) <= 8000
    ids = json.loads(sys.argv[1])
    assert isinstance(ids, list) and 1 <= len(ids) <= 100
    assert all(isinstance(uid,str) and HEX.fullmatch(uid) for uid in ids)
    assert len(set(ids)) == len(ids)
    assert DB.resolve() == DB and DB.is_file() and not DB.is_symlink()
    info = DB.stat()
    assert info.st_uid == os.getuid()
    assert not info.st_mode & 0o077
    assert info.st_size <= 64*1024*1024

    con = sqlite3.connect(DB.as_uri()+"?mode=ro", uri=True, timeout=3)
    con.execute("PRAGMA query_only=ON")
    con.execute("BEGIN")
    scores, statuses = [], []
    try:
        for uid in ids:
            row = con.execute("""
                SELECT e.payload,e.window_key,w.revision,w.status,
                       s.raw_score,v.evidence_json
                FROM events e
                JOIN windows w ON w.window_key=e.window_key
                LEFT JOIN scores s ON s.window_key=w.window_key
                  AND s.revision=w.revision AND s.model_sha=?
                LEFT JOIN score_evidence v ON v.window_key=s.window_key
                  AND v.revision=s.revision AND v.model_sha=s.model_sha
                WHERE e.uid=?
            """, (MODEL,uid)).fetchone()
            if row is None:
                statuses.append({"event_uid":uid, "status":"not_in_store"})
                continue
            payload, key, revision, status, value, evidence_raw = row
            if status == "pending":
                statuses.append({"event_uid":uid, "status":"pending_window"})
                continue
            assert status == "scored" and evidence_raw is not None
            assert type(value) in (int,float)
            assert math.isfinite(value) and value >= 0
            event = json.loads(payload)
            evidence = json.loads(evidence_raw)
            record = evidence["score"]
            assert all(HEX.fullmatch(evidence[name]) for name in (
                "result_sha256", "candidate_sha256"))
            assert record["window_key"] == key
            assert record["window_revision"] == revision
            assert record["model_sha256"] == MODEL
            assert record["raw_anomaly_score"] == value
            assert record["gpu_backend"] == "native_morpheus_dfp"
            assert record["model_inference_executed"] is True
            assert record["score_scope"] == "subject_5min_window"
            assert record["ai_severity"] is None
            assert uid in record["membership_refs"]
            assert event["subject_ref"] == record["subject_ref"]
            assert event["endpoint_ref"] == record["endpoint_ref"]
            for flag in (
                "production_ready", "automated_response_allowed",
                "source_coverage_accepted", "source_sync_completeness_validated",
                "eligibility_policy_approved", "detection_quality_accepted",
                "ai_severity_calibrated", "window_closure_approved",
            ):
                assert record[flag] is False

            scores.append({
                "event_uid":uid,
                "raw_anomaly_score":value,
                "score_scope":"subject_5min_window",
                "ai_status":"experimental_gpu_scored_uncalibrated",
                "ai_severity":None,
                "ai_risk_level":None,
                "assessment_status":"calibration_pending",
                "gpu_backend":"native_morpheus_dfp",
                "model_sha256":MODEL,
                "window_start_utc":record["window_start_utc"],
                "window_revision":revision,
                "source_coverage_accepted":False,
                "source_sync_completeness_validated":False,
                "eligibility_policy_approved":False,
                "score_origin":"step120_store",
            })
            statuses.append({"event_uid":uid, "status":"scored_snapshot"})
    finally:
        con.close()
    print(json.dumps({
        "source":"step120_dynamic_store",
        "experimental":True, "calibrated":False,
        "source_gates_approved":False,
        "snapshot_only":True,
        "continuous_scoring_implemented":False,
        "scores":scores, "statuses":statuses,
    }, allow_nan=False))

if __name__ == "__main__":
    main()
