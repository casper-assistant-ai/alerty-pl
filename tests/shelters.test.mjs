// Node test for docs/shelters.js — the shelter map page: the nearest-points search around the user
// over the page's 0.25° cells (RCB.nearestPoints with the page's cell size and its cell loader,
// cells read from data/shelters/t/) and the «Nawiguj» sheet (Android's geo: chooser, Apple Maps,
// Google Maps, Waze, the walking line at RCB.WALK_KM and the driving line beyond it).
// docs/shelters.js boots Leaflet and reads data/shelters/index.json on load, so it is evaluated
// with stubs: a document whose elements record attributes and listeners, a Leaflet stub, a fetch
// stub, and the real docs/i18n.js, docs/i18n-shelters.js and docs/common.js (RCB). No npm:
// node:test and node:test and node:assert. Run: node --test tests/shelters.test.mjs
// CI runs it through tests/test_shelters_js.py together with node --test tests/*.test.mjs.
import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";

const I18N = readFileSync(new URL("../docs/i18n.js", import.meta.url), "utf8");
const SHELTERS_I18N = readFileSync(new URL("../docs/i18n-shelters.js", import.meta.url), "utf8");
const COMMON = readFileSync(new URL("../docs/common.js", import.meta.url), "utf8");
const SRC = readFileSync(new URL("../docs/shelters.js", import.meta.url), "utf8");

// A cell row as scripts/shelters.py saves it: [lat, lon, addr, gmina, access]
const row = (lat, lon, addr, gmina = "Gmina", access = 0) => [lat, lon, addr, gmina, access];
const INDEX = {
  updated_at: "2026-12-01T12:00:00Z", cells: {}, count: 7, source: "Straż Pożarna", license: "CC BY 4.0", cell: 0.25,
};

// shelters.js starts a 60 s strip refresh on load; node:test must not hang on it.
const REAL_SET_INTERVAL = globalThis.setInterval;
globalThis.setInterval = () => ({});
// AbortSignal.timeout starts a real timer that would outlive the tests; stub it.
globalThis.AbortSignal = {
  timeout: () => new AbortController().signal,
  any: (sigs) => (sigs && sigs[0]) || new AbortController().signal,
};

function answer(data) {
  return Promise.resolve({ ok: true, json: async () => data });
}
function defaultFetch(url) {
  const u = String(url);
  if (u.includes("index.json")) return answer({ ...INDEX });
  if (u.includes("/shelters/t/")) return answer([]);
  if (u.includes("nominatim")) return answer([]);
  return answer({ alerts: [], meta: { checked_at: "2026-12-01T12:00:00Z" } });
}
// common.js's strip() resolves fetch from its own scope: stub it globally so the
// module-scope RCB.strip() call never reaches the network or a real timer.
globalThis.fetch = defaultFetch;

