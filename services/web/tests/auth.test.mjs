import assert from "node:assert/strict";
import test from "node:test";

import { authPost, refreshSession } from "../lib/auth-browser.ts";
import { authCookie, callAuthApi, forwardCookie, isAuthAction } from "../lib/auth-server.ts";
import { safeDestination } from "../lib/sections.ts";

test("return destinations stay within the manager dashboard", () => {
  for (const path of ["/overview", "/employees", "/live", "/alerts", "/reports"]) {
    assert.equal(safeDestination(path), path);
  }
  for (const invalid of ["//example.test", "/%2e%2e/auth/login", "/login", ["/reports"], undefined]) {
    assert.equal(safeDestination(invalid), "/overview");
  }
});

test("each API action forwards only its own cookie", () => {
  assert.equal(authCookie("login"), undefined);
  assert.equal(authCookie("session"), "access_token");
  assert.equal(authCookie("logout"), "access_token");
  assert.equal(authCookie("refresh"), "refresh_token");
  assert.equal(isAuthAction("session"), true);
  assert.equal(isAuthAction("../events"), false);

  const headers = new Headers();
  forwardCookie(headers, "access_token", "bad; refresh_token=unexpected");
  assert.equal(headers.has("Cookie"), false);
  forwardCookie(headers, "access_token", "example.access.value");
  assert.equal(headers.get("Cookie"), "access_token=example.access.value");
});

test("the session check is uncached and refuses backend redirects", async (context) => {
  context.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url.pathname, "/auth/session");
    assert.equal(options.method, "GET");
    assert.equal(options.cache, "no-store");
    assert.equal(options.redirect, "error");
    return new Response(null, { status: 200 });
  });
  assert.equal((await callAuthApi("session", new Headers()))?.status, 200);
});

test("browser auth writes use the CSRF header and same-origin cookies", async (context) => {
  context.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "/auth/logout");
    assert.equal(options.method, "POST");
    assert.equal(options.credentials, "same-origin");
    assert.equal(options.headers["X-CSRF-Protection"], "1");
    return new Response(null, { status: 204 });
  });
  assert.equal(await authPost("logout"), 204);
});

test("overlapping refresh calls share one request", async (context) => {
  let requests = 0;
  Object.defineProperty(globalThis.navigator, "locks", {
    configurable: true,
    value: { request: async (_name, callback) => callback() },
  });
  context.after(() => { delete globalThis.navigator.locks; });
  context.mock.method(globalThis, "fetch", async (url) => {
    if (url === "/auth/session") return new Response(null, { status: 401 });
    assert.equal(url, "/auth/refresh");
    requests += 1;
    return new Response(null, { status: 204 });
  });

  assert.deepEqual(await Promise.all([refreshSession(), refreshSession()]), [204, 204]);
  assert.equal(requests, 1);
});
