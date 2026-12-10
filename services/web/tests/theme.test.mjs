import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import postcss from "postcss";

const css = postcss.parse(readFileSync(new URL("../app/globals.css", import.meta.url), "utf8"));

function luminance(hex) {
  const rgb = hex.slice(1);
  const full = rgb.length === 3 ? [...rgb].map((digit) => digit.repeat(2)).join("") : rgb;
  const channels = full.match(/../g).map((pair) => {
    const value = parseInt(pair, 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}

for (const selector of [":root", '[data-theme="dark"]']) {
  test(`workspace text and status labels retain readable contrast in ${selector}`, () => {
    const colors = new Map();
    for (const scope of new Set([":root", selector])) {
      css.walkRules(scope, (rule) => rule.walkDecls(/^--/, (d) => colors.set(d.prop, d.value)));
    }
    for (const [text, background] of [
      ["ink", "surface"], ["secondary", "canvas"], ["secondary", "inset"],
      ["action-text", "accent"], ["accent", "tint"], ["success", "success-bg"],
      ["warning", "warning-bg"], ["danger", "danger-bg"],
    ]) {
      const a = luminance(colors.get("--" + text));
      const b = luminance(colors.get("--" + background));
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      assert.ok(ratio >= 4.5, `${text} on ${background}: ${ratio.toFixed(2)}`);
    }
  });
}
