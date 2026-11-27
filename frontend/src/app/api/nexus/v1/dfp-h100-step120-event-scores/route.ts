import { createHash } from "node:crypto";
import { lstat, readFile } from "node:fs/promises";
import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const SOURCE =
  "/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step120-gpu-check-3ubdghdf/results/window-scores.jsonl";

const EXPECTED_SHA =
  "e66cac28d17eeed2e92f083887bbd1fe9d803aa33e12da428d5a3b368d19a9b3";

const MODEL_SHA =
  "b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e";

const CANDIDATE_SHA =
  "07b8d61ca3a20263069fa94624849c57d2a0a6a495a866e5d9681c949d8487b1";

const HEX64 = /^[0-9a-f]{64}$/;

const headers = {
  "Cache-Control": "private, no-store, max-age=0",
  "X-Content-Type-Options": "nosniff"
};

function need(ok: unknown): asserts ok {
  if (!ok) throw new Error("Invalid Step120 H100 evidence");
}

async function getScores(ids: string[]) {
  const stat = await lstat(SOURCE);
  need(stat.isFile() && !stat.isSymbolicLink());
  need(stat.size > 0 && stat.size <= 131072);

  const raw = await readFile(SOURCE);
  need(raw.length === stat.size);
  need(
    createHash("sha256").update(raw).digest("hex") ===
    EXPECTED_SHA
  );

  const rows = raw.toString("utf8").trim().split(/\r?\n/);
  need(rows.length === 1);

  const windows = new Set<string>();
  const byUid = new Map<string, number>();

  for (const line of rows) {
    const row = JSON.parse(line) as Record<string, unknown>;

    need(
      row.schema_version ===
      "step120-experimental-gpu-snapshot-v1"
    );
    need(row.model_sha256 === MODEL_SHA);
    need(row.window_revision === 5);
    need(row.window_closure_approved === false);
    need(row.detection_quality_accepted === false);
    need(row.ai_severity_calibrated === false);
    need(row.gpu_backend === "native_morpheus_dfp");
    need(row.model_inference_executed === true);
    need(row.score_scope === "subject_5min_window");
    need(row.ai_status === "experimental_gpu_scored_uncalibrated");
    need(row.ai_severity === null);

    for (const flag of [
      "source_coverage_accepted",
      "source_sync_completeness_validated",
      "eligibility_policy_approved",
      "production_ready",
      "automated_response_allowed"
    ]) {
      need(row[flag] === false);
    }

    need(typeof row.window_start_utc === "string");
    need(!windows.has(row.window_start_utc));
    windows.add(row.window_start_utc);

    const score = row.raw_anomaly_score;
    need(
      typeof score === "number" &&
      Number.isFinite(score) &&
      score >= 0
    );

    const members = row.membership_refs;
    need(Array.isArray(members) && members.length > 0);

    for (const uid of members) {
      need(typeof uid === "string" && HEX64.test(uid));
      need(!byUid.has(uid));
      byUid.set(uid, score);
    }
  }

  need(windows.size === 1);
  need(byUid.size === 5);

  return {
    source: "nvidia_morpheus_dfp_h100_step120_snapshot",
    experimental: true,
    calibrated: false,
    source_gates_approved: false,
    snapshot_only: true,
    scored_windows: 1,
    event_associations: 5,
    scores: ids.flatMap(event_uid => {
      const score = byUid.get(event_uid);
      if (score === undefined) return [];

      return [{
        event_uid,
        raw_anomaly_score: score,
        score_scope: "subject_5min_window",
        ai_status: "experimental_gpu_scored_uncalibrated",
        ai_severity: null,
        gpu_backend: "native_morpheus_dfp",
        model_sha256: MODEL_SHA,
        candidate_sha256: CANDIDATE_SHA,
        window_start_utc: [...windows][0],
        window_revision: 5,
        window_closure_approved: false,
        ai_risk_level: null,
        assessment_status: "calibration_pending",
        source_coverage_accepted: false,
        source_sync_completeness_validated: false,
        eligibility_policy_approved: false,
        score_origin: "step120_snapshot"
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
      { error: "H100 snapshot disabled" },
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
