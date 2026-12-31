// Node test of the view of the map page in its URL: RCB.readView, RCB.viewURL and RCB.compareQuery of docs/common.js
// (no npm, just node:test). ?srodek=lat,lng&zoom=z opens that place, the page writes the two back after every move and
// zoom, and «Porównaj» opens the same view with two dates. The three lived in docs/app.js, which needs Leaflet and the
// page on load, so nothing ran them under node (dev-task #433).
// Run by `node --test tests/*.test.mjs`; alone: node --test tests/view.test.mjs
import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";

// docs/common.js is a plain script: an IIFE over `const RCB`, evaluated with a document stub whose querySelector
// answers null (as tests/period.test.mjs does). No ?lang and no stored choice: Polish, and nothing here needs a text.
const read = (p) => readFileSync(new URL("../docs/" + p, import.meta.url), "utf8");
const RCB = new Function("document", `${read("common.js")}\n;return RCB;`)({ querySelector: () => null });

const opens = (q) => RCB.readView(new URLSearchParams(q));
// what Leaflet's getCenter() gives: lat and lng, longer than the link writes
const WARSAW = { lat: 50.064651, lng: 19.944981 };
const PAGE = "https://casper-assistant-ai.github.io/alerty-pl/index.html";
// the link the page writes for one view: RCB.viewURL(location.href, { center, zoom, base, wbPin, s2Pin })
const link = (search, view) => new URL(RCB.viewURL(PAGE + search, view));

// ---------- readView: what a link opens ----------

test("readView: ?srodek=lat,lng&zoom=z gives { center, zoom }, inside the edges of the world", () => {
  assert.deepEqual(opens("srodek=50.06465,19.94498&zoom=12.345"), { center: [50.06465, 19.94498], zoom: 12.345 });
  assert.deepEqual(opens("?srodek=-33.865,151.2&zoom=7&lang=en"), { center: [-33.865, 151.2], zoom: 7 });
  assert.deepEqual(opens("srodek=85,180"), { center: [85, 180], zoom: 13 }, "the edges are inside");
  assert.deepEqual(opens("srodek=-85,-180"), { center: [-85, -180], zoom: 13 });
});

test("readView: garbage gives null, so the page opens the whole country instead of a broken place", () => {
  const bad = [
    "srodek=a,20", // not a number
    "srodek=90,20", "srodek=-86,20", // beyond the latitude Web Mercator draws
    "srodek=50,200", "srodek=50,-181", // beyond the antimeridian
    "srodek=Infinity,20", "srodeo=50,200", // never a number; a key that is not srodek
    "srodek=50", "srodek=50,20,30", "srodek=", // not two numbers
    "zoom=10", "", // no srodek at all
  ];
  for (const q of bad) assert.equal(opens(q), null, q || "(no query)");
});

test("readView: the zoom is held to 4–19, the map's own bounds, and is 13 when missing or not a number", () => {
  assert.equal(opens("srodek=50,20&zoom=2").zoom, 4);
  assert.equal(opens("srodek=50,20&zoom=-3").zoom, 4);
  assert.equal(opens("srodek=50,20&zoom=4").zoom, 4);
  assert.equal(opens("srodek=50,20&zoom=19").zoom, 19);
  assert.equal(opens("srodek=50,20&zoom=25").zoom, 19);
  assert.equal(opens("srodek=50,20").zoom, 13);
  assert.equal(opens("srodek=50,20&zoom=").zoom, 13);
  assert.equal(opens("srodek=50,20&zoom=abc").zoom, 13);
  assert.equal(opens("srodek=50,20&zoom=Infinity").zoom, 13);
});

// ---------- viewURL: what the address bar shows after a move ----------

