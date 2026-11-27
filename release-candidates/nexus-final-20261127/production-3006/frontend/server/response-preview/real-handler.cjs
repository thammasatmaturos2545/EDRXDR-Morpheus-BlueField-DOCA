"use strict";

const {
  resolveRealPreview
} = require("./real-resolver.cjs");

const { liveLabEligibility } =
  require("./live-lab-eligibility.cjs");

function reject(status, reason) {
  return {
    status,
    body: {
      ok: false,
      reason,
      mode: "real-alert-preview",
      preview_only: true,
      dispatch_allowed: false,
      automated_response_allowed: false
    }
  };
}

function createRealPreviewHandler(provider) {
  return async function handle(input, principal) {
    try {
      if (!principal ||
          principal.authenticated !== true ||
          typeof principal.id !== "string" ||
          !principal.id.trim()) {
        return reject(
          401, "AUTHENTICATION_REQUIRED"
        );
      }

      if (!input ||
          typeof input !== "object" ||
          Array.isArray(input) ||
          Object.keys(input).length !== 1 ||
          typeof input.event_uid !== "string" ||
          !/^[a-f0-9]{64}$/.test(input.event_uid)) {
        return reject(400, "INVALID_REQUEST");
      }

      if (!provider ||
          typeof provider.readPolicy !== "function" ||
          typeof provider.readRetained !== "function" ||
          typeof provider.readAlert !== "function" ||
          typeof provider.readInventory !== "function") {
        return reject(503, "PROVIDER_UNAVAILABLE");
      }

      const uid = input.event_uid;

      const policy = await provider.readPolicy();

      if (!policy ||
          !Array.isArray(policy.grants) ||
          !Array.isArray(policy.protected_ips) ||
          !policy.protected_ips.length) {
        return reject(503, "POLICY_UNAVAILABLE");
      }

      const grants = policy.grants.filter(
        g => g?.principal_id === principal.id
      );

      if (grants.length !== 1 ||
          !Array.isArray(grants[0].agent_ids) ||
          !grants[0].agent_ids.length) {
        return reject(403, "AGENT_NOT_AUTHORIZED");
      }

      const retained =
        await provider.readRetained(uid);

      if (!retained) {
        return reject(503, "RETAINED_UNAVAILABLE");
      }

      if (retained.status === "not_found") {
        return reject(404, "EVENT_NOT_FOUND");
      }

      if (retained.status === "conflict") {
        return reject(409, "EVENT_CONFLICT");
      }

      if (retained.status === "protected") {
        return reject(403, "AGENT_PROTECTED");
      }

      if (retained.status !== "matched" ||
          !Array.isArray(retained.events) ||
          retained.events.length !== 1 ||
          retained.events[0]?.event_uid !== uid) {
        return reject(503, "RETAINED_UNAVAILABLE");
      }

      const agentId = retained.events[0].agent_id;

      if (typeof agentId !== "string" ||
          !/^\d{3,12}$/.test(agentId)) {
        return reject(422, "INVALID_AGENT");
      }

      if (["000", "006"].includes(agentId)) {
        return reject(403, "AGENT_PROTECTED");
      }

      if (!grants[0].agent_ids.includes(agentId)) {
        return reject(403, "AGENT_NOT_AUTHORIZED");
      }

      const original = await provider.readAlert(uid);

      if (!original?.ok || !original.alert) {
        return reject(422, "SOURCE_ALERT_UNAVAILABLE");
      }

      if (original.alert.event_uid !== uid ||
          original.alert.agent_id !== agentId) {
        return reject(409, "EVENT_AGENT_MISMATCH");
      }

      const inventory =
        await provider.readInventory();

      if (!inventory ||
          inventory.status !== "available" ||
          !Array.isArray(inventory.agents)) {
        return reject(503, "INVENTORY_UNAVAILABLE");
      }

      const result = resolveRealPreview(
        input,
        {
          retained: retained.events,
          alerts: [original.alert],
          inventory_status: inventory.status,
          inventory: inventory.agents,
          policy
        },
        principal
      );

      return {
        status: result.ok ? 200 : 422,
        body: {
          ...result,
          live_lab_review: liveLabEligibility(result)
        }
      };

    } catch {
      return reject(503, "PREVIEW_UNAVAILABLE");
    }
  };
}

module.exports = Object.freeze({
  createRealPreviewHandler
});
