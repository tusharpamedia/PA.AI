import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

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

type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: NextRequest, context: Context) {
  const { path } = await context.params;
  const backend = process.env.BACKEND_ORIGIN || "http://127.0.0.1:8000";
  const incoming = new URL(request.url);
  const parts = (path || []).filter(Boolean);
  const target = `${backend}/api/${parts.join("/")}/${incoming.search}`;
  const headers = new Headers();
  request.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) {
      headers.set(key, value);
    }
  });
  const init: RequestInit = {
    method: request.method,
    headers,
    redirect: "manual",
    cache: "no-store",
  };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = new Uint8Array(await request.arrayBuffer());
  }
  let response: Response | null = null;
  const attempts = request.method === "GET" || request.method === "HEAD" ? 3 : 1;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try {
      response = await fetch(target, init);
      if (response.status < 500 || attempt === attempts - 1) break;
    } catch {
      response = null;
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
  if (!response) {
    return Response.json(
      { detail: "The desk is waking up. Wait a moment and try again.", errors: {} },
      { status: 503 },
    );
  }
  const outgoing = new Headers();
  response.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (lower === "set-cookie" || HOP_BY_HOP.has(lower)) {
      return;
    }
    outgoing.set(key, value);
  });
  const cookies = typeof response.headers.getSetCookie === "function" ? response.headers.getSetCookie() : [];
  for (const cookie of cookies) {
    outgoing.append("set-cookie", cookie);
  }
  const status = response.status;
  const body = status === 204 || status === 205 || status === 304 ? null : await response.arrayBuffer();
  const contentType = response.headers.get("content-type") || "";
  if (status >= 500 && !contentType.includes("json")) {
    return Response.json(
      { detail: "The desk is waking up. Wait a moment and try again.", errors: {} },
      { status: 503 },
    );
  }
  return new Response(body, {
    status,
    headers: outgoing,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
export const PUT = proxy;
export const DELETE = proxy;