// An element: attributes, listeners and kids are recorded, so h() and replaceChildren() are visible.
// String kids become textContent, like h() does for real elements.
const els = new Map();
const mk = (s) => {
  const attrs = {};
  let tag = s;
  if (s.startsWith("#")) { attrs.id = s.slice(1); tag = "div"; }
  else if (s.startsWith(".")) { attrs["class"] = s.slice(1); tag = "span"; }
  const e = {
    tag, attrs, kids: [], textContent: "", open: false, disabled: false, dataset: {},
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() { return false; } },
    on: {},
    setAttribute(k, v) { this.attrs[k] = String(v); },
    removeAttribute(k) { delete this.attrs[k]; },
    addEventListener(type, fn) { (this.on[type] = this.on[type] || []).push(fn); },
    removeEventListener() {},
    append(...kids) { for (const k of kids) if (k != null) if (typeof k === "string") this.textContent += k; else this.kids.push(k); },
    replaceChildren(...kids) {
      this.kids = []; this.textContent = "";
      for (const k of kids) if (k != null) if (typeof k === "string") this.textContent += k; else this.kids.push(k);
    },
    showModal() { this.open = true; },
    close() { this.open = false; },
    click() { for (const fn of (this.on["click"] || [])) fn(); },
    querySelector(sel) {
      const match = (node) => {
        if (typeof node !== "object") return null;
        if ((sel.startsWith("#") && node.attrs && node.attrs.id === sel.slice(1)) ||
            (sel.startsWith(".") && node.attrs && (" " + (node.attrs["class"] || "") + " ").includes(" " + sel.slice(1) + " ")) ||
            (!sel.startsWith("#") && !sel.startsWith(".") && node.tag === sel)) return node;
        for (const k of node.kids || []) { const f = match(k); if (f) return f; }
        return null;
      };
      return match(e);
    },
  };
  if (s.startsWith("#")) e.attrs.id = s.slice(1);
  return e;
};
const el = (s) => { if (!els.has(s)) els.set(s, mk(s)); return els.get(s); };
// the strip needs .state, .others and .checked children
const strip = el("#strip");
strip.append(el(".state"), el(".others"), el(".checked"));
// $ is available to the tests; the module's own $ (created inside its scope) queries the same document stub.
globalThis.$ = el;
const document = {
  title: "Alerty",
  // like common.test.mjs's stub: querySelectorAll missing keeps i18n's on-load IIFE from running
  // before RCB exists; only id lookups answer elements (the tab IIFE needs nav.tabs to be null).
  querySelector: (s) => (s.startsWith("#") ? el(s) : null),
  createElement: mk,
  body: el("body"), head: el("head"), addEventListener() {},
};
async function load({ userAgent = "Mozilla/5.0 (Linux; Android 10)", language = "pl-PL", zoom = 11,
                search = "", fetch: givenFetch = defaultFetch } = {}) {
  const navigator = {
    userAgent, platform: "Linux x86_64", maxTouchPoints: 0, language, languages: [language],
    geolocation: { getCurrentPosition() {}, watchPosition() {}, clearWatch() {} },
  };
  const window = { navigator };
  const location = { protocol: "https:", hostname: "localhost", search };
  const history = { replaceState() {} };
  const map = {
    layers: new Set(), _zoom: zoom,
    hasLayer(l) { return this.layers.has(l); },
    addLayer(l) { this.layers.add(l); return this; },
    removeLayer(l) { this.layers.delete(l); return this; },
    addTo() { return this; },
    getZoom: () => zoom, setView() {}, fitBounds() {}, on() {}, invalidateSize() {},
    getBounds: () => ({ getSouth: () => 49, getWest: () => 14, getNorth: () => 55, getEast: () => 25 }),
    attributionControl: { setPrefix() {}, addAttribution() {} },
    createPane: () => ({ style: {} }), getPane: () => ({ style: {} }),
  };
  const group = () => {
    const layers = [];
    return {
      layers, kids: layers, addTo(map) { map.addLayer(this); return this; },
      addLayer(l) { layers.push(l); return this; },
      removeLayer(l) { const i = layers.indexOf(l); if (i >= 0) layers.splice(i, 1); return this; },
      clearLayers() { layers.length = 0; },
      hasLayer(l) { return layers.includes(l); },
    };
  };
  const marker = (o) => ({ attrs: o || {}, addTo() {}, bindTooltip() { return this; }, on() { return this; }, getLatLng: () => [0, 0] });
  const L = {
    map: () => map, layerGroup: group,
    circleMarker: (ll, o) => { const m = marker(o); m.cellKey = o.cellKey; m.latLng = ll; return m; },
    circle: () => ({}),
    popup: () => ({ setLatLng() { return this; }, setContent() { return this; }, openOn() { return this; }, bindTooltip() { return this; }, on() { return this; } }),
    latLng: (a, b) => [a, b], latLngBounds: () => ({}), canvas: () => ({}), tileLayer: () => ({}),
  };
  const ResizeObserver = class { constructor() {} observe() {} disconnect() {} takeRecords() { return []; } };
  // Leaflet is loaded by a <script> before this file and leaflet() resolves once the global L exists.
  globalThis.L = L;
  const mod = new Function("document", "navigator", "window", "matchMedia", "fetch", "L", "history", "ResizeObserver", "location",
    I18N + "\n" + SHELTERS_I18N + "\n" + COMMON + "\n" + SRC + "\n; const __ready = main();\n; return { S, $, h, setMe, navigate, popupBody, deniedHint, locate, geocode, RCB, navigator, ready: __ready };");
  const out = mod(document, navigator, window, () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    givenFetch, L, history, ResizeObserver, location);
  await out.ready;
  delete globalThis.L;
  return out;
}

