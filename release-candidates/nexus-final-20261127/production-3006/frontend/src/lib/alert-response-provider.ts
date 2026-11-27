import { readDirectWazuhAlert } from "./alert-response-direct";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { resolve } from "node:path";
import { isIP } from "node:net";

import { readExactAlert } from "./alert-response-source";

import {
  searchUidLookup,
  readUidSources
} from "./uid-lookup-server";

import {
  readWazuhAgentInventory
} from "./wazuh-agent-inventory";

import {
  createSecurityPolicy
} from "../../server/response-preview/security-policy.cjs";

import {
  createRealPreviewHandler
} from "../../server/response-preview/real-handler.cjs";

const run = promisify(execFile);

type Principal = {
  authenticated: boolean;
  id: string;
};

type InventoryConfig =
  Parameters<typeof readWazuhAgentInventory>[0];

type ProviderConfig = {
  policy: unknown;
  inventory: InventoryConfig;
};

function unavailable() {
  return {
    status: "unavailable",
    agents: []
  };
}

function record(value: unknown):
  value is Record<string, unknown> {
  return !!value &&
    typeof value === "object" &&
    !Array.isArray(value);
}

export function normalizeResponseInventory(
  value: unknown
) {
  if (
    !record(value) ||
    value.status !== "available" ||
    !Array.isArray(value.agents) ||
    !value.agents.length
  ) {
    return unavailable();
  }

  const seen = new Set<string>();

  const agents = [];

  for (const raw of value.agents) {
    if (
      !record(raw) ||
      typeof raw.id !== "string" ||
      !/^[0-9]{3,12}$/.test(raw.id) ||
      seen.has(raw.id)
    ) {
      return unavailable();
    }

    seen.add(raw.id);

    const ip =
      typeof raw.ip === "string" &&
      isIP(raw.ip) === 4
        ? raw.ip
        : null;

    const status =
      raw.status === "active"
        ? "online"
        : raw.status === "disconnected"
          ? "offline"
          : "unknown";

    agents.push({
      agent_id: raw.id,
      ip,
      status
    });
  }

  return {
    status: "available",
    agents
  };
}

async function readRetained(
  uid: string,
  context = false,
  approvedAgents: string[] = ["008"]
) {
  if (!/^[a-f0-9]{64}$/.test(uid)) {
    return {
      status: "unavailable",
      events: []
    };
  }

  try {
    const { stdout } = await run(
      "/usr/bin/python3",
      [
        "-I",
        "-B",
        resolve(
          process.cwd(),
          context
            ? "server/query_response_preview_context.py"
            : "server/query_response_preview_identity.py"
        ),
        `--event-uid=${uid}`,
        ...(context
          ? [`--agent-scope-json=${JSON.stringify(approvedAgents)}`]
          : [])
      ],
      {
        timeout: 9000,
        maxBuffer: 16384,
        encoding: "utf8"
      }
    );

    return JSON.parse(stdout);

  } catch {
    return {
      status: "unavailable",
      events: []
    };
  }
}

export function createResponseProvider(
  config: ProviderConfig,
  principal: Principal
) {
  const started = Date.now();

  function approvedPolicy() {
    const checked = createSecurityPolicy(
      config.policy,
      principal,
      Date.now()
    );

    if (
      checked.ok !== true ||
      !("policy" in checked) ||
      !checked.policy
    ) {
      throw new Error("POLICY_DENIED");
    }

    return checked.policy;
  }

  function checkDeadline() {
    if (Date.now() - started > 45000) {
      throw new Error("PREVIEW_DEADLINE_EXCEEDED");
    }

    approvedPolicy();
  }

  return Object.freeze({
    async readPolicy() {
      return approvedPolicy();
    },

    async readRetained(uid: string) {
      checkDeadline();
      return readRetained(uid);
    },

    async readAlert(uid: string) {
      checkDeadline();

      const approvedAgents =
        approvedPolicy().grants[0].agent_ids;

      return readExactAlert(uid, {
        search: searchUidLookup,
        sources: readUidSources,

        async direct(requestedUid: string) {
          checkDeadline();

          const policy = approvedPolicy();

          if (requestedUid !== uid) {
            return { status: "unavailable" };
          }

          const context = await readRetained(
            uid, true, approvedAgents
          );

          if (
            context.status !== "matched" ||
            !Array.isArray(context.events) ||
            context.events.length !== 1 ||
            context.events[0].event_uid !== uid
          ) {
            return { status: "unavailable" };
          }

          const agentId = context.events[0].agent_id;

          if (
            typeof agentId !== "string" ||
            !/^[0-9]{3,12}$/.test(agentId) ||
            ["000", "006"].includes(agentId)
          ) {
            return { status: "unavailable" };
          }

          const allowed = policy.grants.some(
            (grant: {
              principal_id: string;
              agent_ids: string[];
            }) =>
              grant.principal_id === principal.id &&
              grant.agent_ids.includes(agentId)
          );

          if (!allowed) {
            return { status: "unavailable" };
          }

          checkDeadline();

          const result = await readDirectWazuhAlert(
            uid, context.events[0], approvedAgents
          );

          checkDeadline();

          return result;
        }
      }, approvedAgents);
    },

    async readInventory() {
      checkDeadline();

      const inventory =
        await readWazuhAgentInventory(
          config.inventory
        );

      return normalizeResponseInventory(inventory);
    }
  });
}

export async function runRealResponsePreview(
  input: unknown,
  config: ProviderConfig,
  principal: Principal
) {
  const started = Date.now();

  let result;

  try {
    const provider = createResponseProvider(
      config,
      principal
    );

    const handle = createRealPreviewHandler(
      provider
    );

    result = await handle(input, principal);

    const policy = createSecurityPolicy(
      config.policy,
      principal,
      Date.now()
    );

    if (!policy.ok && result.body.ok) {
      throw new Error("POLICY_EXPIRED");
    }

    if (Date.now() - started > 45000) {
      throw new Error("PREVIEW_DEADLINE_EXCEEDED");
    }

  } catch {
    result = {
      status: 503,
      body: {
        ok: false,
        reason: "PREVIEW_UNAVAILABLE",
        mode: "real-alert-preview",
        preview_only: true,
        dispatch_allowed: false,
        automated_response_allowed: false
      }
    };
  }

  console.info(JSON.stringify({
    audit_type: "nexus_response_preview",
    timestamp: new Date().toISOString(),
    result: result.body.ok === true
      ? "allowed_preview"
      : "denied_preview",
    http_status: result.status,
    duration_ms: Date.now() - started,
    preview_only: true,
    dispatch_allowed: false,
    automated_response_allowed: false
  }));

  return result;
}
