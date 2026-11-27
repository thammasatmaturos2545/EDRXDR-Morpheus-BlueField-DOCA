import { isIP } from "node:net";

export type ManualTarget = {
  event_uid: string;
  agent_id: string;
  ip: string;
};

type Operation = "block" | "unblock";

type Registration = {
  agent_id: string;
  allowed_ips: string[];
  dispatch: (
    operation: Operation,
    target: ManualTarget
  ) => Promise<Record<string, unknown>>;
};

export function createManualTargetRouter(
  registrations: Registration[]
) {
  const registry = new Map<string, Registration>();

  for (const entry of registrations) {
    if (
      typeof entry.agent_id !== "string" ||
      !/^[0-9]{3,12}$/.test(entry.agent_id) ||
      ["000", "006"].includes(entry.agent_id) ||
      registry.has(entry.agent_id) ||
      !Array.isArray(entry.allowed_ips) ||
      !entry.allowed_ips.length ||
      !entry.allowed_ips.every(ip => isIP(ip) === 4) ||
      typeof entry.dispatch !== "function"
    ) {
      throw new Error("INVALID_AGENT_REGISTRATION");
    }

    registry.set(entry.agent_id, {
      ...entry,
      allowed_ips: [...entry.allowed_ips]
    });
  }

  function authorized(target: ManualTarget) {
    return (
      /^[a-f0-9]{64}$/.test(target.event_uid) &&
      registry.get(target.agent_id)
        ?.allowed_ips.includes(target.ip) === true
    );
  }

  function resolve(
    p: unknown,
    uid: string
  ): ManualTarget | null {

    if (!p || typeof p !== "object" || Array.isArray(p)) {
      return null;
    }

    const data = p as Record<string, unknown>;

    if (
      !data.live_lab_review ||
      typeof data.live_lab_review !== "object" ||
      Array.isArray(data.live_lab_review)
    ) {
      return null;
    }

    const review = data.live_lab_review as Record<string, unknown>;

    if (
      data.ok !== true ||
      data.mode !== "real-alert-preview" ||
      data.event_uid !== uid ||
      data.agent_status !== "online" ||
      data.identity_match !== "exact_event_uid" ||
      data.agent_mapping_verified !== true ||
      data.source_ip_field !== "src_ip" ||
      data.preview_only !== true ||
      data.dispatch_allowed !== false ||
      data.automated_response_allowed !== false ||
      review?.eligible_for_review !== true ||
      review.confirmation_required !== true ||
      review.dispatch_allowed !== false ||
      review.automated_response_allowed !== false
    ) {
      return null;
    }

    if (
      typeof data.agent_id !== "string" ||
      typeof data.source_ip !== "string"
    ) {
      return null;
    }

    const target: ManualTarget = {
      event_uid: uid,
      agent_id: data.agent_id,
      ip: data.source_ip
    };

    return authorized(target)
      ? Object.freeze(target)
      : null;
  }

  async function execute(
    target: ManualTarget,
    operation: Operation
  ) {
    if (
      !authorized(target) ||
      !["block", "unblock"].includes(operation)
    ) {
      throw new Error("TARGET_NOT_AUTHORIZED");
    }

    const adapter = registry.get(target.agent_id)!;
    const receipt = await adapter.dispatch(
      operation, target
    );

    if (
      receipt.ok !== true ||
      receipt.mode !== "live_lab_manual" ||
      receipt.agent_id !== target.agent_id ||
      receipt.ip !== target.ip ||
      receipt.operation !== operation ||
      receipt.blocked !== (operation === "block") ||
      typeof receipt.firewall_changed !== "boolean" ||
      receipt.endpoint_execution_confirmed !== true ||
      receipt.automated_response_allowed !== false ||
      receipt.reason !== "ENDPOINT_EXECUTION_VERIFIED" ||
      typeof receipt.request_id !== "string" ||
      !/^[a-f0-9]{32}$/.test(receipt.request_id)
    ) {
      throw new Error("UNVERIFIED_RECEIPT");
    }

    return receipt;
  }

  return Object.freeze({resolve, execute});
}
