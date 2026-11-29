// Node test for docs/notify.js — the Telegram link of the notifications page (no npm, just node:test and node:assert).
// CI runs it with node --test tests/*.test.mjs and through tests/test_notify_js.py; alone: node --test tests/notify.test.mjs
import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert/strict";

const src = readFileSync(new URL("../docs/notify.js", import.meta.url), "utf8");

// #285 (hardening 1 of security audit #146): the page follows the link the live service answers to /telegram/link,
// and only an https page may be followed: a script or a data URL there would run in the site's origin. The script is
// a plain one that runs main() at once, so the page is handed to new Function as its globals: an element for every
// selector that remembers its listeners, and a service with a Telegram bot that answers the link given here.
// popup false: the browser refused the window the button opens, so the page itself would have to go to the link.
// config: what the service answers to /config (the stub gets the request's init, for its signal).
const configAnswer = () => Promise.resolve({ ok: true, json: async () => ({ telegram_bot: "alerty_pl_bot", email: true, vapid_public_key: "" }) });
async function page(link, popup = true, config = configAnswer) {
  const els = new Map();
  const el = (s) => {
    if (!els.has(s)) {
      els.set(s, { textContent: "", checked: false, disabled: false, placeholder: "", on: {}, attrs: {}, classList: { toggle() {} },
        setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(type, fn) { this.on[type] = fn; }, append() {} });
    }
    return els.get(s);
  };
  const opened = { location: "", closed: false, close() { this.closed = true; } }; // the window window.open gave
  const navigated = { href: "" }; // the page itself
  const RCB = { API: "https://alerty.example/api", VOIV: { dolnoslaskie: "dolnośląskie" }, $: el, h: () => ({}), strip() {},
    t: (key, params) => (params && params.msg ? `${key} ${params.msg}` : key) };
  const fetch = (url, init) => {
    const u = String(url);
    if (u.endsWith("/config")) return config(init);
    assert.ok(u.endsWith("/telegram/link"), u);
    return Promise.resolve({ ok: true, json: async () => ({ url: link }) });
  };
  new Function("document", "window", "localStorage", "navigator", "location", "fetch", "RCB", src)(
    { querySelector: () => null, querySelectorAll: () => [] }, { open: () => (popup ? opened : null) },
    { getItem: () => null, setItem() {} }, {}, navigated, fetch, RCB);
  await new Promise((ok) => setImmediate(ok)); // main() awaits /config, then binds the buttons
  return { el, opened, navigated };
}

test("an https Telegram link is opened in the window the button opened", async () => {
  const link = "https://t.me/alerty_pl_bot?start=abc";
  const { el, opened, navigated } = await page(link);
  await el("#tg-go").on.click();
  assert.equal(opened.location, link);
  assert.equal(navigated.href, "", "the page itself stays");
  assert.equal(opened.closed, false);
  assert.equal(el("#tg-out").textContent, "notif.tg.start");
});

test("without a window, an https Telegram link is opened by the page itself", async () => {
  const link = "https://t.me/alerty_pl_bot?start=abc";
  const { el, navigated } = await page(link, false);
  await el("#tg-go").on.click();
  assert.equal(navigated.href, link);
  assert.equal(el("#tg-out").textContent, "notif.tg.start");
});

test("a link over http:, a script or a data URL, or no URL at all, is not followed: the window closes and the page says why", async () => {
  const refused = [["http://t.me/alerty_pl_bot?start=abc", "not https"], ["javascript:alert(1)", "not https"],
    ["data:text/html,<script>alert(1)</script>", "not https"], ["//t.me/alerty_pl_bot?start=abc", "Invalid URL"],
    ["nie jest adresem", "Invalid URL"]];
  for (const popup of [true, false]) {
    for (const [link, why] of refused) {
      const { el, opened, navigated } = await page(link, popup);
      await el("#tg-go").on.click();
      assert.equal(opened.location, "", `${link} (popup ${popup})`);
      assert.equal(navigated.href, "", `${link} (popup ${popup})`);
      assert.equal(opened.closed, popup, `${link} (popup ${popup}): only a window that was opened is closed`);
      assert.match(el("#tg-out").textContent, new RegExp(`^notif\\.fail .*${why}$`), link);
    }
  }
});

// #271: a service that stays silent on /config (the request was still pending when the Site check ran) used to hold
// the page for good: main() awaited it with no wait, so no button was bound and the visitor got no word. The page gives
// /config the wait of the strip's own request (liveData() in common.js) and its catch says the service is down.
// The page's wait is cut to 20 ms here, as in tests/common.test.mjs; like fetch, the stub gives up when the signal does.
test("a /config that stays silent is given up after the wait: the page says the service is down and binds no button", async () => {
  let signal;
  const silent = (init) => new Promise((_, bad) => {
    signal = init && init.signal;
    if (!signal) return bad(new Error("the page gave this request no wait"));
    signal.addEventListener("abort", () => bad(new DOMException("The operation was aborted.", "TimeoutError")));
  });
  const real = AbortSignal.timeout;
  AbortSignal.timeout = (ms) => real(Math.min(ms, 20)); // main() asks for the signal at once, before its first await
  let el;
  try { ({ el } = await page("https://t.me/alerty_pl_bot?start=abc", true, silent)); } finally { AbortSignal.timeout = real; }
  await new Promise((ok) => setTimeout(ok, 60));
  assert.ok(signal instanceof AbortSignal, "the request for /config carries the page's wait");
  assert.equal(signal.aborted, true, "the page's wait, not the stub's, ended the silence");
  for (const id of ["#tg-out", "#mail-out", "#push-out"]) assert.equal(el(id).textContent, "notif.down", id);
  assert.equal(el("#tg-go").on.click, undefined, "the Telegram button is bound to nothing");
  assert.equal(el("#mail-form").on.submit, undefined, "the e-mail form is bound to nothing");
  assert.equal(el("#push-go").on.click, undefined, "the push button is bound to nothing");
});