test("viewURL: srodek is written with 5 decimals and zoom with 2; every other parameter of the link stays", () => {
  const u = link("?od=2026-09-12&do=2026-09-20&lang=uk&zoom=12.345&pozary=1", { center: WARSAW, zoom: 12.345, base: "mapa" });
  assert.equal(u.origin + u.pathname, PAGE, "the page is the same");
  assert.equal(u.searchParams.get("srodek"), "50.06465,19.94498");
  assert.deepEqual(u.searchParams.getAll("zoom"), ["12.35"], "the zoom the link carried is replaced, not doubled");
  assert.equal(u.searchParams.get("od"), "2026-09-12");
  assert.equal(u.searchParams.get("do"), "2026-09-20");
  assert.equal(u.searchParams.has("lang"), false);
  assert.equal(u.searchParams.get("pozary"), "1");
  // the address bar is a link to this very place: readView opens what viewURL wrote
  assert.deepEqual(RCB.readView(u.searchParams), { center: [50.06465, 19.94498], zoom: 12.35 });
});

test("viewURL: returns an href for history.replaceState: a whole zoom without decimals, a quarter step with two at most, the hash kept", () => {
  const at = (href, zoom) => new URL(RCB.viewURL(href, { center: WARSAW, zoom, base: "mapa" }));
  assert.equal(typeof RCB.viewURL(PAGE, { center: WARSAW, zoom: 6, base: "mapa" }), "string");
  assert.equal(at(PAGE, 6).searchParams.get("zoom"), "6");
  assert.equal(at(PAGE, 7.5).searchParams.get("zoom"), "7.5");
  assert.equal(at(PAGE, 12.25).searchParams.get("zoom"), "12.25");
  assert.equal(at(PAGE + "?lang=pl#map", 6).hash, "#map");
  assert.equal(at(PAGE + "?lang=pl#map", 6).searchParams.has("lang"), false);
});

test("viewURL: the base mapa leaves no podklad, zdjecie or s2, in a link that carried them too", () => {
  const u = link("?podklad=esri&zdjecie=2024-01-02&s2=2024-06-07&zoom=6", { center: WARSAW, zoom: 6, base: "mapa", wbPin: "2024-01-02", s2Pin: "2024-06-07" });
  for (const k of ["podklad", "zdjecie", "s2"]) assert.equal(u.searchParams.has(k), false, k);
});

test("viewURL: esri gives podklad=esri and zdjecie with a pinned release, no zdjecie without one, and never s2", () => {
  let u = link("?podklad=esri", { center: WARSAW, zoom: 8, base: "esri", wbPin: "2025-04-24", s2Pin: "2024-06-07" });
  assert.equal(u.searchParams.get("podklad"), "esri");
  assert.equal(u.searchParams.get("zdjecie"), "2025-04-24");
  assert.equal(u.searchParams.has("s2"), false, "the day of another base is not written");
  u = link("?podklad=esri&zdjecie=2025-04-24", { center: WARSAW, zoom: 8, base: "esri", wbPin: null });
  assert.equal(u.searchParams.get("podklad"), "esri");
  assert.equal(u.searchParams.has("zdjecie"), false, "a link that carried a release loses it when none is pinned");
});

test("viewURL: sentinel gives podklad=sentinel and s2 with a pinned day and no zdjecie; nasa gives podklad=nasa and neither pin", () => {
  let u = link("?podklad=sentinel", { center: WARSAW, zoom: 12, base: "sentinel", s2Pin: "2024-09-18", wbPin: "2025-04-24" });
  assert.equal(u.searchParams.get("podklad"), "sentinel");
  assert.equal(u.searchParams.get("s2"), "2024-09-18");
  assert.equal(u.searchParams.has("zdjecie"), false, "the release of another base is not written");
  u = link("?podklad=sentinel&s2=2024-09-18", { center: WARSAW, zoom: 12, base: "sentinel", s2Pin: null });
  assert.equal(u.searchParams.get("podklad"), "sentinel");
  assert.equal(u.searchParams.has("s2"), false, "a link that carried a day loses it when none is pinned");
  u = link("?s2=2024-09-18&zdjecie=2025-04-24", { center: WARSAW, zoom: 10, base: "nasa" });
  assert.equal(u.searchParams.get("podklad"), "nasa");
  assert.equal(u.searchParams.has("s2"), false);
  assert.equal(u.searchParams.has("zdjecie"), false);
});

