import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

function deny() {
  return NextResponse.json({
    ok: false,
    reason: "DEV_ROUTE_DISABLED",
    mode: "development_safety_boundary",
    production_approved: false,
    dispatch_allowed: false,
    dispatch_executed: false,
    automated_response_allowed: false
  }, {
    status: 503,
    headers: {
      "Cache-Control": "no-store"
    }
  });
}

export const GET = deny;
export const POST = deny;
export const PUT = deny;
export const PATCH = deny;
export const DELETE = deny;
export const HEAD = deny;
export const OPTIONS = deny;
