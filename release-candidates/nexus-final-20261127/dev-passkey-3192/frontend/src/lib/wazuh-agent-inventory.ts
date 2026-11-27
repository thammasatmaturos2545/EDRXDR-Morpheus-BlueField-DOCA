type InventorySettings = {
  url?: string;
  user?: string;
  password?: string;
};

type InventoryResult =
  | { status: "available"; agents: unknown[] }
  | { status: "unconfigured" | "unavailable" };

const PAGE_SIZE = 500;
const MAX_AGENTS = 10_000;
const FIELDS = "id,name,ip,os.name,os.version,status,lastKeepAlive,version";

export async function readWazuhAgentInventory(
  settings: InventorySettings,
  fetcher: typeof fetch = fetch,
): Promise<InventoryResult> {
  const { url, user, password } = settings;
  if (!url && !user && !password) return { status: "unconfigured" };
  if (!url || !user || !password || user.includes(":")) return { status: "unavailable" };

  try {
    const origin = new URL(url);
    if (origin.protocol !== "https:" || origin.username || origin.password ||
        origin.pathname !== "/" || origin.search || origin.hash) {
      return { status: "unavailable" };
    }

    const options = {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    } as const;
    const basic = Buffer.from(`${user}:${password}`).toString("base64");
    const auth = await fetcher(new URL("/security/user/authenticate?raw=true", origin), {
      ...options, method: "POST", headers: { Authorization: `Basic ${basic}` },
    });
    if (!auth.ok) return { status: "unavailable" };
    const token = (await auth.text()).trim();
    if (token.length > 8192 || !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token)) {
      return { status: "unavailable" };
    }

    const agents: unknown[] = [];
    const ids = new Set<string>();
    let total: number | undefined;
    while (true) {
      const page = new URL("/agents", origin);
      page.search = new URLSearchParams({
        select: FIELDS, sort: "+id", limit: String(PAGE_SIZE), offset: String(agents.length),
      }).toString();
      const response = await fetcher(page, {
        ...options, headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
      });
      if (!response.ok) return { status: "unavailable" };
      const body = await response.json();
      const data = body?.data;
      const items = data?.affected_items;
      const count: unknown = data?.total_affected_items;
      if (body?.error !== 0 || data?.total_failed_items !== 0 ||
          typeof count !== "number" || !Number.isInteger(count) || count < 0 || count > MAX_AGENTS ||
          (total !== undefined && total !== count) || !Array.isArray(items) ||
          items.length !== Math.min(PAGE_SIZE, count - agents.length)) {
        return { status: "unavailable" };
      }
      total = count;
      for (const agent of items) {
        if (typeof agent?.id !== "string" || !/^\d{3,}$/.test(agent.id) || ids.has(agent.id) ||
            typeof agent.name !== "string" || !agent.name.trim() || agent.name.length > 160) {
          return { status: "unavailable" };
        }
        ids.add(agent.id);
        agents.push(agent);
      }
      if (agents.length === total) return { status: "available", agents };
    }
  } catch {
    return { status: "unavailable" };
  }
}
