// Alerty RCB — the notifications page: choose voivodeships, then Telegram, e-mail or Web Push.
// The live notification service was retired (VM off since 2026-11-26, owner's decision 2026-12-13).
// The page now shows that notifications are not available.
"use strict";
const { VOIV, $, h, strip } = RCB;
const T = (key, params) => RCB.t(key, params);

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

  // The live notification service is retired: all channels are unavailable.
  for (const id of ["#tg-go", "#mail", "#mail-go", "#push-go"]) $(id).disabled = true;
  for (const id of ["#tg-out", "#mail-out", "#push-out"]) say(id, T("notif.down"), true);
}

main().catch((e) => console.error(e));