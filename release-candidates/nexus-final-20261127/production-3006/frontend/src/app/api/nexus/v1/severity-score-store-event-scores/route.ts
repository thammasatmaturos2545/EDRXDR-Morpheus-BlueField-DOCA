
import { execFile } from "node:child_process";
import { promisify } from "node:util";
const execute = promisify(execFile);
import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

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
    process.env.NODE_ENV !== "production" ||
    process.env.NEXUS_SEVERITY_STORE_ENABLED !== "1"
  ) {
    return NextResponse.json({error: "Disabled"}, {status: 404, headers});
  }

  let allowed: Set<string>;
  try {
    const entries = (process.env.NEXUS_SEVERITY_ALLOWED_ORIGINS ?? "")
      .split(",").map(value => value.trim()).filter(Boolean);
    need(entries.length >= 1 && entries.length <= 6);
    allowed = new Set(entries.map(value => {
      const parsed = new URL(value);
      need(parsed.protocol === "http:");
      need(["localhost", "127.0.0.1"].includes(parsed.hostname));
      need(["3192", "3195", "3196", "3006", "13006"].includes(parsed.port));
      need(parsed.origin === value);
      return value;
    }));
  } catch {
    return NextResponse.json(
      {error: "Invalid severity origin configuration"}, {status: 503, headers}
    );
  }

  // Validate the externally presented Host against the explicit allowlist.
  // Do not require it to equal a framework-normalized internal hostname.
  let presentedOrigin: string;
  try {
    const host = request.headers.get("host");
    need(typeof host === "string");
    need(/^(localhost|127\.0\.0\.1):(3192|3195|3196|3006|13006)$/.test(host));
    presentedOrigin = "http://" + host;
    need(allowed.has(presentedOrigin));
    need(allowed.has(url.origin));
  } catch {
    return NextResponse.json({error: "Invalid host"}, {status: 403, headers});
  }

  const origin = request.headers.get("origin");
  if (
    (origin !== null && origin !== presentedOrigin) ||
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
    const { stdout } = await execute("/usr/bin/python3", [
      "-I", "-B", "/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/severity-dynamic-store-0u1b2w8d/read_scores.py", JSON.stringify(ids)
    ], {timeout: 5000, maxBuffer: 1048576});
    const data = JSON.parse(stdout);
    need(data.source === "verified_severity_score_store");
    need(data.processing_mode === "mixed_verified_checks");
    need(data.production_ready === false && data.automated_response_allowed === false);
    need(Array.isArray(data.scores) && data.scores.length <= ids.length);
    need(Array.isArray(data.statuses) && data.statuses.length === ids.length);
    const seen = new Set<string>();
    for (const row of data.scores) {
      need(ids.includes(row.event_uid) && !seen.has(row.event_uid));
      seen.add(row.event_uid);
      need(row.model_name === MODEL);
      need(["isolated_historical_check", "new_event_shadow"].includes(row.score_origin));
      need(typeof row.high_severity_score === "number");
      need(Number.isFinite(row.high_severity_score));
      need(row.high_severity_score >= 0 && row.high_severity_score <= 1);
      need(row.predicted_label === (
        row.high_severity_score >= 0.5 ? "high_severity" : "low_severity"
      ));
    }
    return NextResponse.json(data, {headers});
  } catch {
    return NextResponse.json(
      {error: "Verified score store unavailable"}, {status: 503, headers}
    );
  }
}
