import { test } from "node:test";
import assert from "node:assert/strict";
import { matches, message, testAlert, cleanPrefs } from "../worker/notify_core.js";
import { hmacOk } from "../worker/notify.js";

test("prefs drop unknown voivodeships", () => {
  assert.deepEqual(cleanPrefs({ voivodeships: ["mazowieckie", "x"], drills: 1 }), {
    voivodeships: ["mazowieckie"], drills: true,
  });
});

test("test alerts match every subscriber and say TEST", () => {
  const a = testAlert("2026-11-22T08:00:00+01:00");
  assert.equal(a.test, true);
  assert.match(a.title, /^TEST/);
  assert.equal(matches({ voivodeships: ["pomorskie"], drills: false }, a), true);
  assert.match(message(a, "test")[0], /^TEST/);
});

test("HMAC accepts the poller signature and rejects a wrong one", async () => {
  const body = "{\"ok\":true}";
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode("s3cret"), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = [...new Uint8Array(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body)))]
    .map((b) => b.toString(16).padStart(2, "0")).join("");
  assert.equal(await hmacOk("s3cret", body, sig), true);
  assert.equal(await hmacOk("s3cret", body, "00"), false);
});
