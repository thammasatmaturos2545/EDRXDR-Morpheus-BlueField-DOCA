import { readProduction } from "@/lib/dev-read-proxy";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export async function GET(request: Request) {
  return readProduction(request, "/api/nexus/v1/threat-detections");
}
