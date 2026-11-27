"""STEP 113: Candidate integrity precheck; not independent coverage acceptance."""
import collections
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".private/dfp/candidate-windows.jsonl"

FEATURES = (
    "ssh_auth_success",
    "ssh_auth_failure",
    "pam_session_open",
    "pam_session_close",
    "pam_auth_failure",
    "sudo_invocation",
)

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def main():
    require(DATA.is_file() and not DATA.is_symlink(),
            "CANDIDATE_FILE_INVALID")

    subjects = set()
    endpoints = set()
    memberships = set()
    window_keys = set()
    total_memberships = 0
    total_feature_counts = 0
    windows = 0
    invalid = collections.Counter()

    for line in DATA.open(encoding="utf-8"):
        if not line.strip():
            continue

        windows += 1
        w = json.loads(line)
        require(type(w) is dict, "INVALID_WINDOW_RECORD")

        subject = w.get("subject_ref")
        endpoint = w.get("endpoint_ref")
        start = w.get("window_start_utc")

        require(type(subject) is str and bool(subject),
                "INVALID_SUBJECT")
        require(type(endpoint) is str and bool(endpoint),
                "INVALID_ENDPOINT")
        require(type(start) is str, "INVALID_TIME")

        timestamp = datetime.datetime.fromisoformat(
            start.replace("Z", "+00:00")
        )
        require(timestamp.tzinfo is not None,
                "TIMEZONE_MISSING")
        require(
            int(timestamp.timestamp()) % 300 == 0,
            "WINDOW_NOT_FIVE_MINUTE_ALIGNED"
        )

        key = (endpoint, subject, start)
        if key in window_keys:
            invalid["duplicate_window_keys"] += 1
        window_keys.add(key)

        subjects.add(subject)
        endpoints.add(endpoint)

        features = w.get("features")
        order = w.get("feature_order")
        refs = w.get("membership_refs")

        require(type(features) is dict, "INVALID_FEATURES")
        require(set(features) == set(FEATURES),
                "FEATURE_SET_MISMATCH")
        require(order == list(FEATURES),
                "FEATURE_ORDER_MISMATCH")
        require(type(refs) is list, "INVALID_MEMBERSHIPS")

        feature_total = 0
        for feature in FEATURES:
            value = features[feature]
            require(type(value) is int and value >= 0,
                    "INVALID_FEATURE_COUNT")
            feature_total += value

        if feature_total != len(refs):
            invalid["feature_membership_mismatch"] += 1

        total_feature_counts += feature_total
        total_memberships += len(refs)

        for ref in refs:
            require(type(ref) is str and bool(ref),
                    "INVALID_EVENT_REFERENCE")
            if ref in memberships:
                invalid["duplicate_event_memberships"] += 1
            memberships.add(ref)

        for flag in (
            "source_coverage_accepted",
            "model_compatibility_approved",
            "production_ready",
            "automated_response_allowed",
        ):
            if w.get(flag) is not False:
                invalid["unsafe_" + flag] += 1

        if w.get("ai_score") is not None:
            invalid["unexpected_ai_scores"] += 1

    print("===== STEP 113 CANDIDATE PRECHECK =====")
    print("WINDOWS:", windows)
    print("SUBJECTS:", len(subjects))
    print("ENDPOINTS:", len(endpoints))
    print("EVENT_MEMBERSHIPS:", total_memberships)
    print("UNIQUE_EVENT_MEMBERSHIPS:", len(memberships))
    print("SUM_FEATURE_COUNTS:", total_feature_counts)
    print("ERROR_COUNTS:", dict(sorted(invalid.items())))

    require(windows == 1892, "WINDOW_COUNT_MISMATCH")
    require(len(subjects) == 56, "SUBJECT_COUNT_MISMATCH")
    require(len(endpoints) == 5, "ENDPOINT_COUNT_MISMATCH")
    require(total_memberships == 6704, "EVENT_COUNT_MISMATCH")
    require(len(memberships) == 6704, "EVENT_UNIQUENESS_FAILED")
    require(total_feature_counts == 6704, "FEATURE_COUNT_MISMATCH")
    require(not invalid, "CANDIDATE_INTEGRITY_FAILED")

    print("CANDIDATE_INTEGRITY_PRECHECK: PASS")
    print("INDEPENDENT_WAZUH_SOURCE_COVERAGE: NOT_VALIDATED")
    print("MODEL_REUSE_APPROVED: False")
    print("AI_SEVERITY_CALIBRATED: False")
    print("PRODUCTION_MODIFIED: False")

if __name__ == "__main__":
    main()