// ---------- compareQuery: the link of «Porównaj» ----------

// the releases of a spot, newest first, as wayback.js lists them: an id and the day of the image
const LIST = [{ id: 3, date: "2025-04-24" }, { id: 2, date: "2025-03-27" }, { id: 1, date: "2025-01-15" }];
const compare = (list, release) => RCB.compareQuery(WARSAW, 15, list, release);

test("compareQuery: lewa is the release before the shown one and prawa the shown one; at the oldest release the left is itself", () => {
  let q = compare(LIST, 3);
  assert.equal(q.get("lewa"), "2025-03-27");
  assert.equal(q.get("prawa"), "2025-04-24");
  q = compare(LIST, 2);
  assert.equal(q.get("lewa"), "2025-01-15");
  assert.equal(q.get("prawa"), "2025-03-27");
  q = compare(LIST, 1);
  assert.equal(q.get("lewa"), "2025-01-15", "nothing before the oldest release: the left is itself");
  assert.equal(q.get("prawa"), "2025-01-15");
});

test("compareQuery: a release that is not in the list, an empty list or none gives no lewa and no prawa", () => {
  const none = [[LIST, 99], [LIST, null], [LIST, undefined], [[], 3], [null, 3], [undefined, 3]];
  for (const [list, release] of none) {
    const q = compare(list, release);
    assert.equal(q.has("lewa"), false, `${list ? list.length : list} releases, release ${release}`);
    assert.equal(q.has("prawa"), false, `${list ? list.length : list} releases, release ${release}`);
  }
  // one release in the list: nothing comes before it, so the left is itself
  assert.equal(compare([{ id: 7, date: "2024-02-02" }], 7).get("lewa"), "2024-02-02");
});

test("compareQuery: srodek and zoom are written as viewURL writes them, so «Porównaj» opens the same view with its two dates", () => {
  const q = compare(LIST, 3);
  const u = link("?lang=pl", { center: WARSAW, zoom: 15, base: "esri", wbPin: "2025-04-24" });
  assert.ok(q instanceof URLSearchParams, "a URLSearchParams, which the page adds to porownaj.html?");
  assert.equal(q.get("srodek"), u.searchParams.get("srodek"));
  assert.equal(q.get("zoom"), u.searchParams.get("zoom"));
  assert.equal(q.get("srodek"), "50.06465,19.94498");
  assert.equal(q.get("zoom"), "15");
  assert.deepEqual([...q.keys()], ["srodek", "zoom", "lewa", "prawa"]);
  // as the link of the page is written: URLSearchParams writes the comma of srodek as %2C
  assert.equal("porownaj.html?" + q, "porownaj.html?srodek=50.06465%2C19.94498&zoom=15&lewa=2025-03-27&prawa=2025-04-24");
});

// ---------- the page takes the three from common.js ----------

test("the three are the ones of common.js: docs/app.js keeps no copy of their rules", () => {
  const app = read("app.js");
  assert.doesNotMatch(app, /(?:const|let|var|function)\s+readView\b/, "docs/app.js defines readView");
  for (const name of ["readView", "viewURL", "compareQuery"]) {
    assert.match(app, new RegExp(`\\bRCB\\.${name}\\(`), `docs/app.js does not take ${name} from RCB`);
  }
  // the place with 5 decimals, the dates of the comparison: written in docs/common.js alone
  assert.doesNotMatch(app, /toFixed\(5\)|searchParams\.set\("srodek"|"lewa"|"prawa"/, "docs/app.js writes the view or the dates of the comparison itself");
});
