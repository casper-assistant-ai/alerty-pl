// Alerty RCB — the notifications page: choose voivodeships, then Telegram, e-mail or Web Push.
// Everything goes to the live service (RCB.API, casper-infra deploy/alerty-api).
// The page texts are in docs/i18n-notify.js (PL / EN / UK); the notifications themselves come from the server.
"use strict";
const { API, VOIV, $, h, strip } = RCB;
const T = (key, params) => RCB.t(key, params);
// After cutover the Worker answers on this origin. GitHub Pages has no such route, so the
// Azure service stays the fallback until the owner switches DNS.
let notifyBase = API;

const KEY = "alerty-prefs";
const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } })();

function prefs() {
  const voivodeships = [...document.querySelectorAll("#areas input:checked")].map((i) => i.value);
  const p = { voivodeships, drills: $("#drills").checked };
  localStorage.setItem(KEY, JSON.stringify(p));
  return p;
}

function say(id, text, err = false) {
  const o = $(id);
  o.textContent = text;
  o.classList.toggle("err", err);
}

// A request of the service has a wait of its own, like the page's other ones: a service that takes the request and
// answers nothing (#271) held the click for good, with the window the Telegram button opened blank. The caller's
// catch then says the service is down. No handler waits on a slow mail server: the confirmation letter goes out
// in the background (server/app.py, email_sub).
const POST_WAIT = 10000;
async function post(path, data) {
  const r = await fetch(notifyBase + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data), signal: AbortSignal.timeout(POST_WAIT) });
  if (!r.ok) throw new Error((await r.text()) || r.status);
  return r.json();
}

// what a failed click tells the visitor: the service's own words, or that it is not answering when the wait of one of
// its requests ended (only AbortSignal.timeout() rejects with a TimeoutError; the page aborts no request itself)
const why = (e) => (e && e.name === "TimeoutError" ? T("notif.down") : T("notif.fail", { msg: e.message }));

// VAPID public key (base64url) -> Uint8Array for pushManager.subscribe
function key(b64) {
  const s = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(s, (c) => c.charCodeAt(0));
}

async function pushState(cfg) {
  const ok = "serviceWorker" in navigator && "PushManager" in window && cfg.vapid_public_key;
  if (!ok) {
    $("#c-push").setAttribute("aria-disabled", "true");
    $("#push-go").disabled = true;
    say("#push-out", T("notif.push.unsupported"));
    return null;
  }
  const reg = await navigator.serviceWorker.register(RCB.sitePath("sw.js"));
  const sub = await reg.pushManager.getSubscription();
  $("#push-off").hidden = !sub;
  $("#push-go").textContent = T(sub ? "notif.push.save" : "notif.push.on");
  if (sub) say("#push-out", T("notif.push.enabled"));
  return reg;
}

async function main() {
  strip();
  $("#mail").placeholder = T("notif.mail.ph");
  const meta = document.querySelector('meta[name="description"]');
  if (meta) meta.content = T("notif.meta");
  const want = new Set(saved.voivodeships || []);
  const areas = $("#areas");
  for (const [id, name] of Object.entries(VOIV)) {
    const i = h("input", { type: "checkbox", value: id });
    i.checked = want.has(id);
    areas.append(h("label", { class: "chk" }, i, h("span", { text: name })));
  }
  $("#drills").checked = !!saved.drills;

  let cfg = {};
  try {
    // With the wait of the strip's own request (liveData() in common.js): a service that stays silent on /config
    // must not hold this page for good, its buttons bound to nothing and no word to the visitor (#271: /config was
    // still pending when the Site check ran). After the wait the catch below says the service is down.
    try {
      const wr = await fetch("/api/v1/notify/config", { cache: "no-store", signal: AbortSignal.timeout(2500) });
      if (wr.ok) {
        notifyBase = "/api/v1/notify";
        cfg = await wr.json();
      }
    } catch (e) { /* Pages has no Worker route */ }
    if (!notifyBase.startsWith("/api/")) {
      cfg = await (await fetch(API + "/config", { cache: "no-store", signal: AbortSignal.timeout(2500) })).json();
    }
  } catch (e) {
    // The three channels look as unavailable as they are: nothing is bound to their controls, so the controls are
    // disabled too. Enabled, «Otwórz bota» did nothing at all and the e-mail form reloaded the page (#271).
    for (const id of ["#tg-go", "#mail", "#mail-go", "#push-go"]) $(id).disabled = true;
    for (const id of ["#tg-out", "#mail-out", "#push-out"]) say(id, T("notif.down"), true);
    return;
  }

  // Telegram: a one-day link carries the chosen area into the bot's /start
  if (!cfg.telegram_bot) {
    $("#c-tg").setAttribute("aria-disabled", "true");
    $("#tg-go").disabled = true;
    say("#tg-out", T("notif.tg.off"));
  }
  $("#tg-go").addEventListener("click", async () => {
    const w = window.open("about:blank", "_blank");
    try {
      const { url } = await post("/telegram/link", { prefs: prefs() });
      // the service names the link; only an https page is followed, never a script or a data URL
      if (new URL(url).protocol !== "https:") throw new Error("telegram link: not https");
      if (w) w.location = url; else location.href = url;
      say("#tg-out", T("notif.tg.start"));
    } catch (e) { if (w) w.close(); say("#tg-out", why(e), true); }
  });

  // e-mail: double opt-in
  if (!cfg.email) { $("#c-mail").setAttribute("aria-disabled", "true"); say("#mail-out", T("notif.mail.off")); }
  $("#mail-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await post("/email/subscribe", { email: $("#mail").value, prefs: prefs() });
      say("#mail-out", T(r.confirmed ? "notif.mail.saved" : "notif.mail.sent"));
    } catch (err) { say("#mail-out", why(err), true); }
  });

  // Web Push
  const reg = await pushState(cfg).catch((e) => { say("#push-out", e.message, true); return null; });
  navigator.serviceWorker && navigator.serviceWorker.addEventListener("message", (e) => {
    if (e.data && e.data.type === "push") {
      window.alertyLastPush = e.data;
      say("#push-out", T("notif.push.last", { title: e.data.payload.title }));
    }
  });
  $("#push-go").addEventListener("click", async () => {
    try {
      if ((await Notification.requestPermission()) !== "granted") { say("#push-out", T("notif.push.denied"), true); return; }
      const r = reg || (await navigator.serviceWorker.register(RCB.sitePath("sw.js")));
      await navigator.serviceWorker.ready;
      const sub = (await r.pushManager.getSubscription()) ||
        (await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key(cfg.vapid_public_key) }));
      await post("/push/subscribe", { subscription: sub.toJSON(), prefs: prefs() });
      window.alertyPushEndpoint = sub.endpoint;
      await pushState(cfg);
    } catch (e) { say("#push-out", why(e), true); }
  });
  $("#push-off").addEventListener("click", async () => {
    const sub = reg && (await reg.pushManager.getSubscription());
    if (sub) { await post("/push/unsubscribe", { endpoint: sub.endpoint }).catch(() => {}); await sub.unsubscribe(); }
    say("#push-out", T("notif.push.disabled"));
    await pushState(cfg);
  });
}

main().catch((e) => console.error(e));
