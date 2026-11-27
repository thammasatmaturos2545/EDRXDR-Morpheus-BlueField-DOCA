import { execFile } from "node:child_process";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const run = promisify(execFile);
const headers = { "Cache-Control": "no-store" };
const allowed = new Set(["hours", "page", "view", "technique", "search", "end"]);
const identity = /^T\d{4}(?:\.\d{3})?$/;
const count = (value: unknown): value is number => Number.isSafeInteger(value) && Number(value) >= 0;

export async function GET(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;
  const params = new URL(request.url).searchParams;
  const hours = params.get("hours") ?? "24";
  const page = params.get("page") ?? "1";
  const view = params.get("view") ?? "techniques";
  const technique = params.get("technique") ?? "";
  const search = (params.get("search") ?? "").trim();
  const end = params.get("end");
  if ([...params.keys()].some(key => !allowed.has(key) || params.getAll(key).length !== 1)
      || !["1", "24", "168"].includes(hours) || !/^[1-9]\d{0,6}$/.test(page) || Number(page) > 1000000
      || !["techniques", "events"].includes(view) || (technique !== "" && !identity.test(technique))
      || (view === "techniques" && technique !== "") || search.length > 128 || search.includes("\0")
      || (end !== null && (!/^[1-9]\d{0,10}$/.test(end) || Number(end) > Date.now()/1000+2))) {
    return NextResponse.json({ error: "Invalid ATT&CK filters" }, { status: 400, headers });
  }
  try {
    const args = ["-I", "-B", resolve(process.cwd(), "server/query_attack_activity.py"),
      `--hours=${hours}`, `--page=${page}`, `--view=${view}`, `--technique=${technique}`, `--search=${search}`];
    if (end !== null) args.push(`--end=${end}`);
    const { stdout } = await run("/usr/bin/python3", args, { encoding: "utf8", timeout: 13000, maxBuffer: 512*1024 });
    const data = JSON.parse(stdout);
    const summary = data.summary;
    if (data.schema !== "nexus-retained-attack-v1" || data.hours !== Number(hours) || data.page_size !== 25
        || data.view !== view || data.technique !== technique || data.search !== search || !count(data.total)
        || data.pages !== Math.max(1, Math.ceil(data.total/25)) || data.page !== Math.min(Number(page), data.pages)
        || !Number.isSafeInteger(data.end) || data.end <= 0 || (end !== null && data.end !== Number(end))
        || !Array.isArray(data.rows) || data.rows.length !== Math.min(25, data.total-(data.page-1)*25)
        || !summary || ![summary.total_events, summary.mapped_events, summary.unmapped_events,
          summary.unavailable_metadata_events, summary.mapping_warning_events, summary.techniques,
          summary.technique_event_associations].every(count)
        || summary.total_events !== summary.mapped_events+summary.unmapped_events+summary.unavailable_metadata_events
        || summary.mapping_warning_events > summary.total_events || summary.technique_event_associations < summary.mapped_events
        || data.sampled !== false || data.live !== false || data.original_payload_returned !== false || data.ai_score !== null
        || data.source !== "wazuh-history-sqlite" || !Array.isArray(data.tactics) || data.tactics.length > 1000
        || !data.tactics.every((row: {name?: unknown; events?: unknown}) => typeof row.name === "string" && row.name.length <= 160 && count(row.events) && row.events <= summary.mapped_events)
        || !data.rows.every((row: {id?: unknown; events?: unknown; name?: unknown; technique_ids?: unknown; tactics?: unknown}) => view === "techniques"
          ? typeof row.id === "string" && identity.test(row.id) && count(row.events) && row.events > 0 && row.events <= summary.mapped_events && (row.name === null || typeof row.name === "string")
          : Array.isArray(row.technique_ids) && row.technique_ids.length > 0 && row.technique_ids.length <= 64 && row.technique_ids.every(id => typeof id === "string" && identity.test(id)) && Array.isArray(row.tactics))) {
      throw new Error("Invalid ATT&CK result");
    }
    return NextResponse.json(data, { headers });
  } catch {
    return NextResponse.json({ error: "Retained ATT&CK activity unavailable" }, { status: 503, headers });
  }
}
