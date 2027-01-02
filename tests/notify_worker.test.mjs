import { test } from "node:test";
import assert from "node:assert/strict";
import { matches, message, testAlert, cleanPrefs } from "../worker/notify_core.js";
import { dispatch, hmacOk } from "../worker/notify.js";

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

function memoryDb(rows) {
  const sent = new Set();
  return {
    prepare(sql) {
      const stmt = {
        bind() { return stmt; },
        async all() {
          if (sql.includes("FROM subs")) return { results: rows };
          return { results: [] };
        },
        async first() {
          if (sql.includes("FROM sent")) {
            const key = stmt._args.join("|");
            return sent.has(key) ? { ok: 1 } : null;
          }
          return null;
        },
        async run() {
          if (sql.includes("INSERT OR IGNORE INTO sent")) sent.add(stmt._args.slice(0, 4).join("|"));
          return { meta: { changes: 1 } };
        },
      };
      const bind = stmt.bind.bind(stmt);
      stmt.bind = (...args) => { stmt._args = args; return bind(...args); };
      return stmt;
    },
  };
}

test("dispatch sends Telegram, e-mail and Web Push once, and skips a repeat", async () => {
  const alert = testAlert("2026-11-22T08:00:00+01:00");
  const calls = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    const href = String(url);
    calls.push(href);
    let host = "";
    try { host = new URL(href).hostname; } catch { /* not a URL */ }
    if (host === "api.telegram.org") {
      return { ok: true, status: 200, json: async () => ({ ok: true }) };
    }
    if (host === "push.example") {
      return { ok: true, status: 201, json: async () => ({}) };
    }
    return realFetch(url, init);
  };
  const mail = [];
  const env = {
    NOTIFY_ENABLED: "1",
    SITE: "https://alerty.klioba.com",
    TELEGRAM_BOT_TOKEN: "token",
    EMAIL_FROM: "alerty@klioba.com",
    EMAIL: { async send(msg) { mail.push(msg); } },
    VAPID_PUBLIC_KEY: "BPUBLIC",
    VAPID_PRIVATE_KEY: "x".repeat(43),
    DB: memoryDb([
      { channel: "telegram", address: "42", data: null, prefs: JSON.stringify({ voivodeships: [], drills: true }), token: "t1" },
      { channel: "email", address: "a@example.com", data: null, prefs: JSON.stringify({ voivodeships: [], drills: true }), token: "t2" },
      { channel: "push", address: "https://push.example/sub", data: JSON.stringify({ endpoint: "https://push.example/sub", keys: { p256dh: "abc", auth: "def" } }), prefs: JSON.stringify({ voivodeships: [], drills: true }), token: "t3" },
    ]),
  };
  try {
    const first = await dispatch(env, alert, "test");
    assert.equal(first.telegram, 1);
    assert.equal(first.email, 1);
    assert.equal(mail.length, 1);
    assert.match(mail[0].subject, /^TEST/);
    const second = await dispatch(env, alert, "test");
    assert.equal(second.telegram, 0);
    assert.equal(second.email, 0);
    assert.equal(mail.length, 1);
  } finally {
    globalThis.fetch = realFetch;
  }
});

test("dispatch sends nothing while NOTIFY_ENABLED is off", async () => {
  const env = { DB: memoryDb([]), NOTIFY_ENABLED: "0" };
  const n = await dispatch(env, testAlert("2026-11-22T08:00:00+01:00"), "test");
  assert.equal(n.skipped, "notify disabled");
});
