"""Read-only exact identity lookup for response preview."""

import argparse
import json
import re
import runpy
import sqlite3
import time
from pathlib import Path


def lookup_identity(database, uid):
    if not isinstance(uid, str) or not re.fullmatch(
        r"[a-f0-9]{64}", uid
    ):
        raise ValueError("INVALID_EVENT_UID")

    database = Path(database).resolve(strict=True)

    if database.stat().st_size > 16 * 1024**3:
        raise ValueError("DATABASE_SIZE_INVALID")

    with database.open("rb") as stream:
        header = stream.read(100)

    if (
        header[:16] != b"SQLite format 3\x00"
        or header[18:20] != b"\x01\x01"
        or any(
            Path(str(database) + suffix).exists()
            for suffix in ("-journal", "-wal", "-shm")
        )
    ):
        raise ValueError("DATABASE_FORMAT_OR_LOCK")

    connection = sqlite3.connect(
        database.as_uri() + "?mode=ro",
        uri=True,
        timeout=2
    )

    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        connection.execute("PRAGMA temp_store=MEMORY")

        deadline = time.monotonic() + 5

        connection.set_progress_handler(
            lambda: int(time.monotonic() > deadline),
            1000
        )

        schema = connection.execute(
            "SELECT type, sql FROM sqlite_master "
            "WHERE name='events'"
        ).fetchone()

        if (
            not schema
            or schema[0] != "table"
            or not schema[1]
            or schema[1].lstrip().upper().startswith(
                "CREATE VIRTUAL"
            )
        ):
            raise ValueError("EVENT_TABLE_INVALID")

        columns = {
            row[1]: row[2].upper()
            for row in connection.execute(
                "PRAGMA table_info(events)"
            )
        }

        required = {"event_uid", "agent_id"}

        if not required.issubset(columns):
            raise ValueError("EVENT_SCHEMA_INVALID")

        def authorize(action, table, column, db, source):
            if action == sqlite3.SQLITE_SELECT:
                return sqlite3.SQLITE_OK

            if (
                action == sqlite3.SQLITE_READ
                and table == "events"
                and column in required
            ):
                return sqlite3.SQLITE_OK

            return sqlite3.SQLITE_DENY

        connection.set_authorizer(authorize)

        rows = connection.execute(
            """
            SELECT event_uid, agent_id
            FROM events
            WHERE event_uid = ? COLLATE BINARY
            LIMIT 2
            """,
            (uid,)
        ).fetchall()

        if not rows:
            return {
                "status": "not_found",
                "events": []
            }

        if len(rows) != 1:
            return {
                "status": "conflict",
                "events": []
            }

        event_uid, agent_id = rows[0]

        if (
            event_uid != uid
            or not isinstance(agent_id, str)
            or not re.fullmatch(r"\d{3,12}", agent_id)
        ):
            raise ValueError("EVENT_IDENTITY_INVALID")

        if agent_id in ("000", "006"):
            return {
                "status": "protected",
                "events": []
            }

        return {
            "status": "matched",
            "events": [{
                "event_uid": event_uid,
                "agent_id": agent_id
            }]
        }

    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-uid", required=True)
    args = parser.parse_args()

    try:
        if not re.fullmatch(
            r"[a-f0-9]{64}", args.event_uid
        ):
            raise ValueError("INVALID_EVENT_UID")

        discovery = runpy.run_path(
            str(
                Path(__file__).with_name(
                    "query_overview_totals.py"
                )
            )
        )

        database = discovery["discover_database"]()

        result = lookup_identity(
            database, args.event_uid
        )

        print(json.dumps(result, separators=(",", ":")))

    except Exception:
        print(json.dumps({
            "status": "unavailable",
            "events": []
        }))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
