
import { readFile, lstat, realpath } from "node:fs/promises";
import { createHash } from "node:crypto";
import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const FILE = "/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/severity-incremental-4p8dfaez/catalog-private.json";
const PIN = "1fa206196c85b31b490b9f2e41548cd5dca753600b3e3bba188dfaaf7cf9adbc";
const MODEL = "wazuh-severity-context-v2-balanced-20261008T190719Z-1398863";
const headers = {
  "Cache-Control": "private, no-store, max-age=0",
  "X-Content-Type-Options": "nosniff",
};
function need(ok: unknown): asserts ok {
  if (!ok) throw new Error("Invalid historical score evidence");
}

export async function POST(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;

  const url = new URL(request.url);
  if (
    process.env.NODE_ENV !== "development" ||
    process.env.NEXUS_DFP_H100_CANARY_ENABLED !== "1" ||
    url.port !== "3187" ||
    !["localhost", "127.0.0.1"].includes(url.hostname)
  ) {
    return NextResponse.json({error: "Disabled"}, {status: 404, headers});
  }
  const origin = request.headers.get("origin");
  if (
    (origin && origin !== url.origin) ||
    request.headers.get("sec-fetch-site") === "cross-site"
  ) {
    return NextResponse.json({error: "Invalid origin"}, {status: 403, headers});
  }

  let ids: string[];
  try {
    const declared = request.headers.get("content-length");
    if (declared !== null) need(Number(declared) <= 8000);
    const text = await request.text();
    need(Buffer.byteLength(text, "utf8") <= 8000);
    const body = JSON.parse(text);
    need(body && typeof body === "object" && !Array.isArray(body));
    need(Array.isArray(body.event_uids));
    const values: unknown[] = body.event_uids;
    need(values.length >= 1 && values.length <= 100);
    need(values.every(v => typeof v === "string" && /^[0-9a-f]{64}$/.test(v)));
    need(new Set(values).size === values.length);
    ids = values as string[];
  } catch {
    return NextResponse.json({error: "Invalid request"}, {status: 400, headers});
  }

  try {
    need(await realpath(FILE) === FILE);
    const info = await lstat(FILE);
    need(info.isFile() && !info.isSymbolicLink());
    need(info.size <= 1048576 && (info.mode & 0o077) === 0);
    need(typeof process.getuid === "function" && info.uid === process.getuid());
    const raw = await readFile(FILE);
    need(createHash("sha256").update(raw).digest("hex") === PIN);
    const data = JSON.parse(raw.toString("utf8"));
    need(data.source === "verified_isolated_severity_check");
    need(data.processing_mode === "isolated_historical_check");
    need(data.production_ready === false);
    need(data.automated_response_allowed === false);
    need(Array.isArray(data.scores) && data.scores.length <= 100);
    const seen = new Set<string>();
    for (const row of data.scores) {
      need(typeof row.event_uid === "string" && /^[0-9a-f]{64}$/.test(row.event_uid));
      need(!seen.has(row.event_uid));
      seen.add(row.event_uid);
      need(row.model_name === MODEL);
      need(row.score_origin === "isolated_historical_check");
      need(typeof row.high_severity_score === "number");
      need(Number.isFinite(row.high_severity_score));
      need(row.high_severity_score >= 0 && row.high_severity_score <= 1);
      need(row.threshold === 0.5);
      need(row.predicted_label === (
        row.high_severity_score >= 0.5 ? "high_severity" : "low_severity"
      ));
    }
    return NextResponse.json({
      source: data.source,
      processing_mode: data.processing_mode,
      production_ready: false,
      automated_response_allowed: false,
      scores: data.scores.filter(
        (row: {event_uid: string}) => ids.includes(row.event_uid)
      ).map((row: {
        event_uid: string;
        high_severity_score: number;
        predicted_label: string;
        model_name: string;
        scored_at_utc: string;
        score_origin: string;
      }) => ({
        event_uid: row.event_uid,
        high_severity_score: row.high_severity_score,
        predicted_label: row.predicted_label,
        model_name: row.model_name,
        scored_at_utc: row.scored_at_utc,
        score_origin: row.score_origin,
      })),
    }, {headers});
  } catch {
    return NextResponse.json(
      {error: "Historical evidence unavailable"}, {status: 503, headers}
    );
  }
}
