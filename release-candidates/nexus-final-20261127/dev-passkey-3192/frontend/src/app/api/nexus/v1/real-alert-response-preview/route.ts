import { requireHistoryAuth } from "@/lib/history-auth";

import { NextResponse } from "next/server";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const run = promisify(execFile);

function deny(reason: string) {
  return NextResponse.json({
    ok: false,
    reason,
    mode: "dev_journal_safety_only",
    production_approved: false,
    dispatch_allowed: false,
    dispatch_executed: false,
    automated_response_allowed: false
  }, {
    status: 503,
    headers: {"Cache-Control": "no-store"}
  });
}

export async function POST(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;

  const host = request.headers.get("host");

  if (
    !["127.0.0.1:3187", "127.0.0.1:13187"].includes(host || "") ||
    request.headers.get("origin") !== `http://${host}`
  ) {
    return deny("ORIGIN_DENIED");
  }

  try {
    const { stdout } = await run(
      "/usr/bin/python3",
      ["-I", "-B", "-c", `
import sqlite3
from contextlib import closing

uri = (
    "file:/home/saiuser/"
    "nexus007-transport-candidate-qFl2oS/"
    "runtime007/journal.sqlite3?mode=ro"
)

with closing(sqlite3.connect(uri, uri=True)) as db:
    db.execute("PRAGMA query_only=ON")
    pending = db.execute(
        "SELECT 1 FROM requests "
        "WHERE state='PENDING' LIMIT 1"
    ).fetchone()

    print("PENDING" if pending else "CLEAR")
`],
      {timeout: 5000, maxBuffer: 4096}
    );

    if (String(stdout).trim() === "PENDING") {
      return deny("RECOVERY_REVIEW_REQUIRED");
    }

    return deny("DEV_LIVE_DISPATCH_DISABLED");

  } catch {
    return deny("JOURNAL_UNAVAILABLE");
  }
}
