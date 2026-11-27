import { NextResponse } from "next/server";
import { requireHistoryAuth } from "@/lib/history-auth";
import {
  runRealResponsePreview
} from "@/lib/alert-response-provider";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BODY = 1024;

let busy = false;

const headers = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff"
};

function reject(status: number, reason: string) {
  return NextResponse.json({
    ok: false,
    reason,
    mode: "real-alert-preview",
    preview_only: true,
    dispatch_allowed: false,
    automated_response_allowed: false
  }, {status, headers});
}

async function readBody(request: Request) {
  if (!request.body) throw new Error("EMPTY_BODY");

  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;

  try {
    while (true) {
      const {done, value} = await reader.read();

      if (done) break;

      size += value.byteLength;

      if (size > MAX_BODY) {
        await reader.cancel();
        throw new Error("BODY_TOO_LARGE");
      }

      chunks.push(value);
    }

    return JSON.parse(
      new TextDecoder("utf-8", {
        fatal: true
      }).decode(Buffer.concat(chunks))
    );
  } finally {
    reader.releaseLock();
  }
}

export async function POST(request: Request) {
  if (
    process.env.NEXUS_REAL_PREVIEW_ENABLED !== "1"
  ) {
    return reject(503, "REAL_PREVIEW_DISABLED");
  }

  try {
    const auth = await requireHistoryAuth(request);

    if (auth) return auth;

    const origin =
      process.env.NEXUS_REAL_PREVIEW_ORIGIN;

    if (!origin) {
      return reject(503, "ORIGIN_UNCONFIGURED");
    }

    const parsed = new URL(origin);

    if (
      parsed.origin !== origin ||
      !["http:", "https:"].includes(parsed.protocol) ||
      (
        parsed.protocol === "http:" &&
        parsed.hostname !== "127.0.0.1"
      )
    ) {
      return reject(503, "ORIGIN_INVALID");
    }

    if (
      request.headers.get("origin") !== origin
    ) {
      return reject(403, "ORIGIN_NOT_ALLOWED");
    }

    const basic = request.headers.get("authorization");

    if (!basic || !/^Basic [A-Za-z0-9+/=]+$/.test(basic)) {
      return reject(401, "IDENTITY_UNAVAILABLE");
    }

    const decoded = Buffer.from(
      basic.slice(6), "base64"
    ).toString("utf8");

    const separator = decoded.indexOf(":");

    if (separator <= 0) {
      return reject(401, "IDENTITY_UNAVAILABLE");
    }

    const principalId = decoded.slice(0, separator);

    const approvedPrincipal =
      process.env.NEXUS_REAL_PREVIEW_PRINCIPAL;

    if (
      !approvedPrincipal ||
      principalId !== approvedPrincipal
    ) {
      return reject(403, "PRINCIPAL_NOT_AUTHORIZED");
    }

    if (
      request.headers.get("content-type")
        ?.trim().toLowerCase() !== "application/json"
    ) {
      return reject(415, "UNSUPPORTED_CONTENT_TYPE");
    }

    const length = request.headers.get("content-length");

    if (
      length !== null &&
      (!/^\d+$/.test(length) || Number(length) > MAX_BODY)
    ) {
      return reject(413, "INVALID_BODY_SIZE");
    }

    if (busy) {
      return reject(429, "PREVIEW_BUSY");
    }

    busy = true;

    try {
      let input: unknown;

      try {
        input = await readBody(request);
      } catch (error) {
        return error instanceof Error &&
          error.message === "BODY_TOO_LARGE"
          ? reject(413, "INVALID_BODY_SIZE")
          : reject(400, "INVALID_REQUEST");
      }

      const rawPolicy =
        process.env.NEXUS_REAL_PREVIEW_POLICY;

      if (!rawPolicy || rawPolicy.length > 16384) {
        return reject(503, "POLICY_UNAVAILABLE");
      }

      const policy: unknown = JSON.parse(rawPolicy);

      const result = await runRealResponsePreview(
        input,
        {
          policy,
          inventory: {
            url: process.env.NEXUS_WAZUH_INVENTORY_URL,
            user: process.env.NEXUS_WAZUH_INVENTORY_USER,
            password: process.env.NEXUS_WAZUH_INVENTORY_PASSWORD
          }
        },
        {
          authenticated: true,
          id: principalId
        }
      );

      return NextResponse.json(result.body, {
        status: result.status,
        headers
      });
    } finally {
      busy = false;
    }

  } catch {
    return reject(503, "PREVIEW_UNAVAILABLE");
  }
}