test("loads: Leaflet boots with stubs, the index is read and the page paints", async () => {
  const { S } = (await load());
  assert.equal(S.index.count, 7);
  assert.equal($("#about-data").textContent, "7 punktów, dane z 01.12.2026: Straż Pożarna (dane.gov.pl, CC BY 4.0).");
  assert.equal(S.map.getZoom(), 11);
  assert.ok(S.overview);
});

test("nearest points around the user: the page's cell and its cell loader go to RCB.nearestPoints", async () => {
  const asked = [];
  const fetch = (url) => {
    asked.push(String(url));
    if (String(url).includes("index.json")) return answer({
      ...INDEX, cells: { "208_88": [2, 52.125, 22.125], "208_89": [1, 52.125, 22.30] },
    });
    if (String(url).includes("t/208_88.json")) return answer([[52.125, 22.425, "ul. Daleka 20", "Gmina", 0]]);
    if (String(url).includes("t/208_89.json")) return answer([[52.125, 22.30, "ul. Bliska 12", "Gmina", 0]]);
    return answer([]);
  };
  const { S, setMe, RCB } = (await load({ fetch }));
  await setMe(52.125, 22.125, "Mój dom", 10);
  // the cell of the user is read first, then the nearer point of the neighbouring cell (ring 1)
  const i88 = asked.findIndex((u) => u.includes("t/208_88.json"));
  const i89 = asked.findIndex((u) => u.includes("t/208_89.json"));
  assert.ok(i88 >= 0 && i89 >= 0 && i88 < i89, asked);
  assert.equal(S.near.length, 2);
  assert.equal(S.near[0].addr, "ul. Bliska 12");
  assert.equal(S.near[0].key, "208_89");
  assert.equal(S.near[1].addr, "ul. Daleka 20");
  assert.equal(S.near[0].d, RCB.km(52.125, 22.125, 52.125, 22.30));
  assert.equal($("#near-count").textContent, "2");
  assert.match($("#find-note").textContent, /Mój dom: najbliższe schronienie 12 km stąd\./);
});

test("?lat=&lon= opens a place: setMe runs from the shared link", async () => {
  const { S, RCB } = (await load({ search: "?lat=52.2&lon=21.0" }));
  assert.equal(S.me.lat, 52.2);
  assert.equal(S.me.lon, 21.0);
  assert.equal(S.me.label, RCB.t("shel.picked"));
  assert.equal(S.near.length, 0);
});

test("navigate on Android builds the sheet: geo: first and main, then Google Maps, Waze, OSM", async () => {
  const { S, $, navigate, RCB } = (await load());
  S.me = { lat: 52.125, lon: 22.125 };
  const p = { lat: 52.2297, lon: 21.0122, addr: "Szkoła Podstawowa nr 5, ul. Grunwaldzka 15", gmina: "Warszawa", access: 0 };
  const d = RCB.km(S.me.lat, S.me.lon, p.lat, p.lon);
  assert.ok(d > 50 && d < 120, d);
  navigate(p);
  const dlg = $("#nav-sheet");
  assert.equal(dlg.open, true);
  const km = RCB.t("shel.km", { n: d >= 10 ? d.toFixed(0) : d.toFixed(1).replace(".", ",") });
  assert.equal($("#nav-to").textContent, p.addr + " · " + km + " · " + RCB.t("shel.route.drive"));
  const apps = $("#nav-apps").kids.filter((li) => li.kids[0]?.tag === "a").map((li) => li.kids[0]);
  assert.equal(apps.length, 4);
  const geo = apps[0];
  assert.equal(geo.attrs.class, "app main");
  assert.equal(geo.attrs.target, "_self");
  assert.ok(geo.attrs.href.startsWith("geo:52.2297,21.0122?q="));
  assert.equal(decodeURIComponent(geo.attrs.href.slice(geo.attrs.href.indexOf("q=") + 2)),
    "52.2297,21.0122(Szkoła Podstawowa nr 5, ul. Grunwaldzka 15)");
  assert.equal(apps[1].attrs.href, "https://www.google.com/maps/dir/?api=1&destination=52.2297,21.0122&travelmode=driving");
  assert.equal(apps[2].attrs.href, "https://waze.com/ul?ll=52.2297,21.0122&navigate=yes");
  assert.equal(apps[3].attrs.href, "https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=52.12500,22.12500;52.2297,21.0122");
  // the phone app is the main link: its name and the hint the sheet shows
  assert.equal(geo.kids[0].textContent, "Aplikacja z telefonu…");
  assert.equal(geo.kids[1].textContent, "system zapyta: Google Maps, Waze, Mapy.com i inne");
});

