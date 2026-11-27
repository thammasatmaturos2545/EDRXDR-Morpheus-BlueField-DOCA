import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";
import { readFile, lstat } from "node:fs/promises";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const FILE = "/mnt/nexus-risk-work-20261121/endpoint-risk-prototype.json";
const HEADERS = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };

export async function GET(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;
  try {
    const info = await lstat(FILE);
    if (!info.isFile() || info.isSymbolicLink() || info.size > 2 * 1024 * 1024 ||
        (info.mode & 0o077) !== 0 || info.uid !== process.getuid?.()) throw new Error("Unsafe evidence file");
    const raw = await readFile(FILE, "utf8");
    if (Buffer.byteLength(raw) > 2 * 1024 * 1024) throw new Error("Evidence size");
    const data = JSON.parse(raw);
    if (data.policy_version !== "experimental-triage-v0-draft" || data.calibrated !== false ||
        data.production_approved !== false || data.coverage_verified !== false ||
        !Array.isArray(data.endpoints) || data.endpoints.length > 10000 ||
        typeof data.window_end !== "string" || !/(?:Z|[+-]\d{2}:\d{2})$/.test(data.window_end) ||
        !Number.isFinite(Date.parse(data.window_end))) throw new Error("Invalid prototype");
    const age = Date.now() - Date.parse(data.window_end);
    const stale = age < 0 || age > 15 * 60 * 1000;
    const seen = new Set<string>();
    const endpoints = data.endpoints.map((e: {
      agent_id: string;
      triage_index: number | null;
      risk_status: string;
      events: number;
      invalid_evidence: number;
    }) => {
      if (typeof e.agent_id !== "string" || !/^\d{3,}$/.test(e.agent_id) || e.agent_id === "000" || seen.has(e.agent_id) ||
          !["experimental", "insufficient_evidence", "unavailable"].includes(e.risk_status) ||
          !Number.isSafeInteger(e.events) || e.events < 0 ||
          !Number.isSafeInteger(e.invalid_evidence) || e.invalid_evidence < 0 ||
          (e.risk_status === "experimental" && (e.events < 1 || e.invalid_evidence !== 0 ||
            typeof e.triage_index !== "number" || !Number.isSafeInteger(e.triage_index) ||
            e.triage_index < 0 || e.triage_index > 100)) ||
          (e.risk_status !== "experimental" && e.triage_index !== null) ||
          (e.risk_status === "insufficient_evidence" && (e.events !== 0 || e.invalid_evidence !== 0)) ||
          (e.risk_status === "unavailable" && e.invalid_evidence < 1)) throw new Error("Invalid endpoint evidence");
      seen.add(e.agent_id);
      return { agent_id: e.agent_id, triage_index: stale ? null : e.triage_index,
        status: stale && e.risk_status === "experimental" ? "stale" : e.risk_status,
        evidence_count: e.events };
    });
    return NextResponse.json({policy_version:data.policy_version, experimental:true,
      calibrated:false, production_approved:false, coverage_verified:false,
      window_end:data.window_end, endpoints}, {headers:HEADERS});
  } catch {
    return NextResponse.json({error:"Prototype evidence unavailable"}, {status:503, headers:HEADERS});
  }
}
