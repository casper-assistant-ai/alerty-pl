// Node test for docs/sw.js — the Web Push service worker (no npm, just node:test and node:assert).
// CI runs it with node --test tests/*.test.mjs and through tests/test_sw_js.py; alone: node --test tests/sw.test.mjs
import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert/strict";

const src = readFileSync(new URL("../docs/sw.js", import.meta.url), "utf8");

// The script registers listeners on self. We provide a stub self that records the listeners
// and lets us invoke them with fake events.
function makeSelf() {
  const listeners = new Map();
  const clients = {
    matchAll: () => Promise.resolve([]),
    openWindow: (url) => { clients.lastOpened = url; return Promise.resolve(); },
    claim: () => Promise.resolve(),
  };
  const registration = {
    showNotification: (title, options) => {
      registration.lastNotification = { title, options };
      return Promise.resolve({ close: () => {} });
    },
  };
  const self = {
    skipWaiting: () => {},
    addEventListener: (type, fn) => { listeners.set(type, fn); },
    clients,
    registration,
    waitUntil: (p) => Promise.resolve(p),
  };
  return { self, listeners, clients, registration };
}

test("push event: JSON payload shows title/body/tag/url with requireInteraction: true and broadcasts to clients", async () => {
  const { self, listeners, clients, registration } = makeSelf();
  let broadcast = null;
  clients.matchAll = () => Promise.resolve([{ postMessage: (m) => { broadcast = m; } }]);

  // Evaluate the SW code with our stub self
  new Function("self", src)(self);

  const pushEvent = {
    data: { json: () => ({ title: "Test Alert", body: "Test body", tag: "test-tag", url: "https://example.com/alert" }) },
    waitUntil: (p) => Promise.resolve(p),
  };
  await listeners.get("push")(pushEvent);

  assert.equal(registration.lastNotification.title, "Test Alert");
  assert.equal(registration.lastNotification.options.body, "Test body");
  assert.equal(registration.lastNotification.options.tag, "test-tag");
  assert.equal(registration.lastNotification.options.data.url, "https://example.com/alert");
  assert.equal(registration.lastNotification.options.requireInteraction, true);
  assert.ok(broadcast);
  assert.equal(broadcast.type, "push");
  assert.equal(broadcast.payload.title, "Test Alert");
});

test("push event: kind=test sets requireInteraction: false", async () => {
  const { self, listeners, clients, registration } = makeSelf();
  clients.matchAll = () => Promise.resolve([]);

  new Function("self", src)(self);

  const pushEvent = {
    data: { json: () => ({ title: "Test", kind: "test" }) },
    waitUntil: (p) => Promise.resolve(p),
  };
  await listeners.get("push")(pushEvent);

  assert.equal(registration.lastNotification.options.requireInteraction, false);
});

test("push notification: no icon or badge — the retired service's icon.svg is not requested", async () => {
  const { self, listeners, clients, registration } = makeSelf();
  clients.matchAll = () => Promise.resolve([]);

  new Function("self", src)(self);

  const pushEvent = {
    data: { json: () => ({ title: "Alert", body: "body" }) },
    waitUntil: (p) => Promise.resolve(p),
  };
  await listeners.get("push")(pushEvent);

  assert.equal(registration.lastNotification.options.icon, undefined);
  assert.equal(registration.lastNotification.options.badge, undefined);
});

test("push event: invalid JSON falls back to title 'Alert RCB' and e.data.text()", async () => {
  const { self, listeners, clients, registration } = makeSelf();
  clients.matchAll = () => Promise.resolve([]);

  new Function("self", src)(self);

  const pushEvent = {
    data: { json: () => { throw new Error("not JSON"); }, text: () => "fallback body" },
    waitUntil: (p) => Promise.resolve(p),
  };
  await listeners.get("push")(pushEvent);

  assert.equal(registration.lastNotification.title, "Alert RCB");
  assert.equal(registration.lastNotification.options.body, "fallback body");
});

test("notificationclick: closes notification and opens relative or https URL", async () => {
  const { self, listeners, clients } = makeSelf();

  new Function("self", src)(self);

  // Test relative URL
  clients.lastOpened = null;
  const clickEvent1 = {
    notification: { close: () => {}, data: { url: "./relative.html" } },
    waitUntil: (p) => Promise.resolve(p),
  };
  await listeners.get("notificationclick")(clickEvent1);
  assert.equal(clients.lastOpened, "./relative.html");

  // Test https URL
  clients.lastOpened = null;
  const clickEvent2 = {
    notification: { close: () => {}, data: { url: "https://example.com/page" } },
    waitUntil: (p) => Promise.resolve(p),
  };
  await listeners.get("notificationclick")(clickEvent2);
  assert.equal(clients.lastOpened, "https://example.com/page");

  // Test default (no data.url) falls back to ./
  clients.lastOpened = null;
  const clickEvent3 = {
    notification: { close: () => {}, data: {} },
    waitUntil: (p) => Promise.resolve(p),
  };
  await listeners.get("notificationclick")(clickEvent3);
  assert.equal(clients.lastOpened, "./");
});

test("notificationclick: javascript:, data:, vbscript: and leading-whitespace/control variants fall back to ./", async () => {
  const { self, listeners, clients } = makeSelf();

  new Function("self", src)(self);

  const badUrls = [
    "javascript:alert(1)",
    "  javascript:alert(1)",
    "\tjavascript:alert(1)",
    "\x01javascript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "  data:text/html,x",
    "\tvbscript:msgbox(1)",
    "\x01vbscript:msgbox(1)",
    "vbscript:msgbox(1)",
  ];

  for (const badUrl of badUrls) {
    clients.lastOpened = null;
    const clickEvent = {
      notification: { close: () => {}, data: { url: badUrl } },
      waitUntil: (p) => Promise.resolve(p),
    };
    await listeners.get("notificationclick")(clickEvent);
    assert.equal(clients.lastOpened, "./", `Expected fallback for ${JSON.stringify(badUrl)}`);
  }
});

test("notificationclick: non-https absolute schemes (http:, ftp:, etc.) fall back to ./", async () => {
  const { self, listeners, clients } = makeSelf();

  new Function("self", src)(self);

  const nonHttpsUrls = [
    "http://example.com",
    "  http://example.com",
    "ftp://example.com",
    "mailto:test@example.com",
    "tel:+123456789",
  ];

  for (const badUrl of nonHttpsUrls) {
    clients.lastOpened = null;
    const clickEvent = {
      notification: { close: () => {}, data: { url: badUrl } },
      waitUntil: (p) => Promise.resolve(p),
    };
    await listeners.get("notificationclick")(clickEvent);
    assert.equal(clients.lastOpened, "./", `Expected fallback for ${JSON.stringify(badUrl)}`);
  }
});
