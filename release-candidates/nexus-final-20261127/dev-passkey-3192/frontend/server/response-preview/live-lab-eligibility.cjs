"use strict";

function liveLabEligibility(preview) {
  const result = (eligible, reason) => ({
    eligible_for_review: eligible,
    reason,
    confirmation_required: true,
    dispatch_allowed: false,
    automated_response_allowed: false
  });

  if (
    !preview ||
    preview.ok !== true ||
    preview.mode !== "real-alert-preview" ||
    preview.preview_only !== true ||
    preview.dispatch_allowed !== false ||
    preview.automated_response_allowed !== false ||
    preview.identity_match !== "exact_event_uid" ||
    preview.agent_mapping_verified !== true ||
    preview.source_ip_field !== "src_ip" ||
    !/^[a-f0-9]{64}$/.test(preview.event_uid || "")
  ) {
    return result(false, "PREVIEW_NOT_VERIFIED");
  }

  if (!["007", "008"].includes(preview.agent_id)) {
    return result(false, "AGENT_NOT_AUTHORIZED");
  }

  const allowedIps = preview.agent_id === "007"
    ? ["192.0.2.10", "198.51.100.20"]
    : ["192.0.2.10"];

  if (!allowedIps.includes(preview.source_ip)) {
    return result(false, "IP_NOT_AUTHORIZED_FOR_LAB");
  }

  if (preview.agent_status !== "online") {
    return result(false, "AGENT_NOT_ONLINE");
  }

  return result(true, "LAB_REVIEW_ONLY");
}

module.exports = Object.freeze({
  liveLabEligibility
});
