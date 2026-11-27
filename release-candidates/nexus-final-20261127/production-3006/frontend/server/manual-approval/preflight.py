import json
import os
import sqlite3
import sys
import time
import runpy
from pathlib import Path
from contextlib import closing

JOURNAL = Path(
    "/home/saiuser/nexus007-transport-candidate-qFl2oS/"
    "runtime007/journal.sqlite3"
)

def reply(ok, reason, **extra):
    return {
        "ok": ok,
        "reason": reason,
        "mode": "dev_approval_preflight",
        "dispatch_executed": False,
        "approval_consumed": False,
        "production_approved": False,
        "automated_response_allowed": False,
        **extra
    }

def pending():
    with closing(sqlite3.connect(
        JOURNAL.as_uri() + "?mode=ro",
        uri=True, timeout=3
    )) as db:
        db.execute("PRAGMA query_only=ON")
        return db.execute(
            "SELECT 1 FROM requests "
            "WHERE state='PENDING' LIMIT 1"
        ).fetchone() is not None

def check(agent, ip, operation):
    if (
        agent != "007"
        or ip not in ("192.0.2.10", "198.51.100.20")
        or operation not in ("block", "unblock")
    ):
        return reply(False, "TARGET_NOT_AUTHORIZED")

    try:
        if pending():
            return reply(False, "RECOVERY_REVIEW_REQUIRED")
    except Exception:
        return reply(False, "JOURNAL_UNAVAILABLE")

    token = os.environ.get("NEXUS_APPROVAL_STATUS_TOKEN")

    if not token:
        return reply(False, "APPROVAL_STATUS_UNAVAILABLE")

    try:
        client = runpy.run_path(str(
            Path(__file__).with_name(
                "approval_status_client_v2.py"
            )
        ))

        started = time.monotonic()

        result = client["check_status"](
            token, agent, ip, operation
        )

        if result.get("ok") is not True:
            return reply(False, result["reason"])

        result = client["validate_response"](
            json.dumps(result).encode(),
            agent, ip, operation
        )

        if pending():
            return reply(False, "RECOVERY_REVIEW_REQUIRED")

        remaining = int(
            result["remaining_seconds"]
            - (time.monotonic() - started)
            - 1
        )

        if not 0 < remaining <= 60:
            return reply(False, "APPROVAL_EXPIRED")

        return reply(
            True,
            "APPROVAL_FILE_VALID",
            expires_in=remaining
        )

    except Exception:
        return reply(False, "APPROVAL_PREFLIGHT_FAILED")

if __name__ == "__main__":

    if sys.argv[1:] == ["--journal-only"]:
        try:
            blocked = pending()
            result = reply(
                not blocked,
                "RECOVERY_REVIEW_REQUIRED"
                if blocked else "JOURNAL_CLEAR"
            )
        except Exception:
            result = reply(False, "JOURNAL_UNAVAILABLE")
        print(json.dumps(result))
    else:
        print(json.dumps(check(*sys.argv[1:])))

