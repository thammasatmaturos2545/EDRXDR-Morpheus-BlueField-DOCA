import {
  canonicalWazuhUid,
  lookupQuery,
  parseLookup,
  validateRefs,
  type SourceRef
} from "./uid-lookup";

import { isIP } from "node:net";

type Obj = Record<string, unknown>;

type SourceIO = {
  search: (body: string) => Promise<unknown>;
  sources: (refs: SourceRef[]) => Promise<unknown>;
  direct?: (uid: string) => Promise<unknown>;
};

function object(value: unknown): value is Obj {
  return !!value &&
    typeof value === "object" &&
    !Array.isArray(value);
}

function deny(reason: string) {
  return {
    ok: false as const,
    reason,
    preview_only: true,
    dispatch_allowed: false,
    automated_response_allowed: false
  };
}

export async function readExactAlert(
  uid: string,
  io: SourceIO,
  approvedAgents: string[] = ["008"]
) {
  if (
    typeof uid !== "string" ||
    !/^[a-f0-9]{64}$/.test(uid)
  ) {
    return deny("INVALID_EVENT_UID");
  }

  try {
    const lookup = parseLookup(
      [uid],
      await io.search(lookupQuery([uid]))
    );

    if (lookup.length !== 1) {
      return deny("LOOKUP_UNAVAILABLE");
    }

    const hit = lookup[0];

    if (hit.uid !== uid) {
      return deny("LOOKUP_CONFLICT");
    }

    let raw: Obj;
    let source = "verified_wazuh_uid_lookup";

    if (hit.status === "not_found" && io.direct) {
      const direct = await io.direct(uid);

      if (!object(direct)) {
        return deny("SOURCE_UNAVAILABLE");
      }

      if (direct.status === "not_found") {
        return deny("EVENT_NOT_FOUND");
      }

      if (direct.status === "conflict") {
        return deny("EVENT_CONFLICT");
      }

      if (
        direct.status !== "matched" ||
        !object(direct.doc) ||
        !object(direct.doc._source)
      ) {
        return deny("SOURCE_UNAVAILABLE");
      }

      raw = direct.doc._source;

      if (
        !object(raw.agent) ||
        typeof raw.agent.id !== "string" ||
        !approvedAgents.includes(raw.agent.id) ||
        ["000", "006"].includes(raw.agent.id)
      ) {
        return deny("SOURCE_IDENTITY_CONFLICT");
      }

      source = "verified_wazuh_direct_lookup";

    } else {
      if (hit.status !== "matched" || !hit.ref) {
        return deny(
          hit.status === "not_found"
            ? "EVENT_NOT_FOUND"
            : hit.status === "conflict"
              ? "EVENT_CONFLICT"
              : "LOOKUP_UNAVAILABLE"
        );
      }

      const ref = hit.ref;

      validateRefs([ref]);

      const payload = await io.sources([ref]);

      if (
        !object(payload) ||
        !Array.isArray(payload.docs) ||
        payload.docs.length !== 1
      ) {
        return deny("SOURCE_UNAVAILABLE");
      }

      const doc = payload.docs[0];

      if (
        !object(doc) ||
        doc.error ||
        doc.found !== true ||
        doc._index !== ref.index ||
        doc._id !== ref.id ||
        !object(doc._source)
      ) {
        return deny("SOURCE_UNAVAILABLE");
      }

      raw = doc._source;
    }

    if (canonicalWazuhUid(raw) !== uid) {
      return deny("SOURCE_IDENTITY_CONFLICT");
    }

    const agent = raw.agent;
    const data = raw.data;

    if (
      !object(agent) ||
      typeof agent.id !== "string" ||
      !/^\d{3,12}$/.test(agent.id)
    ) {
      return deny("INVALID_AGENT");
    }

    if (["000", "006"].includes(agent.id)) {
      return deny("AGENT_PROTECTED");
    }

    if (
      !object(data) ||
      typeof data.srcip !== "string" ||
      isIP(data.srcip) !== 4
    ) {
      return deny("SOURCE_IPV4_UNAVAILABLE");
    }

    if (
      typeof raw.timestamp !== "string" ||
      !Number.isFinite(Date.parse(raw.timestamp)) ||
      Date.parse(raw.timestamp) > Date.now() + 60000
    ) {
      return deny("INVALID_EVENT_TIMESTAMP");
    }

    return {
      ok: true as const,
      alert: {
        event_uid: uid,
        agent_id: agent.id,
        agent_ip:
          typeof agent.ip === "string"
            ? agent.ip
            : null,
        src_ip: data.srcip,
        timestamp: raw.timestamp
      },
      source,
      preview_only: true,
      dispatch_allowed: false,
      automated_response_allowed: false
    };
  } catch {
    return deny("SOURCE_UNAVAILABLE");
  }
}
