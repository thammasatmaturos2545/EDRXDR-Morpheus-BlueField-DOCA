import { createConnection } from "node:net";

const SOCKET007 =
  "/home/saiuser/nexus007-transport-candidate-qFl2oS/" +
  "runtime007/bridge.sock";

export type ManualAgent = "007";

export type ManualOperation = "block" | "unblock";

export async function runManualResponse(
  operation: ManualOperation,
  agentId: ManualAgent,
  ip: string
): Promise<Record<string, unknown>> {

  if (operation !== "block" && operation !== "unblock") {
    throw new Error("OPERATION_DENIED");
  }

  if (agentId !== "007") {
    throw new Error("AGENT_DENIED");
  }

  const allowedIps = ["192.0.2.10", "198.51.100.20"];

  if (!allowedIps.includes(ip)) {
    throw new Error("IP_NOT_AUTHORIZED");
  }

  const SOCKET = SOCKET007;

  return new Promise((resolve, reject) => {
    const socket = createConnection({ path: SOCKET });

    let data = Buffer.alloc(0);
    let finished = false;

    const timer = setTimeout(
      () => fail("OUTCOME_UNKNOWN_DO_NOT_RETRY"),
      190000
    );

    function fail(reason: string) {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      socket.destroy();
      reject(new Error(reason));
    }

    socket.on("connect", () => {
      socket.write(
        JSON.stringify(
          { operation, ip }
        ) + "\n"
      );
    });

    socket.on("data", (chunk: Buffer) => {
      if (finished) return;

      data = Buffer.concat([data, chunk]);

      if (data.length > 4096) {
        return fail("INVALID_RESPONSE_SIZE");
      }

      const end = data.indexOf(10);

      if (end < 0) return;

      try {
        if (end !== data.length - 1) {
          throw new Error("INVALID_FRAME");
        }

        const result = JSON.parse(
          data.subarray(0, end).toString("utf8")
        );

        if (
          result.ok !== true ||
          result.mode !== "live_lab_manual" ||
          result.operation !== operation ||
          result.agent_id !== agentId ||
          result.ip !== ip ||
          result.blocked !== (operation === "block") ||
          typeof result.firewall_changed !== "boolean" ||
          result.endpoint_execution_confirmed !== true ||
          result.automated_response_allowed !== false ||
          result.reason !== "ENDPOINT_EXECUTION_VERIFIED" ||
          typeof result.request_id !== "string" ||
          !/^[a-f0-9]{32}$/.test(result.request_id)
        ) {
          throw new Error("UNVERIFIED_RECEIPT");
        }

        finished = true;
        clearTimeout(timer);
        socket.destroy();
        resolve(result);

      } catch {
        fail("OUTCOME_UNKNOWN_DO_NOT_RETRY");
      }
    });

    socket.on("error", () => {
      fail("BRIDGE_UNAVAILABLE");
    });

    socket.on("close", () => {
      if (!finished) {
        fail("OUTCOME_UNKNOWN_DO_NOT_RETRY");
      }
    });
  });
}
