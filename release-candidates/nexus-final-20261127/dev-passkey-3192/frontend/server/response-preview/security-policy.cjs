"use strict";

const { isIP } = require("node:net");

const ELIGIBLE_AGENTS = Object.freeze(["007", "008"]);
const PROTECTED_AGENTS = Object.freeze(["000", "006"]);

function validAgentScope(ids) {
  return Array.isArray(ids) &&
    ids.length > 0 &&
    ids.length <= 100 &&
    new Set(ids).size === ids.length &&
    ids.every(id =>
      typeof id === "string" &&
      /^[0-9]{3,12}$/.test(id) &&
      !PROTECTED_AGENTS.includes(id)
    );
}

function deny(reason) {
  return {
    ok: false,
    reason,
    preview_only: true,
    dispatch_allowed: false,
    automated_response_allowed: false
  };
}

function createSecurityPolicy(
  config,
  principal,
  now = Date.now(),
  provisionedAgents = ELIGIBLE_AGENTS
) {
  if (!validAgentScope(provisionedAgents)) {
    return deny("PROVISIONED_AGENT_SCOPE_INVALID");
  }

  const eligibleAgents = new Set(provisionedAgents);

  if (
    !principal ||
    principal.authenticated !== true ||
    typeof principal.id !== "string" ||
    !principal.id.trim()
  ) {
    return deny("AUTHENTICATION_REQUIRED");
  }

  if (
    !config ||
    config.enabled !== true ||
    config.mode !== "real-alert-preview" ||
    config.dispatch_allowed !== false ||
    config.automated_response_allowed !== false
  ) {
    return deny("POLICY_DISABLED");
  }

  if (
    !Number.isSafeInteger(now) ||
    !Number.isSafeInteger(config.expires_at) ||
    config.expires_at <= now
  ) {
    return deny("POLICY_EXPIRED");
  }

  if (
    !Array.isArray(config.grants) ||
    !config.grants.length
  ) {
    return deny("GRANTS_UNAVAILABLE");
  }

  const seen = new Set();

  for (const grant of config.grants) {
    if (
      !grant ||
      typeof grant.principal_id !== "string" ||
      !grant.principal_id.trim() ||
      seen.has(grant.principal_id) ||
      !Array.isArray(grant.agent_ids) ||
      !grant.agent_ids.length ||
      new Set(grant.agent_ids).size !== grant.agent_ids.length
    ) {
      return deny("INVALID_GRANT");
    }

    seen.add(grant.principal_id);

    if (
      !grant.agent_ids.every(
        id => eligibleAgents.has(id)
      )
    ) {
      return deny("AGENT_SCOPE_NOT_APPROVED");
    }
  }

  const grants = config.grants.filter(
    g => g.principal_id === principal.id
  );

  if (grants.length !== 1) {
    return deny("PRINCIPAL_NOT_AUTHORIZED");
  }

  if (
    !Array.isArray(config.protected_ips) ||
    !config.protected_ips.length ||
    !config.protected_ips.every(
      ip => typeof ip === "string" && isIP(ip) === 4
    )
  ) {
    return deny("PROTECTED_IP_POLICY_INVALID");
  }

  return {
    ok: true,
    policy: {
      grants: structuredClone(grants),
      protected_ips: [
        ...new Set(config.protected_ips)
      ]
    },
    preview_only: true,
    dispatch_allowed: false,
    automated_response_allowed: false
  };
}

module.exports = Object.freeze({
  createSecurityPolicy
});
