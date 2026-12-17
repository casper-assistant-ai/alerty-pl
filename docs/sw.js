// Alerty RCB — service worker for Web Push. Shows each pushed alert as a system notification and opens its page on click.
"use strict";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

// The browser reads a URL after dropping every tab, LF and CR in it and trimming its leading C0 controls and
// spaces, so the value is read that way before its scheme is tested: "java\tscript:" and "\x01javascript:"
// are refused as well. The leading class takes every control character (Cc, DEL, C1) and a space, more than
// a browser trims: the guard refuses more and never less.
const UNSAFE_SCHEME = /^[\p{Cc} ]*(javascript|data|vbscript):/iu;
function isAbsoluteNonHttps(v) {
  const s = String(v).replace(/[\t\n\r]/g, "");
  const m = s.match(/^[\p{Cc} ]*([a-z][a-z0-9+.-]*):/i);
  return !!m && m[1].toLowerCase() !== "https";
}
const unsafeURL = (v) => UNSAFE_SCHEME.test(String(v).replace(/[\t\n\r]/g, "")) || isAbsoluteNonHttps(v);

self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = { title: "Alert RCB", body: e.data ? e.data.text() : "" }; }
  const title = d.title || "Alert RCB";
  e.waitUntil(Promise.all([
    self.registration.showNotification(title, {
      body: d.body || "", tag: d.tag || "alert", renotify: true, icon: "icon.svg", badge: "icon.svg",
      data: { url: d.url || "./" }, requireInteraction: d.kind !== "test",
    }),
    // open pages hear about it too (the notifications page shows the last push)
    self.clients.matchAll({ includeUncontrolled: true, type: "window" })
      .then((cs) => cs.forEach((c) => c.postMessage({ type: "push", payload: d, at: new Date().toISOString() }))),
  ]));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "./";
  const safe = unsafeURL(url) ? "./" : url;
  e.waitUntil(self.clients.openWindow(safe));
});
