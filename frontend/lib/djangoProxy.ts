import { NextRequest } from "next/server";

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailers",
  "transfer-encoding",
  "upgrade",
  "host",
  "content-length",
]);

function backendOrigin(): string {
  return (process.env.BACKEND_ORIGIN || "http://127.0.0.1:8000").replace(/\/$/, "");
}

/** Keep the browser on this site when Django redirects to its own host. */
export function publicLocation(location: string, backend: string, incoming: URL): string {
  if (location.startsWith("/")) return location;
  const backendUrl = new URL(backend);
  try {
    const parsed = new URL(location);
    if (parsed.host === backendUrl.host) {
      return `${parsed.pathname}${parsed.search}`;
    }
  } catch {
    return location;
  }
  if (location.startsWith(backend)) {
    return location.slice(backend.length) || "/";
  }
  return location;
}

export async function proxyDjango(request: NextRequest): Promise<Response> {
  const backend = backendOrigin();
  const incoming = new URL(request.url);
  const target = `${backend}${incoming.pathname}${incoming.search}`;
  const headers = new Headers();
  request.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) headers.set(key, value);
  });
  headers.set("x-paai-proxy", "1");
  headers.set("x-forwarded-host", incoming.host);
  headers.set("x-forwarded-proto", incoming.protocol.replace(":", ""));

  const init: RequestInit = {
    method: request.method,
    headers,
    redirect: "manual",
    cache: "no-store",
  };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = new Uint8Array(await request.arrayBuffer());
  }

  const response = await fetch(target, init);
  const outgoing = new Headers();
  response.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (lower === "set-cookie" || HOP_BY_HOP.has(lower)) return;
    if (lower === "location") {
      outgoing.set(key, publicLocation(value, backend, incoming));
      return;
    }
    outgoing.set(key, value);
  });
  const cookies = typeof response.headers.getSetCookie === "function" ? response.headers.getSetCookie() : [];
  for (const cookie of cookies) outgoing.append("set-cookie", cookie);

  const status = response.status;
  const body = status === 204 || status === 205 || status === 304 ? null : await response.arrayBuffer();
  return new Response(body, { status, headers: outgoing });
}
