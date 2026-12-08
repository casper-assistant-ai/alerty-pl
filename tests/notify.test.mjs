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
// link: the link the service answers to /telegram/link, or a function that answers every other request (the stub
// gives it the init and the URL).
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
    if (typeof link === "function") return link(init, u);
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
// silent(init): a request the service takes and never answers; it ends when the page's own signal aborts, which
// lastSignal keeps for the test
let lastSignal;
const silent = (init) => new Promise((_, bad) => {
  const signal = init && init.signal;
  if (!signal) return bad(new Error("the page gave this request no wait"));
  lastSignal = signal;
  signal.addEventListener("abort", () => bad(new DOMException("The operation was aborted.", "TimeoutError")));
});
// the stub's answer to a request of the page's: it carries the page's wait, or the stub refuses it
const cut = (init) => { assert.ok(init && init.signal instanceof AbortSignal, "the request carries the page's wait"); return silent(init); };
// AbortSignal.timeout at 20 ms for as long as run goes on (the page asks for a signal when a request starts)
async function quickly(run) {
  const real = AbortSignal.timeout;
  AbortSignal.timeout = (ms) => real(Math.min(ms, 20));
  try { return await run(); } finally { AbortSignal.timeout = real; }
}
test("a /config that stays silent is given up after the wait: the page says the service is down, binds no button and disables the three channels' controls", async () => {
  const el = await quickly(async () => {
    const p = await page("https://t.me/alerty_pl_bot?start=abc", true, cut);
    await new Promise((ok) => setTimeout(ok, 60));
    return p.el;
  });
  assert.equal(lastSignal.aborted, true, "the page's wait, not the stub's, ended the silence");
  for (const id of ["#tg-out", "#mail-out", "#push-out"]) assert.equal(el(id).textContent, "notif.down", id);
  assert.equal(el("#tg-go").on.click, undefined, "the Telegram button is bound to nothing");
  assert.equal(el("#mail-form").on.submit, undefined, "the e-mail form is bound to nothing");
  assert.equal(el("#push-go").on.click, undefined, "the push button is bound to nothing");
  // #271: an enabled «Otwórz bota» did nothing at all and the e-mail form reloaded the page; nothing is bound, so
  // the controls no longer look ready
  for (const id of ["#tg-go", "#mail", "#mail-go", "#push-go"]) assert.equal(el(id).disabled, true, `${id} is disabled`);
});

// #271: a service that takes a POST and answers nothing held the click for good: no word to the visitor, and the
// window the Telegram button opened stayed blank. The POST carries a wait of its own, and a wait that ended reads
// as a service that is down; the service's own words still read as a failure.
test("a POST the service never answers is given up after its wait: the window is closed and the page says the service is down", async () => {
  const asked = [];
  await quickly(async () => {
    const { el, opened, navigated } = await page((init, url) => { asked.push(url); return cut(init); });
    await el("#tg-go").on.click();
    assert.match(asked[0], /\/telegram\/link$/);
    assert.equal(opened.location, "", "no link was followed");
    assert.equal(navigated.href, "", "the page itself stays");
    assert.equal(opened.closed, true, "the window the button opened is closed");
    assert.equal(el("#tg-out").textContent, "notif.down");
    await el("#mail-form").on.submit({ preventDefault() {} });
    assert.match(asked[1], /\/email\/subscribe$/);
    assert.equal(el("#mail-out").textContent, "notif.down");
  });
  assert.equal(lastSignal.aborted, true, "each POST was ended by the page's wait");
});

// only the end of the page's wait reads as a service that is down: a failure with its own words (here one the browser
// names AbortError) still reaches the visitor as they are
test("a failure that is not the page's wait keeps its own words", async () => {
  const { el, opened } = await page(() => Promise.reject(new DOMException("The operation was aborted.", "AbortError")));
  await el("#tg-go").on.click();
  assert.equal(opened.closed, true, "the window the button opened is closed");
  assert.equal(el("#tg-out").textContent, "notif.fail The operation was aborted.");
});
