import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";
import { readDfpPilotEventScores } from "@/lib/dfp-pilot-event-scores";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const headers = {
  "Cache-Control": "private, no-store, max-age=0",
  "X-Content-Type-Options": "nosniff"
};

export async function POST(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;

  // Explicit opt-in, development only.
  if (
    process.env.NODE_ENV !== "development" ||
    process.env.NEXUS_DFP_PILOT_SCORES_ENABLED !== "1"
  ) {
    return NextResponse.json(
      { error: "Experimental DFP pilot disabled" },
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
    const text = await request.text();
    if (text.length > 8000) throw new Error("Too large");

    const payload: unknown = JSON.parse(text);
    if (
      payload === null ||
      typeof payload !== "object" ||
      Array.isArray(payload)
    ) throw new Error("Invalid body");

    const value = (payload as Record<string, unknown>).event_uids;

    if (
      !Array.isArray(value) ||
      value.length < 1 ||
      value.length > 100 ||
      !value.every(
        id => typeof id === "string" &&
          /^[0-9a-f]{64}$/.test(id)
      ) ||
      new Set(value).size !== value.length
    ) throw new Error("Invalid IDs");

    ids = value as string[];
  } catch {
    return NextResponse.json(
      { error: "Invalid request" },
      { status: 400, headers }
    );
  }

  try {
    const data = await readDfpPilotEventScores(ids);
    return NextResponse.json(data, { headers });
  } catch {
    return NextResponse.json(
      { error: "Experimental DFP evidence unavailable" },
      { status: 503, headers }
    );
  }
}
