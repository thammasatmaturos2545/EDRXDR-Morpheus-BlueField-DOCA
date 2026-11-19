import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";
import {
  parseDfpShadowQuery,
  readDfpShadowScores
} from "@/lib/dfp-shadow-score-lab";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const headers = {
  "Cache-Control": "private, no-store, max-age=0",
  "X-Content-Type-Options": "nosniff"
};

export async function GET(request: Request) {
  const auth = await requireHistoryAuth(request);
  if (auth) return auth;

  if (process.env.NEXUS_DFP_SHADOW_SCORES_ENABLED !== "1") {
    return NextResponse.json(
      { error: "DFP shadow score lab disabled" },
      { status: 503, headers }
    );
  }

  let query;

  try {
    query = parseDfpShadowQuery(request.url);
  } catch {
    return NextResponse.json(
      { error: "Invalid query" },
      { status: 400, headers }
    );
  }

  try {
    const data = await readDfpShadowScores(query);

    return NextResponse.json(data, { headers });
  } catch {
    return NextResponse.json(
      { error: "DFP shadow evidence unavailable" },
      { status: 503, headers }
    );
  }
}
