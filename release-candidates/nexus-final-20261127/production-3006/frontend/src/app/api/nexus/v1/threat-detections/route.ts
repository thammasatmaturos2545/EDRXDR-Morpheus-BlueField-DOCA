import { execFile } from "node:child_process";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const run = promisify(execFile);
const headers = { "Cache-Control": "no-store" };
const allowed = new Set(["hours", "page", "search", "severity", "sort", "end"]);

export async function GET(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;
  const params = new URL(request.url).searchParams;
  const hours = params.get("hours") ?? "24";
  const page = params.get("page") ?? "1";
  const search = (params.get("search") ?? "").trim();
  const severity = params.get("severity") ?? "all";
  const sort = params.get("sort") ?? "newest";
  const end = params.get("end");
  if ([...params.keys()].some(key => !allowed.has(key) || params.getAll(key).length !== 1)
      || !["1", "24", "168"].includes(hours) || !/^[1-9]\d{0,6}$/.test(page) || Number(page) > 1000000
      || search.length > 128 || search.includes("\0") || !["all", "critical", "high", "medium", "low", "info", "unknown"].includes(severity)
      || !["newest", "oldest"].includes(sort) || (end !== null && (!/^[1-9]\d{0,10}$/.test(end) || Number(end) > Date.now() / 1000 + 2))) {
    return NextResponse.json({ error: "Invalid detection filters" }, { status: 400, headers });
  }
  try {
    const args = ["-I", "-B", resolve(process.cwd(), "server/query_threat_detections.py"),
      `--hours=${hours}`, `--page=${page}`, `--search=${search}`, `--severity=${severity}`, `--sort=${sort}`];
    if (end !== null) args.push(`--end=${end}`);
    const { stdout } = await run("/usr/bin/python3", args, { encoding: "utf8", timeout: 12000, maxBuffer: 256 * 1024 });
    const data = JSON.parse(stdout);
    if (data.schema !== "nexus-retained-detections-v1" || data.hours !== Number(hours) || data.page_size !== 25
        || !Array.isArray(data.events) || data.events.length > 25 || !Number.isSafeInteger(data.total) || data.total < 0
        || data.pages !== Math.max(1, Math.ceil(data.total / 25)) || data.page !== Math.min(Number(page), data.pages)
        || data.events.length !== Math.min(25, data.total - (data.page - 1) * 25) || typeof data.has_rule_levels !== "boolean"
        || !Number.isSafeInteger(data.end) || (end !== null && data.end !== Number(end))) {
      throw new Error("Invalid detection page");
    }
    return NextResponse.json(data, { headers });
  } catch {
    return NextResponse.json({ error: "Retained detections unavailable" }, { status: 503, headers });
  }
}
