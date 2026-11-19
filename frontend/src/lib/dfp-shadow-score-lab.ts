import { createHash } from "node:crypto";
import { lstat, readFile } from "node:fs/promises";

const SOURCE =
  "/home/saiuser/edrxdr-dfp-shadow-dev-v1/event-ai-shadow.jsonl";

const EXPECTED_SHA256 =
  "0d9dbb960e6c77512b38d55926071132612cb5f041694d041081cee6ec5fb588";

const SEMANTICS =
  "mean_squared_reconstruction_error_transformed_numeric_features";

const FIELDS = [
  "ai_model", "ai_score", "ai_severity", "ai_status",
  "automated_response_allowed", "event_ref", "historical_only",
  "independent_quality_accepted", "model_sha256",
  "production_ready", "schema", "score_scope",
  "score_semantics", "window_ref"
].sort().join("|");

type Query = {
  page: number;
  filter: "all" | "above1" | "atmost1";
};

type Row = {
  eventRef: string;
  windowRef: string;
  modelSha256: string;
  score: number;
};

function need(ok: unknown): asserts ok {
  if (!ok) throw new Error("Invalid DFP shadow evidence");
}

function hex64(v: unknown): v is string {
  return typeof v === "string" &&
    /^[0-9a-f]{64}$/.test(v);
}

export function parseDfpShadowQuery(url: string): Query {
  const params = new URL(url).searchParams;

  for (const key of params.keys()) {
    need(
      ["page", "filter"].includes(key) &&
      params.getAll(key).length === 1
    );
  }

  const pageText = params.get("page") ?? "1";
  const filter = params.get("filter") ?? "all";

  need(/^[1-9][0-9]?$/.test(pageText));
  const page = Number(pageText);

  need(page <= 11);
  need(
    filter === "all" ||
    filter === "above1" ||
    filter === "atmost1"
  );

  return { page, filter };
}

export async function readDfpShadowScores(query: Query) {
  const stat = await lstat(SOURCE);

  need(
    stat.isFile() &&
    !stat.isSymbolicLink() &&
    stat.size > 0 &&
    stat.size <= 1024 * 1024
  );

  const raw = await readFile(SOURCE);

  need(raw.length === stat.size);

  const sha256 = createHash("sha256")
    .update(raw)
    .digest("hex");

  need(sha256 === EXPECTED_SHA256);

  const lines = raw.toString("utf8")
    .split(/\r?\n/)
    .filter(line => line.trim().length > 0);

  need(lines.length === 219);

  const rows: Row[] = [];
  const eventIds = new Set<string>();
  const windowIds = new Set<string>();

  for (const line of lines) {
    const value: unknown = JSON.parse(line);

    need(
      value !== null &&
      typeof value === "object" &&
      !Array.isArray(value)
    );

    const v = value as Record<string, unknown>;

    need(Object.keys(v).sort().join("|") === FIELDS);
    need(v.schema === "nexus-ai-event-context-shadow-v1");
    need(v.ai_model === "dfp_cpu_autoencoder");

    need(
      v.ai_status === "historical_window_scored_uncalibrated"
    );

    need(v.score_scope === "subject_5min_window");
    need(v.score_semantics === SEMANTICS);
    need(v.ai_severity === null);
    need(v.historical_only === true);
    need(v.production_ready === false);
    need(v.independent_quality_accepted === false);
    need(v.automated_response_allowed === false);

    need(hex64(v.event_ref));
    need(hex64(v.window_ref));
    need(hex64(v.model_sha256));

    need(
      typeof v.ai_score === "number" &&
      Number.isFinite(v.ai_score) &&
      v.ai_score >= 0
    );

    need(!eventIds.has(v.event_ref));

    eventIds.add(v.event_ref);
    windowIds.add(v.window_ref);

    rows.push({
      eventRef: v.event_ref,
      windowRef: v.window_ref,
      modelSha256: v.model_sha256,
      score: v.ai_score
    });
  }

  need(eventIds.size === 219);
  need(windowIds.size === 62);

  const aboveOne = rows.filter(r => r.score > 1).length;
  need(aboveOne === 6);

  // Stable display identifiers; never return raw event refs.
  const windowMap = new Map(
    [...windowIds].sort().map((id, i) => [
      id, `W-${String(i + 1).padStart(3, "0")}`
    ])
  );

  const sorted = [...rows].sort(
    (a, b) =>
      b.score - a.score ||
      a.eventRef.localeCompare(b.eventRef)
  );

  const display = sorted.map((r, i) => ({
    event_id: `H-${String(i + 1).padStart(4, "0")}`,
    window_id: windowMap.get(r.windowRef),
    ai_model: "dfp_cpu_autoencoder",
    model_sha256: r.modelSha256,
    ai_score: r.score,
    ai_status: "historical_window_scored_uncalibrated",
    ai_severity: null,
    score_scope: "subject_5min_window"
  }));

  const filtered = display.filter(r => {
    if (query.filter === "above1") return r.ai_score > 1;
    if (query.filter === "atmost1") return r.ai_score <= 1;
    return true;
  });

  const pageSize = 20;
  const offset = (query.page - 1) * pageSize;

  return {
    schema_version: "nexus-dfp-shadow-score-lab-v1",
    source: "verified_historical_cpu_evidence",
    source_sha256: EXPECTED_SHA256,
    score_semantics: SEMANTICS,
    score_calibrated: false,
    historical_only: true,
    independent_quality_accepted: false,
    production_ready: false,
    automated_response_allowed: false,
    summary: {
      total_events: rows.length,
      total_windows: windowIds.size,
      raw_score_above_one: aboveOne,
      min_score: Math.min(...rows.map(r => r.score)),
      max_score: Math.max(...rows.map(r => r.score))
    },
    page: query.page,
    page_size: pageSize,
    filter: query.filter,
    total_filtered: filtered.length,
    rows: filtered.slice(offset, offset + pageSize)
  };
}
