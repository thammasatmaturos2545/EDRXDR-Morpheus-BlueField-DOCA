"use strict";

const { isIP } = require("node:net");

const UID = /^[a-f0-9]{64}$/;
const AGENT = /^\d{3,12}$/;

function result(ok, fields) {
  return {
    ...fields,
    ok,
    mode: "real-alert-preview",
    preview_only: true,
    dispatch_allowed: false,
    automated_response_allowed: false
  };
}

function deny(reason) {
  return result(false, {reason});
}

function resolveRealPreview(input, data, principal) {
  if (!input ||
      typeof input !== "object" ||
      Array.isArray(input) ||
      Object.keys(input).length !== 1 ||
      typeof input.event_uid !== "string" ||
      !UID.test(input.event_uid)) {
    return deny("INVALID_REQUEST");
  }

  if (!principal ||
      principal.authenticated !== true ||
      typeof principal.id !== "string" ||
      !principal.id.trim()) {
    return deny("AUTHENTICATION_REQUIRED");
  }

  if (!data ||
      !Array.isArray(data.retained) ||
      !Array.isArray(data.alerts)) {
    return deny("ALERT_SOURCE_UNAVAILABLE");
  }

  const uid = input.event_uid;

  const retained = data.retained.filter(
    row => row?.event_uid === uid
  );

  const alerts = data.alerts.filter(
    row => row?.event_uid === uid
  );

  if (!retained.length || !alerts.length) {
    return deny("EVENT_NOT_FOUND");
  }

  if (retained.length !== 1 || alerts.length !== 1) {
    return deny("EVENT_CONFLICT");
  }

  const event = alerts[0];
  const agentId = event.agent_id;

  if (typeof agentId !== "string" ||
      !AGENT.test(agentId)) {
    return deny("INVALID_AGENT");
  }

  if (retained[0].agent_id !== agentId) {
    return deny("EVENT_AGENT_MISMATCH");
  }

  if (["000", "006"].includes(agentId)) {
    return deny("AGENT_PROTECTED");
  }

  const policy = data.policy;

  if (!policy ||
      !Array.isArray(policy.grants) ||
      !Array.isArray(policy.protected_ips) ||
      !policy.protected_ips.length ||
      !policy.protected_ips.every(
        ip => typeof ip === "string" && isIP(ip) === 4
      )) {
    return deny("POLICY_UNAVAILABLE");
  }

  const grants = policy.grants.filter(
    grant => grant?.principal_id === principal.id
  );

  if (grants.length !== 1 ||
      !Array.isArray(grants[0].agent_ids) ||
      !grants[0].agent_ids.includes(agentId)) {
    return deny("AGENT_NOT_AUTHORIZED");
  }

  if (data.inventory_status !== "available" ||
      !Array.isArray(data.inventory)) {
    return deny("INVENTORY_UNAVAILABLE");
  }

  const agents = data.inventory.filter(
    row => row?.agent_id === agentId
  );

  if (agents.length !== 1) {
    return deny("AGENT_MAPPING_UNVERIFIED");
  }

  const agent = agents[0];

  if (typeof agent.ip !== "string" ||
      isIP(agent.ip) !== 4) {
    return deny("AGENT_IP_UNVERIFIED");
  }

  const ip = event.src_ip;

  if (typeof ip !== "string" ||
      isIP(ip) !== 4) {
    return deny("SOURCE_IPV4_UNAVAILABLE");
  }

  const protectedIps = new Set([
    ...policy.protected_ips,
    ...data.inventory.map(row => row?.ip),
    event.agent_ip
  ]);

  if (protectedIps.has(ip)) {
    return {
      ...deny("SOURCE_IP_PROTECTED"),
      evidence: {
        event_uid: event.event_uid,
        agent_id: agentId,
        source_ip: ip,
        endpoint_ip: isIP(event.agent_ip) === 4
          ? event.agent_ip : null,
        source_ip_field: "src_ip",
        identity_verified: true,
        source_ip_protected: true,
        response_authorized: false
      }
    };
  }

  const [a,b] = ip.split(".").map(Number);

  if (a === 0 ||
      a === 127 ||
      a >= 224 ||
      (a === 169 && b === 254)) {
    return deny("SOURCE_IP_RESERVED");
  }

  return result(true, {
    event_uid: uid,
    source_ip: ip,
    agent_id: agentId,
    agent_status: [
      "online", "offline", "unknown"
    ].includes(agent.status)
      ? agent.status
      : "unknown",
    source_ip_field: "src_ip",
    identity_match: "exact_event_uid",
    agent_mapping_verified: true
  });
}

module.exports = Object.freeze({
  resolveRealPreview
});
