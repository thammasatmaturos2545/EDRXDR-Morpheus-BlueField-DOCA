
const allowed = new Set([
  "/api/v1/snapshot",
  "/api/nexus/v1/snapshot",
  "/api/nexus/v1/overview-totals",
  "/api/nexus/v1/history",
  "/api/nexus/v1/threat-detections"
]);

export async function readProduction(
  request: Request,
  path: string
) {
  const host = request.headers.get("host");

  if (
    request.method !== "GET" ||
    !allowed.has(path) ||
    !["127.0.0.1:3187", "127.0.0.1:13187", "localhost:13187"].includes(host || "")
  ) {
    return Response.json(
      {error: "DEV_REQUEST_DENIED"},
      {status: 403}
    );
  }

  const url = new URL(path, "http://127.0.0.1:3006");
  url.search = new URL(request.url).search;

  const headers = new Headers({
    Accept: "application/json"
  });

  const auth = request.headers.get("authorization");

  if (auth) {
    headers.set("Authorization", auth);
  }

  try {
    const upstream = await fetch(url, {
      method: "GET",
      headers,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(20000)
    });

    const output = new Headers({
      "Cache-Control": "no-store",
      "X-Nexus-Mode": "dev-read-only"
    });

    for (const key of [
      "content-type",
      "www-authenticate"
    ]) {
      const value = upstream.headers.get(key);
      if (value) output.set(key, value);
    }

    return new Response(upstream.body, {
      status: upstream.status,
      headers: output
    });

  } catch {
    return Response.json(
      {error: "READ_ONLY_DATA_UNAVAILABLE"},
      {status: 503}
    );
  }
}