test("navigate on iOS offers Apple Maps first and no geo:", async () => {
  const { S, $, navigate } = (await load({ userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)" }));
  S.me = { lat: 52.125, lon: 22.125 };
  navigate({ lat: 52.2297, lon: 21.0122, addr: "Rondo 1" });
  const dlg = $("#nav-sheet");
  assert.equal(dlg.open, true);
  const apps = $("#nav-apps").kids.filter((li) => li.kids[0]?.tag === "a").map((li) => li.kids[0]);
  assert.equal(apps.length, 3);
  assert.equal(apps[0].attrs.class, "app main");
  assert.equal(apps[0].attrs.href, "https://maps.apple.com/?daddr=52.2297,21.0122&dirflg=d&q=Rondo%201");
  assert.equal(apps[1].attrs.href, "https://www.google.com/maps/dir/?api=1&destination=52.2297,21.0122&travelmode=driving");
  assert.equal(apps[2].attrs.href, "https://waze.com/ul?ll=52.2297,21.0122&navigate=yes");
  assert.ok(!apps.some((a) => String(a.attrs.href).startsWith("geo:")));
});

test("navigate on other platforms offers Google Maps first", async () => {
  const { navigate } = (await load({ userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)" }));
  navigate({ lat: 52.2297, lon: 21.0122, addr: "Rondo 1" });
  const apps = $("#nav-apps").kids.filter((li) => li.kids[0]?.tag === "a").map((li) => li.kids[0]);
  assert.equal(apps.length, 3);
  assert.equal(apps[0].attrs.class, "app main");
  assert.equal(apps[0].attrs.href, "https://www.google.com/maps/dir/?api=1&destination=52.2297,21.0122&travelmode=driving");
  assert.equal(apps[1].attrs.href, "https://www.openstreetmap.org/?mlat=52.2297&mlon=21.0122#map=18/52.2297/21.0122");
  assert.equal(apps[2].attrs.href, "https://maps.apple.com/?daddr=52.2297,21.0122&dirflg=d&q=Rondo%201");
});

test("navigate up to RCB.WALK_KM walks, beyond it drives", async () => {
  const { S, navigate, RCB } = (await load());
  S.me = { lat: 52.125, lon: 22.125 };
  const near = { lat: 52.13, lon: 22.13, addr: "Rondo 2" };
  assert.ok(RCB.km(S.me.lat, S.me.lon, near.lat, near.lon) <= RCB.WALK_KM);
  navigate(near);
  const apps = $("#nav-apps").kids.filter((li) => li.kids[0]?.tag === "a").map((li) => li.kids[0]);
  assert.ok(apps[1].attrs.href.includes("travelmode=walking"), apps[1].attrs.href);
  assert.ok($("#nav-to").textContent.includes(RCB.t("shel.route.walk")));
  assert.ok(!$("#nav-to").textContent.includes(RCB.t("shel.route.drive")));
});

test("deniedHint names the setting of this kind of phone", async () => {
  const { deniedHint, RCB } = (await load({ userAgent: "Mozilla/5.0 (Linux; Android 10)" }));
  assert.equal(deniedHint(), RCB.t("shel.deny.plain") + " " + RCB.t("shel.deny.android"));
  assert.equal(deniedHint(true), RCB.t("shel.deny.silent") + " " + RCB.t("shel.deny.android"));
  const { deniedHint: dhi } = (await load({ userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)" }));
  assert.equal(dhi(), RCB.t("shel.deny.plain") + " " + RCB.t("shel.deny.ios"));
  const { deniedHint: dho } = (await load({ userAgent: "Mozilla/5.0 (X11; Linux x86_64)" }));
  assert.equal(dho(), RCB.t("shel.deny.plain") + " " + RCB.t("shel.deny.other"));
});

test("popupBody shows the address, the access, the gmina and the distance from you", async () => {
  const { S, popupBody, RCB } = (await load());
  S.me = { lat: 52.125, lon: 22.125 };
  const p = { lat: 50.0647, lon: 19.945, addr: "Rynek Główny 1, Kraków", gmina: "Kraków", access: 0 };
  const d = RCB.km(S.me.lat, S.me.lon, p.lat, p.lon);
  assert.ok(d > 200 && d < 320, d);
  const div = popupBody(p);
  assert.equal(div.querySelector("b").textContent, p.addr);
  const km = RCB.t("shel.km", { n: d >= 10 ? d.toFixed(0) : d.toFixed(1).replace(".", ",") });
  assert.equal(div.querySelector(".muted").textContent,
    RCB.t("shel.gm", { name: p.gmina }) + " · " + RCB.t("shel.acc.0") + " · " + RCB.t("shel.fromyou", { d: km }));
  assert.equal(div.querySelector("button").textContent, RCB.t("shel.navigate"));
  S.me = null;
  const div2 = popupBody(p);
  assert.ok(!div2.querySelector(".muted").textContent.includes("od Ciebie"));
});

test("geocode builds the Nominatim query for Poland in Polish and shortens the label", async () => {
  let asked = null;
  const fetch = (url) => {
    const u = String(url);
    if (u.includes("index.json")) return answer({ ...INDEX });
    if (u.includes("nominatim")) asked = u;
    return answer([{ lat: "52.2297", lon: "21.0122", display_name: "Marszałkowska 1, Śródmieście, Warszawa, 00-001, Polska" }]);
  };
  const { geocode } = (await load({ fetch }));
  const res = await geocode("Marszałkowska 1");
  assert.deepEqual(res, [{ lat: 52.2297, lon: 21.0122, name: "Marszałkowska 1, Śródmieście, Warszawa" }]);
  const u = new URL(asked);
  assert.equal(u.hostname, "nominatim.openstreetmap.org");
  const q = new URLSearchParams(u.search);
  assert.equal(q.get("q"), "Marszałkowska 1");
  assert.equal(q.get("format"), "jsonv2");
  assert.equal(q.get("countrycodes"), "pl");
  assert.equal(q.get("limit"), "5");
  assert.equal(q.get("accept-language"), "pl");
  assert.equal(q.get("addressdetails"), "0");
});

test("locate() asks the phone and places the user where the GPS says", async () => {
  const { locate, S, RCB, navigator } = (await load());
  navigator.geolocation.getCurrentPosition = (ok) => ok({ coords: { latitude: 52.2, longitude: 21.0, accuracy: 10 } });
  await locate();
  assert.equal(S.me.lat, 52.2);
  assert.equal(S.me.lon, 21.0);
  assert.equal(S.me.label, RCB.t("shel.me"));
  assert.equal(S.near.length, 0);
  assert.equal($("#locate").disabled, false);
});

test("the map cell overview draws one marker per index cell", async () => {
  const fetch = (url) => {
    if (String(url).includes("index.json")) return answer({
      ...INDEX, cells: { "208_88": [2, 52.125, 22.125], "208_89": [1, 52.125, 22.30] },
    });
    return answer([]);
  };
  const { S } = (await load({ zoom: 11, fetch }));
  const cells = S.overview.kids.filter((m) => m.attrs && m.attrs.className === "cell");
  assert.equal(cells.length, 2);
  assert.equal(cells[0].cellKey, "208_88");
  assert.equal(cells[1].cellKey, "208_89");
});

globalThis.setInterval = REAL_SET_INTERVAL;

// node:test runs the suite but does not drain the event loop afterwards (handles
// left behind by the stubs keep it alive), so exit with the suite's own exit code
// once the tests have finished; they complete in well under a second.
setTimeout(() => process.exit(process.exitCode || 0), 5000);
