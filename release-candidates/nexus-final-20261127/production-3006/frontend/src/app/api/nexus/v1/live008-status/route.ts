import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

function deny() {
  return NextResponse.json({
    ok: false,
    reason: "PRODUCTION_DISPATCH_DISABLED",
    dispatch_allowed: false,
    automated_response_allowed: false
  }, { status: 503 });
}

export const GET = deny;
export const POST = deny;
