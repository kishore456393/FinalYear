import type { NextRequest } from "next/server";

import { authCookie, callAuthApi, forwardCookie, isAuthAction } from "../../../lib/auth-server";

type Context = { params: Promise<{ action: string }> };

async function forward(request: NextRequest, { params }: Context): Promise<Response> {
  const { action } = await params;
  const headers = new Headers({ "Cache-Control": "no-store" });
  if (!isAuthAction(action) || (action !== "setup" && (action === "session") !== (request.method === "GET"))) {
    return new Response(null, { status: 404, headers });
  }

  const upstream = new Headers();
  const cookie = authCookie(action);
  if (cookie) forwardCookie(upstream, cookie, request.cookies.get(cookie)?.value);
  for (const key of ["Origin", "X-CSRF-Protection", "Content-Type"]) {
    const value = request.headers.get(key);
    if (value !== null) upstream.set(key, value);
  }

  const body = action === "login" || (action === "setup" && request.method === "POST") ? await request.text() : undefined;
  const result = await callAuthApi(action, upstream, body, request.method as "GET" | "POST");
  if (!result) return new Response(null, { status: 502, headers });

  if (result.status === 204) {
    for (const cookie of result.headers.getSetCookie()) headers.append("Set-Cookie", cookie);
  }
  const retryAfter = result.headers.get("Retry-After");
  if (retryAfter) headers.set("Retry-After", retryAfter);
  return new Response(null, { status: result.status, headers });
}

export const GET = forward;
export const POST = forward;
