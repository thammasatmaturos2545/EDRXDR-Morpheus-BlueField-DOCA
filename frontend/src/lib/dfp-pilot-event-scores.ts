import { createHash } from "node:crypto";
import { lstat, readFile } from "node:fs/promises";

const SOURCE =
  "/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step115-experimental-event-scores-v1.jsonl";

const EXPECTED_SHA =
  "d744891a11584aab79e9e8bb8db0814d279a133e4277023162e24e5963c575e9";

const MODEL_SHA =
  "b402e67fd2ad85fd2e7f58082f10d423c77e548e4bec116a15091adf98e4fd1a";

const HEX64 = /^[0-9a-f]{64}$/;

function need(ok: unknown): asserts ok {
  if (!ok) throw new Error("Invalid experimental DFP evidence");
}

export async function readDfpPilotEventScores(ids: string[]) {
  need(ids.length >= 1 && ids.length <= 100);
  need(ids.every(id => HEX64.test(id)));
  need(new Set(ids).size === ids.length);

  const stat = await lstat(SOURCE);
  need(stat.isFile() && !stat.isSymbolicLink());
  need(stat.size > 0 && stat.size <= 8 * 1024 * 1024);

  const raw = await readFile(SOURCE);
  need(raw.length === stat.size);

  const digest = createHash("sha256").update(raw).digest("hex");
  need(digest === EXPECTED_SHA);

  const lines = raw.toString("utf8")
    .split(/\r?\n/)
    .filter(line => line.trim().length > 0);

  need(lines.length === 1100);

  const requested = new Set(ids);
  const seen = new Set<string>();
  const windows = new Set<string>();

  const scores: {
    event_uid: string;
    raw_anomaly_score: number;
    ai_status: string;
    ai_severity: null;
    score_scope: string;
    model_sha256: string;
  }[] = [];

  for (const line of lines) {
    const parsed: unknown = JSON.parse(line);
    need(parsed !== null &&
      typeof parsed === "object" &&
      !Array.isArray(parsed));

    const r = parsed as Record<string, unknown>;

    need(r.schema_version ===
      "dfp-step115-experimental-event-score-v1");
    need(typeof r.event_uid === "string" &&
      HEX64.test(r.event_uid));
    need(!seen.has(r.event_uid));

    need(r.model_sha256 === MODEL_SHA);
    need(r.ai_status === "experimental_scored_uncalibrated");
    need(r.score_scope === "subject_5min_window");
    need(r.evaluation_partition === "test");
    need(r.ai_severity === null);

    need(r.source_coverage_accepted === false);
    need(r.detection_quality_accepted === false);
    need(r.production_ready === false);
    need(r.automated_response_allowed === false);

    need(typeof r.window_start_utc === "string");

    need(typeof r.raw_anomaly_score === "number" &&
      Number.isFinite(r.raw_anomaly_score) &&
      r.raw_anomaly_score >= 0);

    seen.add(r.event_uid);
    windows.add(r.window_start_utc);

    if (requested.has(r.event_uid)) {
      scores.push({
        event_uid: r.event_uid,
        raw_anomaly_score: r.raw_anomaly_score as number,
        ai_status: "experimental_scored_uncalibrated",
        ai_severity: null,
        score_scope: "subject_5min_window",
        model_sha256: MODEL_SHA
      });
    }
  }

  need(seen.size === 1100);
  need(windows.size === 271);

  return {
    source: "dfp_cpu_pilot_test_only",
    experimental: true,
    calibrated: false,
    scores
  };
}
