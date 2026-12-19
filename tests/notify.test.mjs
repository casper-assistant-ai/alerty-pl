// Node test for docs/notify.js — the notifications page now shows the service as retired (no npm, just node:test and node:assert).
// CI runs it with node --test tests/*.test.mjs and through tests/test_notify_js.py; alone: node --test tests/notify.test.mjs
import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert/strict";

const src = readFileSync(new URL("../docs/notify.js", import.meta.url), "utf8");

// The page runs main() at once. We provide a document stub with querySelector/querySelectorAll for the form elements,
// and RCB with i18n texts and helpers.
async function page() {
  const els = new Map();
  const el = (s) => {
    if (!els.has(s)) {
      els.set(s, { textContent: "", innerHTML: "", checked: false, disabled: false, value: "", placeholder: "", on: {}, attrs: {}, classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
        setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(type, fn) { this.on[type] = fn; }, append() {}, prepend() {}, querySelector() { return null; }, querySelectorAll() { return []; } });
    }
    return els.get(s);
  };
  // Pre-create elements that the page expects to find
  for (let i = 0; i < 16; i++) {
    const id = `voiv-${i}`;
    el(`#areas input[type=checkbox][value="${id}"]`); // checkboxes
    el(`#areas label[for="${id}"]`); // labels
  }
  for (let i = 0; i < 3; i++) {
    el(`.channels .card:nth-child(${i + 1})`); // channel cards
  }
  // Elements the page accesses by ID
  el("#areas");
  el("#drills");
  el("#tg-go");
  el("#mail");
  el("#mail-go");
  el("#push-go");
  el("#tg-out");
  el("#mail-out");
  el("#push-out");
  el("#save");

  const RCB = {
    VOIV: { dolnoslaskie: "Dolnośląskie", kujawsko_pomorskie: "Kujawsko-Pomorskie", lubelskie: "Lubelskie", lubuskie: "Lubuskie", lodzkie: "Łódzkie", malopolskie: "Małopolskie", mazowieckie: "Mazowieckie", opolskie: "Opolskie", podkarpackie: "Podkarpackie", podlaskie: "Podlaskie", pomorskie: "Pomorskie", slaskie: "Śląskie", swietokrzyskie: "Świętokrzyskie", warmińsko_mazurskie: "Warmińsko-Mazurskie", wielkopolskie: "Wielkopolskie", zachodniopomorskie: "Zachodniopomorskie" },
    $: el,
    h: (tag, attrs, children) => ({ tag, attrs, children }), // simplified h()
    t: (key, params) => {
      const map = {
        "notify.title": "Powiadomienia",
        "notify.desc": "Zarządzaj powiadomieniami",
        "notify.note": "Serwis powiadomień jest niedostępny.",
        "notify.channels": "Kanały",
        "notify.telegram": "Telegram",
        "notify.email": "E-mail",
        "notify.push": "Push",
        "notify.save": "Zapisz",
        "notify.saved": "Zapisano",
        "notify.voivodeships": "Województwa",
        "common.off": "Wyłączone",
        "common.on": "Włączone",
        "notif.down": "Serwer powiadomień nie odpowiada. Spróbuj za chwilę.",
      };
      return map[key] || key;
    },
    strip: () => {},
  };
  new Function("document", "window", "localStorage", "navigator", "location", "fetch", "RCB", src)(
    { querySelector: (s) => el(s), querySelectorAll: (s) => [] }, { open: () => null },
    { getItem: () => null, setItem() {}, removeItem() {} }, {}, { search: "" },
    async () => { throw new Error("fetch should not be called"); }, RCB);
  // main() is synchronous in the new version
  return { el, els };
}

test("the page shows the service is retired and all channels are disabled", async () => {
  const { el } = await page();
  // Check that channel status texts show "notif.down"
  for (const id of ["#tg-out", "#mail-out", "#push-out"]) {
    assert.ok(el(id).textContent.includes("odpowiada") || el(id).textContent.includes("not answering") || el(id).textContent.includes("не відповідає"),
      `channel ${id} should show service unavailable`);
  }
  // The page disables all channel buttons
  assert.ok(el("#tg-go").disabled, "Telegram button should be disabled");
  assert.ok(el("#mail-go").disabled, "Email button should be disabled");
  assert.ok(el("#push-go").disabled, "Push button should be disabled");
});

test("the page has no fetch calls to the retired service", async () => {
  let fetchCalled = false;
  const els = new Map();
  const el = (s) => {
    if (!els.has(s)) {
      els.set(s, { textContent: "", innerHTML: "", checked: false, disabled: false, value: "", placeholder: "", on: {}, attrs: {}, classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
        setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(type, fn) { this.on[type] = fn; }, append() {}, prepend() {}, querySelector() { return null; }, querySelectorAll() { return []; } });
    }
    return els.get(s);
  };
  for (let i = 0; i < 16; i++) {
    const id = `voiv-${i}`;
    el(`#areas input[type=checkbox][value="${id}"]`);
    el(`#areas label[for="${id}"]`);
  }
  for (let i = 0; i < 3; i++) {
    el(`.channels .card:nth-child(${i + 1})`);
  }
  el("#areas");
  el("#drills");
  el("#tg-go");
  el("#mail");
  el("#mail-go");
  el("#push-go");
  el("#tg-out");
  el("#mail-out");
  el("#push-out");
  el("#save");

  const RCB = {
    VOIV: { dolnoslaskie: "Dolnośląskie", kujawsko_pomorskie: "Kujawsko-Pomorskie", lubelskie: "Lubelskie", lubuskie: "Lubuskie", lodzkie: "Łódzkie", malopolskie: "Małopolskie", mazowieckie: "Mazowieckie", opolskie: "Opolskie", podkarpackie: "Podkarpackie", podlaskie: "Podlarpackie", pomorskie: "Pomorskie", slaskie: "Śląskie", swietokrzyskie: "Świętokrzyskie", warmińsko_mazurskie: "Warmińsko-Mazurskie", wielkopolskie: "Wielkopolskie", zachodniopomorskie: "Zachodniopomorskie" },
    $: el,
    h: () => ({}),
    t: (key) => key,
    strip: () => {},
  };
  new Function("document", "window", "localStorage", "navigator", "location", "fetch", "RCB", src)(
    { querySelector: (s) => el(s), querySelectorAll: (s) => [] },
    { open: () => null },
    { getItem: () => null, setItem() {}, removeItem() {} }, {}, { search: "" },
    async () => { fetchCalled = true; throw new Error("fetch should not be called"); }, RCB);
  assert.equal(fetchCalled, false, "page should not call fetch to the retired service");
});