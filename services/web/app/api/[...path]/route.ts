import type { NextRequest } from "next/server";
import { forwardCookie } from "../../../lib/auth-server";

const resources = new Set([
  "employees",
  "cameras",
  "departments",
  "areas",
  "events",
  "reports",
  "settings",
  "media",
]);
type Context = { params: Promise<{ path: string[] }> };

async function forward(request: NextRequest, context: Context) {
  const { path } = await context.params;
  if (
    !resources.has(path[0]) ||
    !path.every((part) => /^[a-zA-Z0-9_-]+$/.test(part))
  ) {
    return new Response(null, { status: 404 });
  }
  const url = new URL(
    "/" + path.join("/"),
    process.env.API_ORIGIN ?? "http://127.0.0.1:8000",
  );
  url.search = request.nextUrl.search;
  const headers = new Headers();
  forwardCookie(
    headers,
    "access_token",
    request.cookies.get("access_token")?.value,
  );
  for (const key of ["origin", "content-type", "x-csrf-protection"]) {
    const value = request.headers.get(key);
    if (value) headers.set(key, value);
  }
  try {
    const init: RequestInit & { duplex: "half" } = {
      method: request.method,
      headers,
      body: request.body,
      duplex: "half",
      cache: "no-store",
      redirect: "error",
      signal: request.signal,
    };
    const upstream = await fetch(url, init);
    const output = new Headers({
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
    });
    for (const key of ["content-type", "content-disposition"]) {
      const value = upstream.headers.get(key);
      if (value) output.set(key, value);
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: output,
    });
  } catch {
    return Response.json(
      { detail: "The API is unavailable." },
      { status: 502 },
    );
  }
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;
