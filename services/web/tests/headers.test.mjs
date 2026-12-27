import test from "node:test";
import assert from "node:assert/strict";
import config from "../next.config.mjs";

test("dashboard blocks embedding and permits same-origin camera capture", async () => {
  const rules = await config.headers();
  const rule = rules.find(({ source }) => source === "/:path*");
  const headers = Object.fromEntries(rule.headers.map(({ key, value }) => [key, value]));
  assert.match(headers["Content-Security-Policy"], /frame-ancestors 'none'/);
  assert.equal(headers["Referrer-Policy"], "no-referrer");
  assert.equal(headers["X-Content-Type-Options"], "nosniff");
  assert.match(headers["Permissions-Policy"], /camera=\(self\)/);
});
