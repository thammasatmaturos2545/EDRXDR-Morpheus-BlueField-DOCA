import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { resolve } from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const run = promisify(execFile);
// The same small contract runs on both server and browser; no browser-specific imports.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const { validate } = require("../../../../../../public/nexus/overview-retained-contract.js") as {
  validate: (value: unknown, hours: number) => unknown
};

export async function GET(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;
  const params = new URL(request.url).searchParams;
  const hours = params.get("hours") ?? "24";
  if ([...params.keys()].some(key => key !== "hours" || params.getAll(key).length !== 1) || !["1", "24", "168"].includes(hours)) {
    return NextResponse.json({ error: "Invalid overview range" }, { status: 400, headers: { "Cache-Control": "no-store" } });
  }
  try {
    const { stdout } = await run("/usr/bin/python3", ["-I", "-B", resolve(process.cwd(), "server/query_overview_totals.py"), "--hours", hours], {
      encoding: "utf8", timeout: 12000, maxBuffer: 64 * 1024,
    });
    const data = validate(JSON.parse(stdout), Number(hours));
    return NextResponse.json(data, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ error: "Retained history totals unavailable" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
