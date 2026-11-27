import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";
import { readDfpDiagnostic } from "@/lib/dfp-diagnostic";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
let busy = false;
const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
export async function GET(request: Request) {
  const denied = await requireHistoryAuth(request);
  if (denied) return denied;
  if (process.env.NEXUS_DFP_DIAGNOSTIC_ENABLED !== "1")
    return NextResponse.json({ error: "DFP diagnostic disabled" }, { status: 503, headers });
  const profile = process.env.NEXUS_DFP_DIAGNOSTIC_PROFILE || "frozen-file";
  if (!["frozen-file", "shadow-index", "gpu-shadow-index", "gpu-batch-index"].includes(profile))
    return NextResponse.json({ error: "DFP diagnostic unavailable" }, { status: 503, headers });
  if (profile === "gpu-batch-index") {
    if (new URL(request.url).search) return NextResponse.json({ error: "Query not supported" }, { status: 400, headers });
    if (busy) return NextResponse.json({ error: "DFP diagnostic busy" }, { status: 503, headers });
    busy = true;
    try {
      const { readGpuBatchDiagnostic } = await import("@/lib/dfp-gpu-batch-reader");
      return NextResponse.json(await readGpuBatchDiagnostic(), { headers });
    } catch { return NextResponse.json({ error: "DFP diagnostic unavailable" }, { status: 503, headers }); }
    finally { busy = false; }
  }
  if (profile === "gpu-shadow-index") {
    if (new URL(request.url).search) return NextResponse.json({ error: "Query not supported" }, { status: 400, headers });
    if (busy) return NextResponse.json({ error: "DFP diagnostic busy" }, { status: 503, headers });
    busy = true;
    try {
      const { readGpuDiagnostic } = await import("@/lib/dfp-gpu-reader");
      return NextResponse.json(await readGpuDiagnostic(), { headers });
    } catch { return NextResponse.json({ error: "DFP diagnostic unavailable" }, { status: 503, headers }); }
    finally { busy = false; }
  }
  if (profile === "shadow-index") {
    const pin = process.env.NEXUS_DFP_SHADOW_DOCUMENT_SHA256 || "";
    const documentId = process.env.NEXUS_DFP_SHADOW_DOCUMENT_ID || "cd32b42c1eea48f055f53f78fdfb31bc168c09bc6de2b86c187998b7ca20aeeb";
    if (!/^[0-9a-f]{64}$/.test(pin) || !/^[0-9a-f]{64}$/.test(documentId))
      return NextResponse.json({ error: "DFP diagnostic unavailable" }, { status: 503, headers });
    if (new URL(request.url).search)
      return NextResponse.json({ error: "Query not supported" }, { status: 400, headers });
    if (busy) return NextResponse.json({ error: "DFP diagnostic busy" }, { status: 503, headers });
    busy = true;
    try {
      const { readShadowDiagnostic } = await import("@/lib/dfp-shadow-reader");
      return NextResponse.json(await readShadowDiagnostic(pin, undefined, documentId), { headers });
    } catch { return NextResponse.json({ error: "DFP diagnostic unavailable" }, { status: 503, headers }); }
    finally { busy = false; }
  }
  const hash = process.env.NEXUS_DFP_DIAGNOSTIC_SHA256 || "";
  if (!/^[0-9a-f]{64}$/.test(hash))
    return NextResponse.json({ error: "DFP diagnostic unavailable" }, { status: 503, headers });
  if (new URL(request.url).search)
    return NextResponse.json({ error: "Query not supported" }, { status: 400, headers });
  if (busy) return NextResponse.json({ error: "DFP diagnostic busy" }, { status: 503, headers });
  busy = true;
  try { return NextResponse.json(await readDfpDiagnostic(hash), { headers }); }
  catch { return NextResponse.json({ error: "DFP diagnostic unavailable" }, { status: 503, headers }); }
  finally { busy = false; }
}
