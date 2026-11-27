import {
  createManualTargetRouter,
  type ManualTarget
} from "@/lib/manual-target-router";

import { POST as previewPost } from "../real-alert-response-preview/route";
import { NextResponse } from "next/server";
import { randomBytes } from "node:crypto";
import { requireHistoryAuth } from "@/lib/history-auth";
import { checkApproval } from "@/lib/dev-manual-preflight";
type ManualOperation = "block" | "unblock";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const headers = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff"
};

const router = createManualTargetRouter([
  {
    agent_id: "007",
    allowed_ips: ["192.0.2.10", "198.51.100.20"],
    dispatch: async () => {
      throw new Error("DEV_LIVE_DISPATCH_DISABLED");
    }
  }
]);

let pending: {
  id: string;
  principal: string;
  operation: ManualOperation;
  event_uid: string;
  target: ManualTarget;
  expires: number;
} | null = null;

let busy = false;

function reply(data: object, status = 200) {
  return NextResponse.json({
    ...data,
    dispatch_executed: false,
    production_approved: false,
    automated_response_allowed: false
  }, { status, headers });
}

function deny(status: number, reason: string) {
  return reply({ ok: false, reason }, status);
}



async function verifyAlert(
  request: Request,
  uid: string
): Promise<ManualTarget | null> {
  try {
    const headers = new Headers(request.headers);
    headers.delete("content-length");

    const response = await previewPost(
      new Request(
        new URL(
          "/api/nexus/v1/real-alert-response-preview",
          request.url
        ),
        {
          method: "POST",
          headers,
          body: JSON.stringify({event_uid: uid})
        }
      )
    );

    if (response.status !== 200) return null;

    return router.resolve(
      await response.json(), uid
    );

  } catch {
    return null;
  }
}

export async function POST(request: Request) {

  try {
    const auth = await requireHistoryAuth(request);
    if (auth) return auth;


    const host = request.headers.get("host");

    if (
      !["127.0.0.1:3187", "127.0.0.1:13187"]
        .includes(host || "") ||
      request.headers.get("origin") !== `http://${host}`
    ) {
      return deny(403, "ORIGIN_DENIED");
    }

    const basic = request.headers.get("authorization");

    if (!basic || !/^Basic [A-Za-z0-9+/=]+$/.test(basic)) {
      return deny(401, "IDENTITY_UNAVAILABLE");
    }

    const decoded = Buffer.from(
      basic.slice(6), "base64"
    ).toString("utf8");

    const separator = decoded.indexOf(":");

    if (separator <= 0) {
      return deny(401, "INVALID_IDENTITY");
    }

    const principal = decoded.slice(0, separator);

    if (
      principal !== "saiuser"
    ) {
      return deny(403, "PRINCIPAL_DENIED");
    }

    if (
      request.headers.get("content-type")
        ?.trim().toLowerCase() !== "application/json" ||
      request.headers.get("x-nexus-live-manual") !== "1"
    ) {
      return deny(415, "INVALID_REQUEST_TYPE");
    }

    if (busy) {
      return deny(429, "RESPONSE_BUSY");
    }

    busy = true;

    try {
      if (!request.body) {
        return deny(400, "EMPTY_BODY");
      }

      const reader = request.body.getReader();
      const chunks: Uint8Array[] = [];
      let size = 0;

      try {
        while (true) {
          const {done, value} = await reader.read();

          if (done) break;

          size += value.byteLength;

          if (size > 512) {
            await reader.cancel();
            return deny(413, "BODY_TOO_LARGE");
          }

          chunks.push(value);
        }
      } finally {
        reader.releaseLock();
      }

      let input;

      try {
        input = JSON.parse(
          new TextDecoder("utf-8", {
            fatal: true
          }).decode(Buffer.concat(chunks))
        );
      } catch {
        return deny(400, "INVALID_JSON");
      }

      if (
        !input ||
        typeof input !== "object" ||
        Array.isArray(input)
      ) {
        return deny(400, "INVALID_REQUEST");
      }

      if (pending && Date.now() >= pending.expires) {
        pending = null;
      }

      if (input.action === "prepare") {

        if (
          Object.keys(input).length !== 3 ||
          typeof input.event_uid !== "string" ||
          !/^[a-f0-9]{64}$/.test(input.event_uid) ||
          !["block", "unblock"].includes(input.operation)
        ) {
          return deny(400, "INVALID_PREPARE");
        }

        if (pending) {
          return deny(429, "RESPONSE_BUSY");
        }

        const gate = await checkApproval();
        if (!gate.ok) return deny(503, gate.reason);

        const target = await verifyAlert(
          request, input.event_uid
        );

        if (!target) {
          return deny(422, "ALERT_RESPONSE_NOT_AUTHORIZED");
        }

        const approval = await checkApproval(
          target.agent_id, target.ip, input.operation
        );

        if (!approval.ok || !approval.expires_in) {
          return deny(503, approval.reason);
        }

        pending = {
          id: randomBytes(32).toString("hex"),
          principal,
          operation: input.operation,
          event_uid: input.event_uid,
          target,
          expires: Date.now() + approval.expires_in * 1000
        };

        return reply({
          ok: true,
          mode: "alert_bound_manual_confirmation",
          event_uid: pending.event_uid,
          confirmation_id: pending.id,
          operation: pending.operation,
          agent_id: pending.target.agent_id,
          ip: pending.target.ip,
          duration_seconds: 300,
          expires_in: approval.expires_in,
          dispatch_executed: false
        });
      }

      if (
        input.action === "confirm" ||
        input.action === "cancel"
      ) {

        if (
          Object.keys(input).length !== 2 ||
          typeof input.confirmation_id !== "string" ||
          !/^[a-f0-9]{64}$/.test(input.confirmation_id)
        ) {
          return deny(400, "INVALID_CONFIRMATION");
        }

        if (
          !pending ||
          pending.id !== input.confirmation_id ||
          pending.principal !== principal ||
          Date.now() >= pending.expires
        ) {
          return deny(422, "CONFIRMATION_DENIED");
        }

        const {
          operation,
          event_uid,
          target,
          expires
        } = pending;

        // Consume before execution. Never retry automatically.
        pending = null;

        try {
          if (input.action === "cancel") {
            return reply({
              ok: true,
              reason: "CONFIRMATION_CANCELLED",
              dispatch_executed: false
            });
          }

          const fresh = await verifyAlert(
            request, event_uid
          );

          if (
            !fresh ||
            fresh.event_uid !== target.event_uid ||
            fresh.agent_id !== target.agent_id ||
            fresh.ip !== target.ip ||
            Date.now() >= expires
          ) {
            return deny(
              422, "ALERT_REVALIDATION_DENIED"
            );
          }


          const approval = await checkApproval(
            target.agent_id, target.ip, operation
          );

          if (!approval.ok) {
            return deny(503, approval.reason);
          }

          if (Date.now() >= expires) {
            return deny(422, "CONFIRMATION_DENIED");
          }

          return deny(503, "DEV_LIVE_DISPATCH_DISABLED");

        } catch {
          return deny(502, "OUTCOME_UNKNOWN_DO_NOT_RETRY");
        }
      }

      return deny(400, "ACTION_DENIED");

    } finally {
      busy = false;
    }

  } catch {
    return deny(503, "MANUAL_RESPONSE_UNAVAILABLE");
  }
}
