"use strict";

const UID = /^[a-f0-9]{64}$/;
const MAX_HITS = 25;
const WINDOW_MS = 5 * 60 * 1000;

function buildDirectSearch(
  identity,
  approvedAgents = ["008"]
) {
  if (
    !Array.isArray(approvedAgents) ||
    !approvedAgents.length ||
    approvedAgents.length > 100 ||
    new Set(approvedAgents).size !== approvedAgents.length ||
    !approvedAgents.every(id =>
      typeof id === "string" &&
      /^[0-9]{3,12}$/.test(id) &&
      !["000", "006"].includes(id)
    )
  ) {
    throw new Error("INVALID_AGENT_SCOPE");
  }

  if (
    !identity ||
    !UID.test(identity.event_uid || "") ||
    typeof identity.agent_id !== "string" ||
    !approvedAgents.includes(identity.agent_id) ||
    typeof identity.rule_id !== "string" ||
    !/^\d{1,12}$/.test(identity.rule_id) ||
    typeof identity.timestamp_utc !== "string"
  ) {
    throw new Error("INVALID_RETAINED_IDENTITY");
  }

  if (!/(Z|[+-]\d{2}:\d{2})$/.test(identity.timestamp_utc)) {
    throw new Error("INVALID_TIMESTAMP_ZONE");
  }

  const center = Date.parse(identity.timestamp_utc);

  if (!Number.isFinite(center)) {
    throw new Error("INVALID_TIMESTAMP");
  }

  const start = new Date(center - WINDOW_MS);
  const end = new Date(center + WINDOW_MS);

  const indices = [...new Set(
    [start, end].map(date =>
      "wazuh-alerts-4.x-" +
      date.toISOString().slice(0, 10).replace(/-/g, ".")
    )
  )];

  return {
    event_uid: identity.event_uid,
    agent_id: identity.agent_id,
    rule_id: identity.rule_id,
    start: start.toISOString(),
    end: end.toISOString(),
    indices,
    body: {
      size: MAX_HITS,
      track_total_hits: true,
      _source: [
        "manager.name",
        "agent.id",
        "agent.ip",
        "id",
        "rule.id",
        "timestamp",
        "data.srcip"
      ],
      query: {
        bool: {
          filter: [
            { term: { "agent.id": identity.agent_id } },
            { term: { "rule.id": identity.rule_id } },
            {
              range: {
                timestamp: {
                  gte: start.toISOString(),
                  lte: end.toISOString()
                }
              }
            }
          ]
        }
      }
    }
  };
}

function parseDirectSearch(plan, response, canonicalUid) {
  const denied = status => ({ status });

  try {
    const shards = response?._shards;
    const total = response?.hits?.total;
    const hits = response?.hits?.hits;

    if (
      response?.error ||
      response?.timed_out !== false ||
      !Number.isInteger(shards?.total) ||
      shards.total < 1 ||
      shards.failed !== 0 ||
      shards.successful !== shards.total ||
      total?.relation !== "eq" ||
      !Number.isInteger(total.value) ||
      total.value < 0 ||
      total.value > MAX_HITS ||
      !Array.isArray(hits) ||
      hits.length !== total.value
    ) {
      return denied("unavailable");
    }

    const matches = [];

    for (const hit of hits) {
      const raw = hit?._source;
      const timestamp = Date.parse(raw?.timestamp);

      if (
        !plan.indices.includes(hit?._index) ||
        typeof hit?._id !== "string" ||
        !hit._id ||
        raw?.agent?.id !== plan.agent_id ||
        String(raw?.rule?.id) !== plan.rule_id ||
        !Number.isFinite(timestamp) ||
        timestamp < Date.parse(plan.start) ||
        timestamp > Date.parse(plan.end)
      ) {
        return denied("conflict");
      }

      const uid = canonicalUid(raw);

      if (typeof uid !== "string" || !UID.test(uid)) {
        return denied("conflict");
      }

      if (uid === plan.event_uid) {
        matches.push(hit);
      }
    }

    if (matches.length === 0) {
      return denied("not_found");
    }

    if (matches.length !== 1) {
      return denied("conflict");
    }

    return {
      status: "matched",
      doc: matches[0]
    };

  } catch {
    return denied("unavailable");
  }
}

module.exports = {
  buildDirectSearch,
  parseDirectSearch
};
