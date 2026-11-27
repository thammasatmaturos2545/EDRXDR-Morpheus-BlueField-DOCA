import sqlite3
import json
from pathlib import Path
from contextlib import closing

from live_lab_transport007 import build_payload


class ResponseJournal:

    def __init__(self, path):
        self.path = Path(path)

        with closing(self.connect()) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS requests (
                    request_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    state TEXT NOT NULL CHECK (
                        state IN (
                            'PENDING',
                            'VERIFIED',
                            'NOT_DISPATCHED'
                        )
                    ),
                    created_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def connect(self):
        db = sqlite3.connect(
            self.path,
            timeout=5,
            isolation_level=None
        )
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA trusted_schema=OFF")
        return db

    def has_unresolved(self):
        with closing(self.connect()) as db:
            return db.execute(
                "SELECT 1 FROM requests "
                "WHERE state='PENDING' LIMIT 1"
            ).fetchone() is not None

    def begin(self, request):
        build_payload(request)

        payload = json.dumps(
            request, sort_keys=True
        )

        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")

            existing = db.execute(
                "SELECT 1 FROM requests "
                "WHERE request_id=? OR state='PENDING' LIMIT 1",
                (request["request_id"],)
            ).fetchone()

            if existing:
                db.rollback()
                return False

            db.execute(
                "INSERT INTO requests "
                "(request_id,payload,state) "
                "VALUES (?,?,'PENDING')",
                (request["request_id"], payload)
            )

            db.commit()
            return True

    def finish(self, request, state):
        build_payload(request)

        if state not in (
            "VERIFIED", "NOT_DISPATCHED"
        ):
            raise ValueError("INVALID_STATE")

        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")

            cursor = db.execute(
                "UPDATE requests SET state=? "
                "WHERE request_id=? AND payload=? "
                "AND state='PENDING'",
                (
                    state,
                    request["request_id"],
                    json.dumps(request, sort_keys=True)
                )
            )

            if cursor.rowcount != 1:
                db.rollback()
                raise RuntimeError("JOURNAL_MISMATCH")

            db.commit()
