"""Deterministic concurrent duplicate-delivery test.
Synthetic records and keys only. No live journal access.
"""

import multiprocessing
import os
import queue
import sqlite3
import tempfile
import unittest

from pathlib import Path

from encrypted_cursor_vault_v2 import EncryptedCursorVault
from key_provider import KeyProvider


SOURCE = "a" * 64
KEY_ID = ("legacy", 1)
CURSOR = "synthetic-concurrent-cursor"

RECORDS = [{
    "cursor": CURSOR,
    "payload": {"event": "synthetic", "n": 1},
    "evidence": {"source": "synthetic", "n": 1},
}]


def make_provider():
    return KeyProvider(
        {KEY_ID: bytes(range(32))},
        KEY_ID,
    )


class BarrierConnection:
    def __init__(self, connection, barrier):
        self.connection = connection
        self.barrier = barrier

    def execute(self, sql, parameters=()):
        if " ".join(sql.upper().split()) == "BEGIN IMMEDIATE":
            # Both workers arrive before either requests the write lock.
            # A lookup before BEGIN would see an empty batch table in both.
            self.barrier.wait(timeout=20)
        return self.connection.execute(sql, parameters)

    def __getattr__(self, name):
        return getattr(self.connection, name)


def worker(db_path, barrier, init_lock, output):
    vault = None

    try:
        # Serialize initialization, not batch delivery.
        with init_lock:
            vault = EncryptedCursorVault(
                Path(db_path),
                SOURCE,
                make_provider(),
                KEY_ID,
            )

        vault.db = BarrierConnection(vault.db, barrier)

        result = vault.commit_batch(RECORDS)

        output.put({
            "status": "ok",
            "duplicate": result["duplicate"],
            "batch_ref": result["batch_ref"],
        })

    except Exception as exc:
        output.put({
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        })

    finally:
        if vault is not None:
            try:
                vault.close()
            except sqlite3.Error:
                pass


class ConcurrentDeliveryTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.parent = Path(self.tmp.name)
        os.chmod(self.parent, 0o700)

        self.db = self.parent / "vault.sqlite"

        # Initialize schema before starting workers.
        vault = EncryptedCursorVault(
            self.db,
            SOURCE,
            make_provider(),
            KEY_ID,
        )
        vault.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_concurrent_identical_delivery_is_idempotent(self):

        ctx = multiprocessing.get_context("spawn")

        barrier = ctx.Barrier(2)
        init_lock = ctx.Lock()
        output = ctx.Queue()

        processes = [
            ctx.Process(
                target=worker,
                args=(
                    str(self.db),
                    barrier,
                    init_lock,
                    output,
                ),
            )
            for _ in range(2)
        ]

        for process in processes:
            process.start()

        for process in processes:
            process.join(timeout=30)

        alive = [
            process for process in processes
            if process.is_alive()
        ]

        for process in alive:
            process.terminate()
            process.join(timeout=5)

        self.assertEqual(
            len(alive), 0,
            "WORKER_TIMEOUT",
        )

        results = []

        for _ in processes:
            try:
                results.append(output.get(timeout=5))
            except queue.Empty:
                results.append({"status": "missing_result"})

        output.close()
        output.join_thread()

        for process in processes:
            self.assertEqual(
                process.exitcode, 0,
                f"WORKER_EXIT={process.exitcode}",
            )

        # Verify durable database state after both workers finish.
        verify = EncryptedCursorVault(
            self.db,
            SOURCE,
            make_provider(),
            KEY_ID,
        )

        try:
            counts = {
                table: verify.db.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
                for table in (
                    "events",
                    "evidence",
                    "batches",
                    "private_cursors",
                    "cursor_key_metadata",
                )
            }

            cursor = verify.resume_cursor()

        finally:
            verify.close()

        print("PROCESS_RESULTS:", results)
        print("DATABASE_COUNTS:", counts)
        print("RECOVERED_CURSOR:", cursor)

        self.assertEqual(counts["events"], 1)
        self.assertEqual(counts["evidence"], 1)
        self.assertEqual(counts["batches"], 1)
        self.assertEqual(counts["private_cursors"], 1)
        self.assertEqual(counts["cursor_key_metadata"], 1)

        self.assertEqual(cursor, CURSOR)

        statuses = sorted(
            item.get("status") for item in results
        )

        self.assertEqual(
            statuses,
            ["ok", "ok"],
            f"CONCURRENT_DELIVERY_FAILURE: {results}",
        )

        duplicates = sorted(
            item["duplicate"] for item in results
        )

        self.assertEqual(duplicates, [False, True])
        self.assertEqual(results[0]["batch_ref"], results[1]["batch_ref"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
