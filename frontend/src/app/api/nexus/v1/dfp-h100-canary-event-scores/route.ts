import { createHash } from "node:crypto";
import { lstat, readFile } from "node:fs/promises";
import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const SOURCE =
  "/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step116-h100-canary-event-projection-v1/events.jsonl";
const SUMMARY =
  "/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step116-h100-canary-event-projection-v1/summary.json";

const EVIDENCE_SHA =
  "c507467fe3823d97b745ba912bf788400f3538d60178081fef3368edd9ef4917";
const MODEL_SHA =
  "b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e";
const CANARY_SHA =
  "013ebcdadc0c118e9dd6cc042a72745c236e1303ca02a32d61db5c55d144d149";

const HEX64 = /^[0-9a-f]{64}$/;
const headers = {
  "Cache-Control": "private, no-store, max-age=0",
  "X-Content-Type-Options": "nosniff"
};

function need(value: unknown): asserts value {
  if (!value) throw new Error("Invalid H100 evidence");
}

async function verifiedRead(path: string, max: number) {
  const stat = await lstat(path);
  need(stat.isFile() && !stat.isSymbolicLink());
  need(stat.size > 0 && stat.size <= max);
  const raw = await readFile(path);
  need(raw.length === stat.size);
  return raw;
}

async function getScores(ids: string[]) {
  const raw = await verifiedRead(SOURCE, 1024 * 1024);
  need(createHash("sha256").update(raw).digest("hex") === EVIDENCE_SHA);

  const summary = JSON.parse(
    (await verifiedRead(SUMMARY, 65536)).toString("utf8")
  ) as Record<string, unknown>;

  need(summary.schema === "step116-h100-canary-event-projection-v1");
  need(summary.status === "PRIVATE_GPU_EVENT_ASSOCIATION_VALIDATED");
  need(summary.event_scores_sha256 === EVIDENCE_SHA);
  need(summary.model_sha256 === MODEL_SHA);
  need(summary.source_canary_sha256 === CANARY_SHA);
  need(summary.scored_windows === 4);
  need(summary.event_associations === 11);

  const flags = [
    "source_coverage_accepted",
    "source_sync_completeness_validated",
    "eligibility_policy_approved",
    "detection_quality_accepted",
    "nexus_visible",
    "production_ready",
    "automated_response_allowed"
  ];

  for (const flag of [...flags, "ai_severity_calibrated"]) {
    need(summary[flag] === false);
  }

  const lines = raw.toString("utf8").trim().split(/\r?\n/);
  need(lines.length === 11);

  const byUid = new Map<string, Record<string, unknown>>();
  const windows = new Set<string>();

  for (const line of lines) {
    const row = JSON.parse(line) as Record<string, unknown>;

    need(row.schema_version === "dfp-step116-h100-canary-event-score-v1");
    need(typeof row.event_uid === "string" && HEX64.test(row.event_uid));
    need(!byUid.has(row.event_uid));
    need(typeof row.window_start_utc === "string");
    windows.add(row.window_start_utc);

    need(row.model_sha256 === MODEL_SHA);
    need(row.source_canary_sha256 === CANARY_SHA);
    need(row.gpu_backend === "native_morpheus_dfp");
    need(row.gpu_device === "NVIDIA H100");
    need(row.ai_status === "experimental_gpu_scored_uncalibrated");
    need(row.score_scope === "subject_5min_window");
    need(row.ai_severity === null);

    need(
      typeof row.raw_anomaly_score === "number" &&
      Number.isFinite(row.raw_anomaly_score) &&
      row.raw_anomaly_score >= 0
    );

    for (const flag of flags) {
      need(row[flag] === false);
    }

    byUid.set(row.event_uid, row);
  }

  need(byUid.size === 11 && windows.size === 4);

  return {
    source: "nvidia_morpheus_dfp_h100_canary",
    experimental: true,
    calibrated: false,
    source_gates_approved: false,
    scores: ids.flatMap(event_uid => {
      const row = byUid.get(event_uid);
      if (!row) return [];

      return [{
        event_uid,
        raw_anomaly_score: row.raw_anomaly_score,
        score_scope: "subject_5min_window",
        ai_status: "experimental_gpu_scored_uncalibrated",
        ai_severity: null,
        gpu_backend: "native_morpheus_dfp",
        model_sha256: MODEL_SHA,
        source_coverage_accepted: false,
        source_sync_completeness_validated: false,
        eligibility_policy_approved: false
      }];
    })
  };
}

export async function POST(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;

  if (
    process.env.NODE_ENV !== "development" ||
    process.env.NEXUS_DFP_H100_CANARY_ENABLED !== "1" ||
    new URL(request.url).port !== "3187"
  ) {
    return NextResponse.json(
      { error: "H100 preview disabled" },
      { status: 404, headers }
    );
  }

  const origin = request.headers.get("origin");
  if (origin && origin !== new URL(request.url).origin) {
    return NextResponse.json(
      { error: "Invalid origin" },
      { status: 403, headers }
    );
  }

  let ids: string[];

  try {
    const body = await request.text();
    if (body.length > 8000) throw new Error("Request too large");

    const input: unknown = JSON.parse(body);
    need(input !== null && typeof input === "object" && !Array.isArray(input));

    const value = (input as Record<string, unknown>).event_uids;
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
    return NextResponse.json(await getScores(ids), { headers });
  } catch {
    return NextResponse.json(
      { error: "H100 evidence unavailable" },
      { status: 503, headers }
    );
  }
}
