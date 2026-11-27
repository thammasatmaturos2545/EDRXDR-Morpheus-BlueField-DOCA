type WazuhStatus = "active" | "disconnected" | "pending" | "never_connected";

export type ObservedEndpoint = {
  id: string;
  agent_id: string;
  host: string;
  ip: string;
  os: string;
  status: "online" | "offline" | "unknown";
  wazuh_status?: WazuhStatus;
  last_check_in?: string | null;
  risk: null;
  last_seen: string | null;
  department: string;
  user: string;
  agent_version: string;
};

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function timestamp(value: unknown): string | null {
  const raw = text(value);
  if (!raw) return null;

  // Wazuh commonly uses timezone offsets such as +0000.
  const normalized = raw.replace(
    /([+-]\d{2})(\d{2})$/,
    "$1:$2"
  );

  const ms = Date.parse(normalized);
  return Number.isFinite(ms)
    ? new Date(ms).toISOString()
    : null;
}

export function buildObservedEndpoints(
  rows: unknown
): ObservedEndpoint[] {
  if (!Array.isArray(rows)) return [];

  const found = new Map<string, ObservedEndpoint>();

  for (const row of rows) {
    if (!row || typeof row !== "object" || Array.isArray(row)) {
      continue;
    }

    const r = row as Record<string, unknown>;
    const agentId = text(r.agent_id);

    // Exclude manager-local ID 000 and rows without a valid ID.
    if (!/^\d{3}$/.test(agentId) || agentId === "000") {
      continue;
    }

    const host = text(r.agent_name);
    if (!host) continue;

    const ip = text(r.agent_ip);
    const seen = timestamp(r.timestamp ?? r["@timestamp"]);
    const existing = found.get(agentId);

    if (!existing) {
      found.set(agentId, {
        id: `wazuh-agent-${agentId}`,
        agent_id: agentId,
        host,
        ip: ip || "Unknown",
        os: "Unknown",
        status: "unknown",
        risk: null,
        last_seen: seen,
        department: "Not provided",
        user: "Not provided",
        agent_version: "Not provided",
      });
      continue;
    }

    // Preserve the most recent observed information per Agent ID.
    if (seen && (!existing.last_seen || seen > existing.last_seen)) {
      existing.last_seen = seen;
      existing.host = host;
      if (ip) existing.ip = ip;
    }
  }

  return [...found.values()].sort((a, b) =>
    a.agent_id.localeCompare(b.agent_id)
  );
}

function object(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {};
}

function wazuhStatus(value: unknown): WazuhStatus | undefined {
  if (value === "active" || value === "disconnected" || value === "pending" || value === "never_connected") {
    return value;
  }
}

export function enrichObservedEndpoints(
  observed: ObservedEndpoint[],
  agents: unknown[],
): ObservedEndpoint[] {
  const found = new Map(observed.map(endpoint => [endpoint.agent_id, endpoint]));
  for (const value of agents) {
    const agent = object(value);
    const id = text(agent.id);
    const host = text(agent.name);
    if (!/^\d{3,}$/.test(id) || id === "000" || !host) continue;

    const previous = found.get(id);
    const os = object(agent.os);
    const status = wazuhStatus(agent.status);
    const ip = text(agent.ip);
    found.set(id, {
      id: `wazuh-agent-${id}`,
      agent_id: id,
      host,
      ip: (ip.toLowerCase() !== "any" && ip) || previous?.ip || "Unknown",
      os: [text(os.name), text(os.version)].filter(Boolean).join(" ") || "Unknown",
      status: status === "active" ? "online" : status === "disconnected" ? "offline" : "unknown",
      wazuh_status: status,
      last_check_in: timestamp(agent.lastKeepAlive),
      risk: null,
      last_seen: previous?.last_seen ?? null,
      department: previous?.department ?? "Not provided",
      user: previous?.user ?? "Not provided",
      agent_version: text(agent.version) || "Not provided",
    });
  }
  return [...found.values()].sort((a, b) => a.agent_id.localeCompare(b.agent_id, "en", { numeric: true }));
}
