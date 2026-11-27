import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const execute = promisify(execFile);
const HEX64 = /^[0-9a-f]{64}$/;
const headers = {
  "Cache-Control": "private, no-store, max-age=0",
  "X-Content-Type-Options": "nosniff"
};

function need(ok: unknown): asserts ok {
  if (!ok) throw new Error("Invalid STEP120 store request");
}

async function getScores(ids: string[]) {
  const { stdout } = await execute(
    "/usr/bin/python3",
    [
      "-I", "-B",
      "/home/saiuser/nexus-dfp-rc-llagp4j7/dfp/step120_read_store.py",
      JSON.stringify(ids)
    ],
    { timeout: 5000, maxBuffer: 1048576 }
  );
  const data = JSON.parse(stdout);
  need(data.source === "step120_dynamic_store");
  need(data.experimental === true && data.calibrated === false);
  need(data.source_gates_approved === false);
  need(data.snapshot_only === true);
  need(data.continuous_scoring_implemented === false);
  need(Array.isArray(data.scores) && data.scores.length <= ids.length);
  need(Array.isArray(data.statuses) && data.statuses.length === ids.length);
  const seen = new Set<string>();
  for (const score of data.scores) {
    need(ids.includes(score.event_uid) && !seen.has(score.event_uid));
    seen.add(score.event_uid);
    need(typeof score.raw_anomaly_score === "number");
    need(Number.isFinite(score.raw_anomaly_score) && score.raw_anomaly_score >= 0);
    need(score.model_sha256 ===
      "b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e");
    need(score.score_origin === "step120_store");
    need(score.ai_severity === null && score.ai_risk_level === null);
  }
  return data;
}

export async function POST(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;

  if (
    process.env.NODE_ENV !== "production" ||
    process.env.NEXUS_DFP_STORE_ENABLED !== "1"
  ) {
    return NextResponse.json(
      { error: "Experimental DFP evidence disabled" },
      { status: 404, headers }
    );
  }

  const allowedOrigins = (
    process.env.NEXUS_DFP_STORE_ALLOWED_ORIGINS ?? ""
  ).split(",").map(value => value.trim()).filter(Boolean);

  const validConfiguration =
    allowedOrigins.length > 0 &&
    allowedOrigins.length <= 6 &&
    allowedOrigins.every(value => {
      try {
        const url = new URL(value);
        return url.origin === value &&
          url.protocol === "http:" &&
          ["localhost", "127.0.0.1"].includes(url.hostname) &&
          ["3192", "3195", "3196", "3006", "13006"].includes(url.port);
      } catch {
        return false;
      }
    });

  if (!validConfiguration) {
    return NextResponse.json(
      { error: "DFP origin configuration unavailable" },
      { status: 503, headers }
    );
  }

  const host = request.headers.get("host");
  const hostAllowed = allowedOrigins.some(
    value => new URL(value).host === host
  );
  const origin = request.headers.get("origin");

  if (
    !hostAllowed ||
    request.headers.get("sec-fetch-site") === "cross-site" ||
    (origin !== null && (
      !allowedOrigins.includes(origin) ||
      new URL(origin).host !== host
    ))
  ) {
    return NextResponse.json(
      { error: "Invalid origin or host" },
      { status: 403, headers }
    );
  }

  let ids: string[];

  try {
    const body = await request.text();
    need(body.length <= 8000);

    const input: unknown = JSON.parse(body);
    need(
      input !== null &&
      typeof input === "object" &&
      !Array.isArray(input)
    );

    const value =
      (input as Record<string, unknown>).event_uids;

    need(Array.isArray(value));
    need(value.length >= 1 && value.length <= 100);
    need(value.every(
      id => typeof id === "string" && HEX64.test(id)
    ));
    need(new Set(value).size === value.length);

    ids = value as string[];
  } catch {
    return NextResponse.json(
      { error: "Invalid request" },
      { status: 400, headers }
    );
  }

  try {
    return NextResponse.json(
      await getScores(ids),
      { headers }
    );
  } catch {
    return NextResponse.json(
      { error: "H100 snapshot evidence unavailable" },
      { status: 503, headers }
    );
  }
}
