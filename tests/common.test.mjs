// Node test for the shared helpers of docs/common.js — no npm, just node:test and node:assert.
// CI runs it through tests/test_common_js.py (the Python suite); alone: node --test tests/common.test.mjs
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";

// docs/common.js is a plain script: an IIFE over `const RCB` that looks up #ver on load. The pages load
// docs/i18n.js before it (the texts of the shared helpers); no ?lang and no stored choice is Polish.
// Evaluate both with a document stub whose querySelector answers null, then return RCB.
const load = (doc = { querySelector: () => null }) => {
  const read = (p) => readFileSync(new URL("../docs/" + p, import.meta.url), "utf8");
  return new Function("document", `${read("i18n.js")}\n${read("common.js")}\n;return RCB;`)(doc);
};
const RCB = load();

test("CAT names every category, in Polish", () => {
  assert.deepEqual(Object.keys(RCB.CAT).sort(),
    ["air", "chemical", "drill", "fire", "ordnance", "other", "water", "weather"]);
  assert.equal(RCB.CAT.air, "Zagrożenie z powietrza");
  assert.equal(RCB.CAT.drill, "Ćwiczenia i testy syren");
  assert.equal(RCB.CAT.chemical, "Skażenia");
});

test("PRIORITY covers every category exactly once, air first, other last", () => {
  assert.deepEqual([...RCB.PRIORITY].sort(), Object.keys(RCB.CAT).sort());
  assert.equal(new Set(RCB.PRIORITY).size, RCB.PRIORITY.length);
  assert.equal(RCB.PRIORITY[0], "air");
  assert.equal(RCB.PRIORITY[RCB.PRIORITY.length - 1], "other");
});

test("color turns a category into its CSS variable", () => {
  assert.equal(RCB.color("fire"), "var(--fire)");
});

test("fmtDay, fmtShort, fmtTime and fmtISO pad day, month and clock", () => {
  const when = new Date(2026, 10, 5, 9, 3); // 5 November 2026, 09:03
  assert.equal(RCB.fmtDay(when), "05.11.2026");
  assert.equal(RCB.fmtShort(when), "05.11 09:03");
  assert.equal(RCB.fmtTime(when), "09:03");
  assert.equal(RCB.fmtISO("2026-11-05"), "05.11.2026"); // a day straight from the URL or an archive row
});

test("fmtISO is the one of common.js: no page script keeps a copy of it", () => {
  // app.js, porownaj.js and attacks.js each carried `const fmtISO = (iso) => iso.split("-").reverse().join(".")`
  // next to this one; a page that needs it takes it from RCB, as history.js does
  const pages = readdirSync(new URL("../docs", import.meta.url)).filter((f) => f.endsWith(".js") && f !== "common.js");
  const users = pages.filter((f) => /\bfmtISO\s*\(/.test(readFileSync(new URL("../docs/" + f, import.meta.url), "utf8")));
  assert.deepEqual(users.sort(), ["analytics.js", "app.js", "attacks.js", "history.js", "porownaj.js"]);
  for (const f of users) {
    const src = readFileSync(new URL("../docs/" + f, import.meta.url), "utf8");
    assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+fmtISO\b/, `${f}: defines its own fmtISO`);
    assert.match(src, /\{[^}]*\bfmtISO\b[^}]*\}\s*=\s*RCB/, `${f}: does not take fmtISO from RCB`);
  }
});

test("canvasLayer is the one of common.js: Esri's grey canvas in the device's scheme, its names in the labels pane", () => {
  // app.js and shelters.js each carried this function with the two Esri constants next to it; a page passes
  // Leaflet and its MediaQueryList of prefers-color-scheme, so the layer is built here without a browser
  const build = (matches) => {
    const tiles = [];
    const Leaflet = { layerGroup: (layers) => ({ layers }), tileLayer: (url, options) => { tiles.push({ url, options }); return { url }; } };
    return { tiles, layers: RCB.canvasLayer(Leaflet, { matches }).layers };
  };
  const CANVAS = "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas";
  const light = build(false);
  assert.equal(light.layers.length, 2);
  assert.deepEqual(light.tiles, [
    { url: `${CANVAS}/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`,
      options: { maxZoom: 19, maxNativeZoom: 16, attribution: "Esri, HERE, Garmin, © OpenStreetMap" } },
    { url: `${CANVAS}/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}`, options: { maxZoom: 19, maxNativeZoom: 16, pane: "labels" } },
  ]);
  assert.deepEqual(build(true).tiles.map((x) => x.url), [
    `${CANVAS}/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}`,
    `${CANVAS}/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}`,
  ]);
  for (const f of ["app.js", "shelters.js"]) {
    const src = readFileSync(new URL("../docs/" + f, import.meta.url), "utf8");
    assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+(?:canvasLayer|CANVAS|CANVAS_ATTR)\b/, `${f}: keeps its own copy`);
    assert.match(src, /RCB\.canvasLayer\(L, dark\)/, `${f}: does not take canvasLayer from RCB`);
  }
});

test("fmtStamp shows day and clock of a full ISO stamp in Warsaw time", () => {
  assert.equal(RCB.fmtStamp("2026-11-21T21:32:05+01:00"), "21.11.2026, 21:32");
  assert.equal(RCB.fmtStamp("2026-11-21T23:30:00Z"), "22.11.2026, 00:30"); // 23:30 UTC is 00:30 in Warsaw (+1, winter)
  assert.equal(RCB.fmtStamp("2026-07-01T22:30:00Z"), "02.07.2026, 00:30"); // CEST (+2) moves it to the next day
  assert.equal(RCB.fmtStamp("nie-data"), ""); // unreadable input: empty, so the caller can fall back to the day
});

test("fmtFreshness writes a long Warsaw date in pl, en and uk", () => {
  assert.equal(RCB.fmtFreshness("2027-01-02T16:37:36+01:00", "pl"), "2 stycznia 2027, 16:37");
  assert.equal(RCB.fmtFreshness("2027-01-02T16:37:36+01:00", "en"), "2 January 2027, 16:37");
  assert.equal(RCB.fmtFreshness("2027-01-02T16:37:36+01:00", "uk"), "2 січня 2027, 16:37");
  assert.equal(RCB.fmtFreshness("2026-11-21T23:30:00Z", "pl"), "22 listopada 2026, 00:30");
  assert.equal(RCB.fmtFreshness("nie-data"), "");
});

test("hasTime hides the hour of a day-only alert (midnight start)", () => {
  assert.equal(RCB.hasTime("2026-11-22T00:00:00"), false);
  assert.equal(RCB.hasTime("2026-11-22T08:00:00"), true);
});

test("hourBins counts each alert in the hour Poland had, whatever the clock of the visitor", () => {
  // The caption of the analytics page's hour chart promises Polish time (ana.hourSub). The page binned with the
  // browser's getHours(), under which the first case lands in bin 22 with the clock on UTC (23:30 CET is 22:30 UTC;
  // 17 in New York) and the second in bin 22 the day before: so each case runs with the clock set away from Poland.
  const binOf = (started_at) => RCB.hourBins([{ started_at, category: "weather" }]).bins.findIndex((b) => b.air + b.rest);
  const cases = [
    ["2026-11-19T23:30:00+01:00", 23],
    ["2026-10-25T00:30:00+02:00", 0], // summer time (+2)
    ["2026-11-21T23:30:00Z", 0], // 00:30 in Warsaw the next day: hour 0, never 24
  ];
  const was = process.env.TZ;
  try {
    for (const tz of ["UTC", "America/New_York", "Asia/Tokyo", "Europe/London", "Europe/Warsaw"]) {
      process.env.TZ = tz;
      for (const [started_at, bin] of cases) assert.equal(binOf(started_at), bin, `${started_at} with the clock on ${tz}`);
    }
  } finally {
    if (was === undefined) delete process.env.TZ; else process.env.TZ = was;
  }
});

test("hourBins leaves out an alert with no hour on gov.pl: in no bin, and not counted", () => {
  const empty = Array.from({ length: 24 }, () => ({ air: 0, rest: 0 }));
  const midnight = RCB.hourBins([{ started_at: "2026-11-19T00:00:00+01:00", category: "air" }]);
  assert.deepEqual(midnight, { bins: empty, n: 0 });
  assert.deepEqual(RCB.hourBins([]), { bins: empty, n: 0 });
  const two = RCB.hourBins([{ started_at: "2026-11-19T00:00:00+01:00", category: "air" }, { started_at: "2026-11-19T23:30:00+01:00", category: "air" }]);
  assert.equal(two.n, 1, "only the row with an hour is counted");
});

test("hourBins counts air apart from every other category: an air alert and a weather one in one hour give { air: 1, rest: 1 }", () => {
  const rows = [
    { started_at: "2026-11-19T23:30:00+01:00", category: "air" },
    { started_at: "2026-11-19T23:59:59+01:00", category: "weather" },
    { started_at: "2026-11-19T22:59:59+01:00", category: "drill" },
  ];
  const { bins, n } = RCB.hourBins(rows);
  assert.equal(n, 3);
  assert.equal(bins.length, 24);
  assert.deepEqual(bins[23], { air: 1, rest: 1 });
  assert.deepEqual(bins[22], { air: 0, rest: 1 });
  assert.equal(bins.filter((b) => b.air || b.rest).length, 2, "the other 22 bins are empty");
});

test("hourBins is the one of common.js: analytics.js keeps no copy of the binning and reads no clock of its own", () => {
  const src = readFileSync(new URL("../docs/analytics.js", import.meta.url), "utf8");
  assert.match(src, /\{[^}]*\bhourBins\b[^}]*\}\s*=\s*RCB/, "does not take hourBins from RCB");
  assert.match(src, /\{[^}]*\}\s*=\s*hourBins\(cur\.rows\)/, "the chart does not draw what hourBins returns");
  assert.doesNotMatch(src, /getHours\(/, "bins by the clock of the browser again");
  assert.doesNotMatch(src, /(?:const|let|var|function)\s+hourBins\b/, "defines its own hourBins");
});

// The analytics page (docs/analytics.js) computes its period window and time-chart bars in Poland's calendar
// (Europe/Warsaw), whatever the visitor's clock (dev-task #453). Until now it used local Date arithmetic
// (startOfDay, monday, new Date(y, m, 1)), shifting 23:30 Warsaw alerts into the next day/week/month in Tokyo
// and excluding a 00:30 Warsaw alert from "today" in New York.
const ANALYTICS_TZS = ["Asia/Tokyo", "America/New_York", "UTC", "Europe/Warsaw"];
function withTZ(tz, fn) {
  const was = process.env.TZ;
  process.env.TZ = tz;
  try { return fn(); } finally {
    if (was === undefined) delete process.env.TZ; else process.env.TZ = was;
  }
}

test("analyticsPeriod uses Poland's calendar for today and prev, even under clocks behind Warsaw (America/New_York)", () => {
  const now = new Date("2026-12-12T23:30:00Z"); // 2026-12-13 00:30 in Warsaw, 2026-12-12 18:30 in New York
  const row = (id, started_at) => ({ id, status: "ended", category: "weather", started_at, last_at: started_at });
  const all = [
    row("dec13", "2026-12-13T00:10:00+01:00"), // today in Warsaw, "tomorrow" in New York
    row("sep15", "2026-09-15T10:00:00+02:00"), // first day of the 90-day window (2026-09-15..2026-12-13)
    row("sep14", "2026-09-14T23:30:00+02:00"), // last day of the previous 90-day window (2026-06-17..2026-09-14)
    row("jun17", "2026-06-17T08:00:00+02:00"), // first day of the previous 90-day window
    row("jun16", "2026-06-16T23:30:00+02:00"), // just before the previous window
  ];
  for (const tz of ANALYTICS_TZS) {
    withTZ(tz, () => {
      const cur = RCB.analyticsPeriod(all, 90, now);
      assert.equal(cur.from, "2026-09-15", `from under ${tz}`);
      assert.equal(cur.days, 90, `days under ${tz}`);
      assert.deepEqual(cur.rows.map((a) => a.id), ["dec13", "sep15"], `rows under ${tz}`);
      assert.deepEqual(cur.prev.map((a) => a.id), ["sep14", "jun17"], `prev under ${tz}`);
    });
  }
});

test("analyticsBins keeps a 23:30 Warsaw alert in its Polish day (90-day) and month (all), even under Asia/Tokyo", () => {
  const now = new Date("2026-12-12T23:30:00Z"); // 2026-12-13 00:30 in Warsaw
  const rows = [{ id: "late-nov", status: "ended", category: "weather", started_at: "2026-11-30T23:30:00+01:00" }];
  for (const tz of ANALYTICS_TZS) {
    withTZ(tz, () => {
      const dayCur = RCB.analyticsPeriod(rows, 90, now);
      const daily = RCB.analyticsBins(dayCur, 90, now);
      assert.equal(daily.unit, "day", `daily unit under ${tz}`);
      assert.equal(daily.bins.length, 90, `90 daily bins under ${tz}`);
      assert.equal(daily.bins[0].k, "2026-09-15", `first daily bin under ${tz}`);
      assert.equal(daily.bins[daily.bins.length - 1].k, "2026-12-13", `last daily bin under ${tz}`);
      assert.deepEqual(daily.bins.filter((b) => b.air || b.rest), [{ k: "2026-11-30", air: 0, rest: 1 }], `daily bin under ${tz}`);

      const allCur = RCB.analyticsPeriod(rows, "all", now);
      const monthly = RCB.analyticsBins(allCur, "all", now);
      assert.equal(monthly.unit, "month", `monthly unit under ${tz}`);
      assert.deepEqual(monthly.bins, [
        { k: "2026-11", air: 0, rest: 1 },
        { k: "2026-12", air: 0, rest: 0 },
      ], `monthly bins under ${tz}`);
    });
  }
});

test("analyticsBins keeps a Sunday 23:30 Warsaw alert in the week starting Monday (365-day), even under Asia/Tokyo", () => {
  const now = new Date("2026-12-12T23:30:00Z"); // 2026-12-13 00:30 in Warsaw
  // 2026-12-06 is Sunday; 23:30 Warsaw (+01:00) is Monday 07:30 in Tokyo (+09:00)
  const rows = [{ id: "sun-late", status: "ended", category: "air", started_at: "2026-12-06T23:30:00+01:00" }];
  for (const tz of ANALYTICS_TZS) {
    withTZ(tz, () => {
      const cur = RCB.analyticsPeriod(rows, 365, now);
      const weekly = RCB.analyticsBins(cur, 365, now);
      assert.equal(weekly.unit, "week", `weekly unit under ${tz}`);
      assert.equal(weekly.bins[0].k, "2025-12-08", `first Monday bin under ${tz}`);
      assert.equal(weekly.bins[weekly.bins.length - 1].k, "2026-12-07", `last Monday bin under ${tz}`);
      assert.deepEqual(weekly.bins.filter((b) => b.air || b.rest), [{ k: "2026-11-30", air: 1, rest: 0 }], `weekly bin under ${tz}`);
    });
  }
});

test("analyticsBins stacks air apart from rest, and analyticsPeriod 'all' keeps full archive bounds with prev: null", () => {
  const now = new Date("2026-12-12T23:30:00Z"); // 2026-12-13 00:30 in Warsaw
  const all = [
    { id: "a1", status: "ended", category: "air", started_at: "2026-12-01T10:00:00+01:00" },
    { id: "w1", status: "ended", category: "weather", started_at: "2026-12-01T14:00:00+01:00" },
    { id: "f1", status: "ended", category: "fire", started_at: "2026-12-01T23:30:00+01:00" },
    { id: "old", status: "ended", category: "drill", started_at: "2021-04-21T00:00:00+02:00" },
  ];
  for (const tz of ANALYTICS_TZS) {
    withTZ(tz, () => {
      const whole = RCB.analyticsPeriod(all, "all", now);
      assert.equal(whole.rows, all);
      assert.equal(whole.prev, null);
      assert.equal(whole.from, "2021-04-21", `all from under ${tz}`);
      assert.equal(whole.days, 2062, `all days under ${tz}`);
      const { bins } = RCB.analyticsBins(whole, "all", now);
      assert.equal(bins[0].k, "2021-04");
      assert.deepEqual(bins[0], { k: "2021-04", air: 0, rest: 1 });
      assert.deepEqual(bins[bins.length - 1], { k: "2026-12", air: 1, rest: 2 });
      // an alert on today's date alone gives at least 1 day, and an empty archive stays safe
      assert.equal(RCB.analyticsPeriod([{ id: "today", status: "active", category: "air", started_at: "2026-12-13T00:10:00+01:00" }], "all", now).days, 1);
      assert.deepEqual(RCB.analyticsPeriod([], "all", now), { rows: [], from: "2026-12-13", prev: null, days: 1 });
    });
  }
});

test("analyticsPeriod and analyticsBins are the ones of common.js: analytics.js keeps no local startOfDay, monday or keyOf copy", () => {
  const src = readFileSync(new URL("../docs/analytics.js", import.meta.url), "utf8");
  assert.match(src, /\{[^}]*\banalyticsPeriod\b[^}]*\}\s*=\s*RCB/, "does not take analyticsPeriod from RCB");
  assert.match(src, /\{[^}]*\banalyticsBins\b[^}]*\}\s*=\s*RCB/, "does not take analyticsBins from RCB");
  assert.match(src, /\banalyticsPeriod\(all,\s*p,\s*now\)/, "does not call analyticsPeriod");
  assert.match(src, /\banalyticsBins\(cur,\s*period,\s*now\)/, "does not call analyticsBins");
  assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+(?:startOfDay|monday|keyOf|inPeriod|analyticsPeriod|analyticsBins)\b/, "defines its own period or binning helper");
  assert.doesNotMatch(src, /\.get(?:Date|Day|Month|FullYear)\(/, "reads the browser's local calendar in analytics.js");
});

// The comparison page (docs/porownaj.js) writes its address bar after every move (?srodek=lat,lng&zoom=z&lewa=…&prawa=…)
// and the link back to the map (./?podklad=esri&srodek=…&zoom=…&zdjecie=…). Both lived in the page's url(), which needs
// Leaflet and the page on load, so nothing ran them under node (dev-task #449). They are RCB.compareURL and
// RCB.compareBack now; the view is written as viewParams writes it for the map's own links (tests/view.test.mjs).
const LEWIN = { lat: 50.86714, lng: 17.61871 }; // what Leaflet's getCenter() gives: longer than the link writes
const PAGE = "https://example.invalid/porownaj.html";

test("compareURL writes the view as the map's links do and the day of each side's release; every other parameter stays", () => {
  const u = RCB.compareURL(`${PAGE}?lang=uk`, LEWIN, 7.5, "2024-06-01", "2024-09-21");
  assert.ok(u instanceof URL, "a URL, which the page hands to history.replaceState");
  assert.equal(u.origin + u.pathname, PAGE, "the page is the same");
  assert.equal(u.searchParams.get("srodek"), "50.86714,17.61871");
  assert.equal(u.searchParams.get("zoom"), "7.5");
  assert.equal(u.searchParams.get("lewa"), "2024-06-01");
  assert.equal(u.searchParams.get("prawa"), "2024-09-21");
  assert.equal(u.searchParams.has("lang"), false);
  assert.deepEqual([...u.searchParams.keys()], ["srodek", "zoom", "lewa", "prawa"]);
  // as the address bar reads it; the map's own link writes the same view, and readView opens it again
  assert.equal(u.href, `${PAGE}?srodek=50.86714%2C17.61871&zoom=7.5&lewa=2024-06-01&prawa=2024-09-21`);
  assert.deepEqual(RCB.readView(u.searchParams), { center: [50.86714, 17.61871], zoom: 7.5 });
});

test("compareURL writes the zoom without needless decimals and replaces a zoom and a place the link carried", () => {
  const u = RCB.compareURL(`${PAGE}?srodek=52,21&zoom=15&lewa=2024-01-01`, LEWIN, 6, null, "2024-09-21");
  assert.equal(u.searchParams.get("zoom"), "6");
  assert.equal(u.searchParams.get("srodek"), "50.86714,17.61871");
  assert.deepEqual(u.searchParams.getAll("zoom"), ["6"], "replaced, not doubled");
  assert.equal(u.searchParams.get("prawa"), "2024-09-21");
});

test("compareURL: a side that shows no release writes no day; a day the link already carried stays", () => {
  const none = RCB.compareURL(PAGE, LEWIN, 6, null, undefined);
  assert.equal(none.searchParams.has("lewa"), false);
  assert.equal(none.searchParams.has("prawa"), false);
  const left = RCB.compareURL(PAGE, LEWIN, 6, "2024-06-01", null);
  assert.equal(left.searchParams.get("lewa"), "2024-06-01");
  assert.equal(left.searchParams.has("prawa"), false);
  const carried = RCB.compareURL(`${PAGE}?lewa=2024-01-01&prawa=2024-02-02`, LEWIN, 6, undefined, null);
  assert.equal(carried.searchParams.get("lewa"), "2024-01-01");
  assert.equal(carried.searchParams.get("prawa"), "2024-02-02");
});

test("compareBack opens the map on the same view and the Esri image of the right side, as viewURL writes that link", () => {
  const back = RCB.compareBack(LEWIN, 7, "2024-09-21");
  assert.equal(back, "./?podklad=esri&srodek=50.86714%2C17.61871&zoom=7&zdjecie=2024-09-21");
  // the same parameters as the link the map page writes for that view, base and pinned release (the back link
  // names podklad first, as the page always wrote it)
  const link = (href) => [...new URL(href, "https://example.invalid/").searchParams].sort();
  assert.deepEqual(link(back), link(RCB.viewURL("https://example.invalid/index.html", { center: LEWIN, zoom: 7, base: "esri", wbPin: "2024-09-21" })));
  // no release on the right: the map opens the newest image of the view, with no zdjecie
  assert.equal(RCB.compareBack(LEWIN, 7.25, null), "./?podklad=esri&srodek=50.86714%2C17.61871&zoom=7.25");
});

test("compareURL and compareBack are the ones of common.js: porownaj.js writes neither the view nor the days itself", () => {
  // docs/porownaj.js wrote the place with 5 decimals, the two days and the back link in its url(), and picked a
  // side's release by its own index arithmetic
  const src = readFileSync(new URL("../docs/porownaj.js", import.meta.url), "utf8");
  for (const name of ["compareURL", "compareBack"]) {
    assert.match(src, new RegExp(`\\bRCB\\.${name}\\(`), `docs/porownaj.js does not take ${name} from RCB`);
  }
  assert.doesNotMatch(src, /(?:const|let|var|function)\s+(?:compareURL|compareBack|sideRelease)\b/, "docs/porownaj.js defines a copy");
  assert.doesNotMatch(src, /searchParams\.set\(|toFixed\(|new URLSearchParams\(\{/, "docs/porownaj.js writes the view, a day or the back link itself");
  assert.match(src, /\bWB\.sideRelease\(/, "docs/porownaj.js does not take the release of a side from WB");
  assert.doesNotMatch(src, /Math\.min\(1,|\.date\s*<=|rels\[/, "docs/porownaj.js picks a side's release by its own rule");
});

test("duration reads in minutes, hours and days, and never goes negative", () => {
  const started = (minutesAgo) => new Date(Date.now() - minutesAgo * 60000).toISOString();
  assert.equal(RCB.duration(started(5)), "5 min");
  assert.equal(RCB.duration(started(90)), "1 h 30 min");
  assert.equal(RCB.duration(started(3 * 24 * 60)), "3 dni");
  assert.equal(RCB.duration(new Date(Date.now() + 60000).toISOString()), "0 min");
});

test("plural picks the Polish form for one, a few and many", () => {
  const f = (n) => RCB.plural(n, "alert", "alerty", "alertów");
  assert.equal(f(1), "alert");
  assert.equal(f(3), "alerty");
  assert.equal(f(12), "alertów"); // 12–14 take the many form like 5–21, despite ending in 2–4
  assert.equal(f(22), "alerty");
  assert.equal(f(25), "alertów");
});

// a document stub for the leaflet() retry path: records the script tag it appends
const retryDoc = (scripts) => ({
  querySelector: () => null,
  createElement: () => ({ src: "", onload: null, onerror: null, remove() {} }),
  head: { append: (s) => scripts.push(s) },
});

test("leaflet() hands back Leaflet at once when the defer load worked", async () => {
  globalThis.L = { here: true };
  try { assert.equal(await RCB.leaflet(), globalThis.L); }
  finally { delete globalThis.L; }
});

test("leaflet() retries the vendored script when the first load was dropped", async () => {
  const scripts = [];
  const p = load(retryDoc(scripts)).leaflet();
  assert.equal(scripts.length, 1); // the retry script tag is appended right away
  assert.equal(scripts[0].src, "vendor/leaflet/leaflet.js");
  globalThis.L = { back: true };
  scripts[0].onload();
  try { assert.equal(await p, globalThis.L); }
  finally { delete globalThis.L; }
});

test("leaflet() fails with a Polish message when the retry is refused too", async () => {
  const scripts = [];
  const p = load(retryDoc(scripts)).leaflet();
  scripts[0].onerror();
  await assert.rejects(p, /biblioteka mapy/);
});

// #285 (hardening 1 of security audit #146): h() builds every link of every page, and a URL the browser would run
// as code must never reach an href or a src through it, whatever the source (an alert's URL or title, a place's
// name). The browser reads a URL after dropping every tab, LF and CR in it and trimming its leading C0 controls and
// spaces, so "java\tscript:" and "\x01javascript:" run too; each bad value is first proven to parse as a script
// scheme by the URL parser itself, the way the pages' own URLs are read.
// a document stub for h(): every element records the attributes set on it
const attrDoc = () => ({
  querySelector: () => null,
  createElement: () => {
    const attrs = {};
    return { attrs, style: {}, textContent: "", setAttribute: (k, v) => { attrs[k] = v; }, append() {} };
  },
});

test("h() never writes a URL the browser would run as code into href or src", () => {
  const { h } = load(attrDoc());
  const bad = ["javascript:alert(1)", " JAVASCRIPT:alert(1)", "java\tscript:alert(1)", "java\nscript:alert(1)", "java\rscript:alert(1)",
    "\x01javascript:alert(1)", " \t\njavascript:alert(1)", "\x00javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "vbscript:msgbox(1)"];
  for (const url of bad) {
    assert.ok(["javascript:", "data:", "vbscript:"].includes(new URL(url, "https://alerty.pl/").protocol), url);
    assert.equal(h("a", { href: url }).attrs.href, undefined, url);
    assert.equal(h("script", { src: url }).attrs.src, undefined, url);
  }
  // the other attributes of the same element are kept: only the URL is dropped
  const a = h("a", { href: "javascript:alert(1)", class: "src", text: "msg" });
  assert.equal(a.attrs.href, undefined);
  assert.equal(a.attrs.class, "src");
  assert.equal(a.textContent, "msg");
});

test("h() refuses also a DEL or C1 control before a script scheme, which a browser would not run but read like one", () => {
  const { h } = load(attrDoc());
  for (const url of ["\x7fjavascript:alert(1)", "\u0085javascript:alert(1)"]) {
    assert.equal(new URL(url, "https://alerty.pl/").protocol, "https:", `${JSON.stringify(url)}: a browser reads it as relative`);
    assert.equal(h("a", { href: url }).attrs.href, undefined, url);
  }
});

test("h() keeps https and http links, relative links, fragments and other schemes such as the shelters' geo:", () => {
  const { h } = load(attrDoc());
  for (const good of ["https://t.me/alerty_pl_bot?start=abc", "http://example.com/a?b=1", "historia.html?od=2026-11-01&do=2026-11-25", "/path",
    "#anchor", "geo:52.23,21.01?q=52.23,21.01(Schron)", "mailto:a@b.pl", "javascripts/x.js", "data.json"]) {
    assert.equal(h("a", { href: good }).attrs.href, good, good);
  }
  assert.equal(h("script", { src: "vendor/leaflet/leaflet.js" }).attrs.src, "vendor/leaflet/leaflet.js");
  assert.equal(h("a", { href: 7 }).attrs.href, 7); // not a string: written as setAttribute would write it
});

// #258: the mobile audit of 27.11.2026 (12:18 UTC) saw one phone view of the map page end in the strip's error with
// no map: fetch() itself failed for geo/poland.geojson ("Failed to fetch", a dropped connection) and getJSON asked
// once. Like the Leaflet script, a data file gets one more request when the first was dropped; the page's own
// timeout and an HTTP status are answers, and get none.
test("getJSON asks a data file once more when the network dropped the first request", async () => {
  const real = globalThis.fetch;
  const urls = [];
  globalThis.fetch = (url) => { urls.push(String(url)); return urls.length === 1 ? Promise.reject(new TypeError("Failed to fetch")) : Promise.resolve({ ok: true, json: async () => ({ fine: true }) }); };
  try {
    assert.deepEqual(await RCB.getJSON("geo/poland.geojson"), { fine: true });
    assert.equal(urls.length, 2, "one retry, no more");
    assert.ok(urls.every((u) => u.startsWith("geo/poland.geojson?t=")), "the retry asks the same file");
  } finally { globalThis.fetch = real; }
});

test("getJSON fails with the file's name when the retry is dropped too", async () => {
  const real = globalThis.fetch;
  let asks = 0;
  globalThis.fetch = () => { asks++; return Promise.reject(new TypeError("Failed to fetch")); };
  try {
    await assert.rejects(RCB.getJSON("geo/poland.geojson"), /geo\/poland\.geojson: Failed to fetch$/);
    assert.equal(asks, 2, "one retry only");
  } finally { globalThis.fetch = real; }
});

test("getJSON gives no retry to an HTTP status or to the page's own timeout", async () => {
  const real = globalThis.fetch;
  let asks = 0;
  globalThis.fetch = () => { asks++; return Promise.resolve({ ok: false, status: 404 }); };
  try {
    await assert.rejects(RCB.getJSON("data/x.json"), /data\/x\.json: 404$/);
    assert.equal(asks, 1, "a status is an answer");
    asks = 0;
    // the copy that never answers: like fetch, the stub gives up when the page's AbortSignal does
    globalThis.fetch = (url, init) => { asks++; return new Promise((_, bad) => init.signal.addEventListener("abort", () => bad(new DOMException("The operation was aborted.", "TimeoutError")))); };
    await assert.rejects(RCB.getJSON("data/x.json", 20), /data\/x\.json: timeout$/);
    assert.equal(asks, 1, "the page's own give-up is an answer too: the strip's waits stay as they are");
  } finally { globalThis.fetch = real; }
});

// #229: the live service did not answer for one Site check run. Every page's strip waits on it through liveData(),
// and the map page draws its period, incursions and layers only after its strip: with a wait of 6 s the run
// reported «Ładowanie…» on all 26 page views and a map with nothing drawn. The check reads a page 3.5 s after
// its load event, so the wait ends well before that and the copy on Pages takes over.
test("the strip gives up on a live service that does not answer within its wait, and shows the copy on Pages", async () => {
  const part = () => ({ textContent: "", classList: { toggle() {}, add() {}, remove() {} } });
  const parts = { ".state": part(), ".others": part(), ".checked": part() };
  const strip = Object.assign(part(), { querySelector: (x) => parts[x] || null });
  const doc = { title: "Alerty", querySelectorAll: () => [], querySelector: (s) => (s === "#strip" ? strip : null) };
  const alerts = { alerts: [] }, meta = { checked_at: "2026-11-26T12:00:00Z" };
  const real = globalThis.fetch;
  // the service that never answers: like fetch, the stub gives up when the page's AbortSignal does
  globalThis.fetch = (url, init) => (String(url).startsWith(RCB.API)
    ? new Promise((_, bad) => init.signal.addEventListener("abort", () => bad(new DOMException("The operation was aborted.", "TimeoutError"))))
    : Promise.resolve({ ok: true, json: async () => (String(url).startsWith("data/meta.json") ? meta : alerts) }));
  try {
    const read = (p) => readFileSync(new URL("../docs/" + p, import.meta.url), "utf8");
    const page = new Function("document", "window", `${read("i18n.js")}\n${read("common.js")}\n;return RCB;`)(doc, {});
    const t0 = Date.now();
    const res = await page.strip();
    const waited = Date.now() - t0;
    assert.ok(waited < 3000, `${waited} ms: the Site check reads the strip 3.5 s after the load event`);
    assert.equal(res.meta, meta, "the copy on Pages filled the strip");
    assert.equal(res.data, alerts);
    assert.doesNotMatch(parts[".state"].textContent, /Ładowanie/);
  } finally { globalThis.fetch = real; }
});

// #237: the live service was down and one page view of 26.11.2026 (Site check, 21:18 UTC) got no answer to its
// data/alerts.json on Pages either. The copy had no wait, so the strip stayed at «Ładowanie…» for as long as the
// tab was open. The copy is asked with a wait of its own and again once when that ends; a second silence is the
// strip's error. The page's waits are cut to 20 ms here; like fetch, the stub gives up when the page's signal does.
// `cut` is the longest wait the page is given: 20 ms, or its own with `Infinity` (the head start below is real).
async function stripWith(fetchStub, cut = 20) {
  const part = () => ({ textContent: "", classList: { toggle() {}, add() {}, remove() {} } });
  const parts = { ".state": part(), ".others": part(), ".checked": part() };
  const strip = Object.assign(part(), { querySelector: (x) => parts[x] || null });
  const doc = { title: "Alerty", querySelectorAll: () => [], querySelector: (s) => (s === "#strip" ? strip : null) };
  const real = { fetch: globalThis.fetch, timeout: globalThis.AbortSignal.timeout };
  globalThis.fetch = fetchStub;
  globalThis.AbortSignal.timeout = (ms) => real.timeout(Math.min(ms, cut));
  try {
    const read = (p) => readFileSync(new URL("../docs/" + p, import.meta.url), "utf8");
    const page = new Function("document", "window", `${read("i18n.js")}\n${read("common.js")}\n;return RCB;`)(doc, {});
    return { res: await page.strip(), parts };
  } finally { globalThis.fetch = real.fetch; globalThis.AbortSignal.timeout = real.timeout; }
}
// a request that stays silent until the page gives up on it
const silent = (init) => new Promise((_, bad) => {
  if (!init || !init.signal) return bad(new Error("the page gave this request no wait"));
  init.signal.addEventListener("abort", () => bad(new DOMException("The operation was aborted.", "TimeoutError")));
});
const answer = (data) => () => Promise.resolve({ ok: true, json: async () => data });

test("the copy on Pages that stays silent is asked again, each time with a wait", async () => {
  const alerts = { alerts: [] }, meta = { checked_at: "2026-11-26T21:00:00Z" };
  const signals = [];
  let asked = 0;
  const { res, parts } = await stripWith((url, init) => {
    const u = String(url);
    if (u.startsWith(RCB.API)) return silent(init);
    if (u.startsWith("data/alerts.json")) { asked++; signals.push(init.signal); return asked === 1 ? silent(init) : answer(alerts)(); }
    return answer(meta)();
  });
  assert.equal(asked, 2); // once more after the silence
  assert.ok(signals.length === 2 && signals.every((s) => s instanceof globalThis.AbortSignal), "each request for the copy carries a wait");
  assert.equal(signals[0].aborted, true, "the page's wait, not the stub's, ended the first silence");
  assert.equal(res.meta, meta, "the second request filled the strip");
  assert.equal(res.data, alerts);
  assert.doesNotMatch(parts[".state"].textContent, /Ładowanie/);
});

// #271: the live service stayed down for days (from 26.11.2026 13:41 UTC), and each page view waited the 2.5 s out
// before the copy was asked. The page now remembers a service that gave nothing, for ten minutes in localStorage,
// and goes straight to the copy; the stream (its open, an alert or a ping) forgets it when the service answers again.
// A service that answers is checked now: strip() marks a check older than 45 minutes as stale («dane nieaktualne»),
// so its stamp is dated from Date.now(), never a fixed clock that a later run finds stale.
// a localStorage stub with the page's three methods over a Map
const storage = () => {
  const m = new Map();
  return { m, getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => { m.set(k, String(v)); }, removeItem: (k) => { m.delete(k); } };
};
// the service answers `live` ({ alerts, meta }), the copy on Pages `alerts` and `meta`; `count.asked` counts the service
const serviceAndCopy = (live, alerts, meta, count) => (url) => {
  const u = String(url);
  if (u.startsWith(RCB.API)) { count.asked++; return answer(live)(); }
  return answer(u.startsWith("data/meta.json") ? meta : alerts)();
};

test("a live service that did not answer is skipped on the next page views, for ten minutes", async () => {
  const real = globalThis.localStorage, box = storage();
  globalThis.localStorage = box;
  const alerts = { alerts: [] }, meta = { checked_at: "2026-11-29T11:00:00Z" };
  const live = { alerts: [], meta: { checked_at: new Date().toISOString(), live: true } };
  try {
    // the first view of the outage: the service stays silent, the copy fills the strip after the wait
    const first = await stripWith((url, init) => (String(url).startsWith(RCB.API) ? silent(init) : answer(String(url).startsWith("data/meta.json") ? meta : alerts)()));
    assert.equal(first.res.meta, meta);
    assert.match(box.m.get("alerty-api-down") || "", /^\d{4}-\d{2}-\d{2}T/, "the page remembered the service that gave nothing");
    // the next view: the service is not asked, the copy fills the strip at once
    const count = { asked: 0 };
    const second = await stripWith(serviceAndCopy(live, alerts, meta, count));
    assert.equal(count.asked, 0, "the service is not asked again");
    assert.equal(second.res.meta, meta, "the copy filled the strip");
    // ten minutes later the service is asked again, and its answer fills the strip
    box.m.set("alerty-api-down", new Date(Date.now() - 11 * 60000).toISOString());
    const third = await stripWith(serviceAndCopy(live, alerts, meta, count));
    assert.equal(count.asked, 1, "after ten minutes the service is asked again");
    assert.equal(third.res.meta, live.meta, "the service filled the strip");
  } finally { if (real === undefined) delete globalThis.localStorage; else globalThis.localStorage = real; }
});

// a page with its stream: the EventSource stub keeps the page's listeners in `sources`, `box` is the page's
// localStorage, `count.asked` its requests to the service, `parts` the strip's; `done()` puts the globals back
const pageWithStream = (live, alerts, meta) => {
  const real = { fetch: globalThis.fetch, timeout: globalThis.AbortSignal.timeout, localStorage: globalThis.localStorage, EventSource: globalThis.EventSource };
  const box = storage();
  globalThis.localStorage = box;
  globalThis.AbortSignal.timeout = (ms) => real.timeout(Math.min(ms, 20));
  // an EventSource stub that keeps the page's listeners
  const sources = [];
  const EventSource = class {
    constructor() { this.listeners = {}; sources.push(this); }
    addEventListener(type, fn) { if (!this.listeners[type]) this.listeners[type] = []; this.listeners[type].push(fn); }
  };
  globalThis.EventSource = EventSource; // the page checks window.EventSource and constructs the global one
  const part = () => ({ textContent: "", classList: { toggle() {}, add() {}, remove() {} } });
  const parts = { ".state": part(), ".others": part(), ".checked": part() };
  const strip = Object.assign(part(), { querySelector: (x) => parts[x] || null });
  // an element stub: what the toast of the alert listener builds (h(), swatch(), the close button)
  const element = () => ({ textContent: "", style: {}, setAttribute() {}, addEventListener() {}, append() {}, prepend() {} });
  const doc = { title: "Alerty", querySelectorAll: () => [], querySelector: (s) => (s === "#strip" ? strip : null),
    createElement: element, body: element(), dispatchEvent() {} };
  const count = { asked: 0 };
  globalThis.fetch = serviceAndCopy(live, alerts, meta, count);
  const read = (p) => readFileSync(new URL("../docs/" + p, import.meta.url), "utf8");
  const page = new Function("document", "window", `${read("i18n.js")}\n${read("common.js")}\n;return RCB;`)(doc, { EventSource });
  const done = () => {
    globalThis.fetch = real.fetch; globalThis.AbortSignal.timeout = real.timeout;
    if (real.localStorage === undefined) delete globalThis.localStorage; else globalThis.localStorage = real.localStorage;
    if (real.EventSource === undefined) delete globalThis.EventSource; else globalThis.EventSource = real.EventSource;
  };
  return { page, sources, box, parts, count, done };
};
const alertsAndMeta = () => [{ alerts: [] }, { checked_at: "2026-11-29T11:00:00Z" }];
const liveAnswer = () => ({ alerts: [], meta: { checked_at: new Date().toISOString(), live: true } });

test("the stream's open forgets the silent service and asks it again", async () => {
  const [alerts, meta] = alertsAndMeta();
  const { page, sources, box, parts, count, done } = pageWithStream(liveAnswer(), alerts, meta);
  try {
    assert.equal(sources.length, 1, "the page listens to the stream");
    // a view after the service gave nothing: the copy fills the strip and the service is not asked
    box.m.set("alerty-api-down", new Date().toISOString());
    const res = await page.strip();
    assert.equal(res.meta, meta);
    assert.equal(count.asked, 0, "the service is not asked");
    // the stream connects: the failure is forgotten and the service is asked at once
    for (const fn of sources[0].listeners.open || []) fn({ type: "open" });
    await new Promise((r) => setTimeout(r, 30));
    assert.equal(box.m.has("alerty-api-down"), false, "the failure is forgotten");
    assert.equal(count.asked, 1, "the service is asked at once");
    assert.match(parts[".checked"].textContent, /na żywo/, "the strip shows the service's answer");
  } finally { done(); }
});

test("an alert or a ping on the connected stream forgets the silent service, so the strip asks the service", async () => {
  const [alerts, meta] = alertsAndMeta();
  const { sources, box, parts, count, done } = pageWithStream(liveAnswer(), alerts, meta);
  const fire = (type, data) => { for (const fn of sources[0].listeners[type] || []) fn({ type, data: JSON.stringify(data) }); };
  try {
    box.m.set("alerty-api-down", new Date().toISOString());
    // the stream was connected before one /alerts request failed, and now delivers an alert: the listener forgets
    // the failure first, so its own strip() asks the service (which has the alert), not the copy (which may not)
    fire("alert", { kind: "new", alert: { id: "1", category: "weather", title: "Alert", intro: "", url: "https://example.invalid/", regions: { voivodeships: [] }, updates: [] } });
    assert.equal(count.asked, 1, "the alert's strip() asked the service at once");
    await new Promise((r) => setTimeout(r, 30));
    assert.equal(box.m.has("alerty-api-down"), false, "the failure is forgotten");
    assert.match(parts[".checked"].textContent, /na żywo/, "the strip shows the service's answer, not the copy's");
    // a ping proves the same
    box.m.set("alerty-api-down", new Date().toISOString());
    fire("ping", { checked_at: new Date().toISOString() });
    assert.equal(box.m.has("alerty-api-down"), false, "a ping forgets the failure too");
  } finally { done(); }
});

test("a copy that stays silent twice ends in the strip's error, not in «Ładowanie…»", async () => {
  const { res, parts } = await stripWith((url, init) => (String(url).startsWith("data/meta.json") ? answer({ checked_at: "2026-11-26T21:00:00Z" })() : silent(init)));
  assert.equal(res, null);
  assert.equal(parts[".state"].textContent, "Nie udało się pobrać danych");
  assert.match(parts[".checked"].textContent, /data\/alerts\.json: timeout/);
});

// #271: the service was silent from 30.11 to 06.12.2026, and each first view of the outage waited the 2.5 s out before
// the copy on Pages was even asked. The copy is now asked together with the service and paints when it has answered and
// the service has not within the page's head start of 400 ms; the service's answer within its own wait repaints the
// strip with the data in hand. The waits are the page's own here (Infinity): the head start must pass for real, and
// the copy's ten seconds show that its requests are ended by the page when they are, not by a wait running out.
const copyAnswering = (alerts, meta) => (url) => answer(String(url).startsWith("data/meta.json") ? meta : alerts)();
// the copy answers at once and the service `ms` later with `live`; `count.asked` counts the requests to the service
const theServiceAnswersIn = (ms, live, count) => (url) => {
  if (!String(url).startsWith(RCB.API)) return copyAnswering({ alerts: [] }, { checked_at: "2026-12-06T18:00:00Z" })(url);
  if (count) count.asked++;
  return new Promise((done) => setTimeout(() => done({ ok: true, json: async () => live }), ms));
};

test("a first view of an outage paints from the copy once the head start is over, not after the service's whole wait", async () => {
  const alerts = { alerts: [] }, meta = { checked_at: "2026-12-06T18:00:00Z" };
  const t0 = Date.now();
  const { res, parts } = await stripWith((url, init) => (String(url).startsWith(RCB.API) ? silent(init) : copyAnswering(alerts, meta)(url)), Infinity);
  const waited = Date.now() - t0;
  assert.ok(waited >= 300 && waited < 2000, `${waited} ms: the copy's time after the head start of 400 ms, well before the service gives up at 2500 ms`);
  assert.equal(res.meta, meta, "the copy on Pages painted the strip");
  assert.equal(res.data, alerts);
  assert.doesNotMatch(parts[".state"].textContent, /Ładowanie/);
});

test("a service that answers within the head start paints the strip once and ends the copy's requests", async () => {
  const live = { alerts: [], meta: { checked_at: new Date().toISOString(), live: true } };
  const signals = [];
  // like fetch: a request whose signal is aborted already is refused at once
  const quiet = (init) => (init.signal.aborted ? Promise.reject(init.signal.reason)
    : new Promise((_, bad) => init.signal.addEventListener("abort", () => bad(init.signal.reason))));
  const { res, parts } = await stripWith((url, init) => (String(url).startsWith(RCB.API) ? theServiceAnswersIn(100, live)(url) : (signals.push(init.signal), quiet(init))), Infinity);
  assert.equal(res.meta, live.meta, "the service's data painted the strip, the only paint");
  assert.match(parts[".checked"].textContent, /na żywo/, "the strip shows the service's answer, not the copy's");
  assert.ok(signals.length >= 2, "the copy was asked together with the service");
  assert.ok(signals.every((s) => s.aborted && s.reason.name === "AbortError"), "the page ended the copy's requests, not their wait of ten seconds");
});

test("the service's answer after the copy painted repaints the strip with its data, and is not remembered as a failure", async () => {
  const real = globalThis.localStorage, box = storage();
  globalThis.localStorage = box;
  const live = { alerts: [], meta: { checked_at: new Date().toISOString(), live: true } };
  const count = { asked: 0 };
  try {
    const { res, parts } = await stripWith(theServiceAnswersIn(700, live, count), Infinity);
    assert.equal(res.meta.checked_at, "2026-12-06T18:00:00Z", "the copy painted the strip: the service had not answered within the head start");
    assert.doesNotMatch(parts[".checked"].textContent, /na żywo/);
    assert.equal(count.asked, 1, "one request to the service");
    await new Promise((r) => setTimeout(r, 500));
    assert.match(parts[".checked"].textContent, /na żywo/, "the service's answer repainted the strip");
    assert.equal(count.asked, 1, "repainted with the data in hand: no second ask");
    assert.equal(box.m.has("alerty-api-down"), false, "a service that answered within its wait is not remembered as down");
  } finally { if (real === undefined) delete globalThis.localStorage; else globalThis.localStorage = real; }
});

// The shelters page (docs/shelters.js) finds the nearest shelter points over cells of 0.25°: the search lived in
// the page, and nothing ran it under node. It is RCB.nearestPoints now; the page passes the size of a cell and a
// function giving a cell's rows, as its loadCell does (a cell that is not in the index gives no rows).
const CELL = 0.25;                                        // 27.8 km north to south, 17.1 km wide at 52°N
const KM_LON = 111.2 * Math.cos(52.125 * Math.PI / 180);  // one degree of longitude there
// the cells a test names (`"208_88": [[lat, lon], …]`); `read` keeps every key asked for, in order
const grid = (cells) => {
  const read = [];
  const rows = (key) => { read.push(key); return Promise.resolve((cells[key] || []).map(([lat, lon]) => ({ lat, lon, key }))); };
  return { rows, read };
};
// the ring of a key around the cell 208_88 (52.00–52.25°N, 22.00–22.25°E), and the keys of one ring of it
const ringOf = (key) => { const [r, c] = key.split("_").map(Number); return Math.max(Math.abs(r - 208), Math.abs(c - 88)); };
const ringKeys = (n) => {
  const keys = [];
  for (let r = 208 - n; r <= 208 + n; r++) for (let c = 88 - n; c <= 88 + n; c++)
    if (Math.max(Math.abs(r - 208), Math.abs(c - 88)) === n) keys.push(`${r}_${c}`);
  return keys;
};

test("km gives the distance of two points on the globe: a degree of latitude, Warsaw to Kraków, a quarter of the way round", () => {
  assert.ok(Math.abs(RCB.km(52, 21, 53, 21) - 111.19) < 0.01, "one degree of latitude");
  assert.ok(Math.abs(RCB.km(52.2297, 21.0122, 50.0647, 19.945) - 252) < 1, "Warsaw to Kraków");
  assert.ok(Math.abs(RCB.km(0, 0, 0, 180) - 20015.1) < 0.1, "a quarter of the great circle");
  assert.equal(RCB.km(52.2297, 21.0122, 52.2297, 21.0122), 0);
});

test("nearestPoints reads the ring around the own cell when a nearer point lies in it", async () => {
  // the point is 2 km from the east edge of its cell 208_88: the point of its own cell is about 20 km away,
  // one 3 km away lies in 208_89, the cell to the east
  const own = [52.005, 22.005], east = [52.125, 22.25 + 1 / KM_LON], point = [52.125, 22.25 - 2 / KM_LON];
  const first = grid({ "208_88": [own], "208_89": [east] });
  const found = await RCB.nearestPoints(point[0], point[1], 1, CELL, first.rows);
  assert.deepEqual(found.map((p) => p.key), ["208_89"], "the point of the next cell, alone for k = 1");
  assert.ok(Math.abs(found[0].d - 3) < 0.05, `3 km from the point (${found[0].d.toFixed(2)})`);
  assert.equal(found[0].lat, east[0]);
  assert.equal(first.read[0], "208_88", "the own cell first");
  assert.equal(first.read.length, 9, "then the eight cells around it, each once");
  assert.ok(first.read.includes("208_89"), "the next ring was read: the own cell held nothing nearer than a cell's side");
  // k = 2: the point 20 km away is the second, and it is safe only once the second ring (34 km) is read
  const second = grid({ "208_88": [own], "208_89": [east] });
  const both = await RCB.nearestPoints(point[0], point[1], 2, CELL, second.rows);
  assert.deepEqual(both.map((p) => p.key), ["208_89", "208_88"], "both, the near one first");
  assert.equal(second.read.length, 25, "the second ring was read before the search ended");
});

test("nearestPoints stops once the k nearest are all in the own cell: two rings are read, the third is not", async () => {
  const { rows, read } = grid({ "208_88": [[52.10, 22.10], [52.15, 22.15], [52.12, 22.17], [52.11, 22.19]] });
  const found = await RCB.nearestPoints(52.125, 22.125, 4, CELL, rows);
  assert.equal(found.length, 4);
  assert.ok(found.every((p) => p.key === "208_88" && p.d < 5), `the four of the own cell, each within 5 km (${found.map((p) => p.d.toFixed(2))})`);
  assert.deepEqual(found.map((p) => p.d), found.map((p) => p.d).sort((a, b) => a - b), "the nearest first");
  assert.equal(read.length, 9, "the own cell and the ring around it");
  assert.ok(ringKeys(1).every((key) => read.includes(key)) && read.includes("208_88"));
  assert.ok(read.every((key) => ringOf(key) <= 1), "no cell of the second ring");
});

test("a cell that gives no rows is no error: the search reads ring by ring and ends with the eighth", async () => {
  const empty = grid({});
  assert.deepEqual(await RCB.nearestPoints(52.125, 22.125, 10, CELL, empty.rows), []);
  assert.equal(empty.read.length, 289, "a 17 × 17 block of cells: the own cell and eight rings around it");
  assert.equal(new Set(empty.read).size, 289, "each cell once");
  // a lone point two cells north (51.6°N is in 206_88) is found on the second ring and settled on the fourth, the
  // first ring whose least distance from the point (the ring × the shorter side of a cell, 17.1 km) reaches it
  const lone = grid({ "206_88": [[51.6, 22.125]] });
  const found = await RCB.nearestPoints(52.125, 22.125, 1, CELL, lone.rows);
  assert.deepEqual(found.map((p) => p.key), ["206_88"]);
  assert.ok(Math.abs(found[0].d - 58.4) < 0.2, `58 km north (${found[0].d.toFixed(1)})`);
  assert.equal(lone.read.length, 81, "rings 0 to 4: 1 + 8 + 16 + 24 + 32 cells");
});

test("km and the nearest search are the ones of common.js: shelters.js keeps no copy of either", () => {
  // docs/shelters.js carried `km` and the rings of `nearest()` next to its own loading of the cells
  const src = readFileSync(new URL("../docs/shelters.js", import.meta.url), "utf8");
  assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+(?:km|nearestPoints)\b/, "defines its own km or nearestPoints");
  assert.match(src, /\bRCB\.km\(/, "does not take km from RCB");
  assert.match(src, /\bRCB\.nearestPoints\(/, "does not take nearestPoints from RCB");
});

// The shelters page (docs/shelters.js) offers the map apps of the phone under «Nawiguj»: the links, their order
// for the device and the walking or driving route lived in the page's navApps(), which needs Leaflet and the
// page on load, so nothing ran them under node (dev-task #454). They are RCB.shelterNavLinks now; the page
// passes its point, the visitor's location (or null), the platform and the texts of the interface language.
const SHELTER = { lat: 52.2297, lon: 21.0122, addr: "Szkoła Podstawowa nr 5, ul. Grunwaldzka 15" };
const LABELS = { point: "Punkt schronienia", phone: "Aplikacja z telefonu…", phoneSub: "system zapyta: Google Maps, Waze i inne" };
const ADDRESS = "Szko%C5%82a%20Podstawowa%20nr%205%2C%20ul.%20Grunwaldzka%2015"; // the address as a link carries it
// a visitor the given number of km due south of the shelter (a degree of latitude is about 111.19 km)
const southOf = (p, km) => ({ lat: p.lat - km / 111.19, lon: p.lon });
// how a link writes a location: latitude and longitude with five decimals
const at = (p) => `${p.lat.toFixed(5)},${p.lon.toFixed(5)}`;
const hrefOf = (links, name) => links.find((a) => a.name === name).href;
const namesOf = (links) => links.map((a) => a.name);
const mainsOf = (links) => links.filter((a) => a.main).map((a) => a.name);

test("shelterNavLinks orders the apps for the device and marks one as main: Android's geo: chooser first, iOS's Apple Maps, anything else Google Maps", () => {
  const me = southOf(SHELTER, 5);
  const android = RCB.shelterNavLinks(SHELTER, me, "android", LABELS);
  assert.deepEqual(namesOf(android), ["Aplikacja z telefonu…", "Google Maps", "Waze", "OpenStreetMap"]);
  assert.deepEqual(mainsOf(android), ["Aplikacja z telefonu…"], "the first entry alone is the main link");
  assert.equal(android[0].sub, LABELS.phoneSub, "the geo: entry says that the system will ask which app");
  assert.match(android[0].href, /^geo:52\.2297,21\.0122\?q=52\.2297,21\.0122\(/, "the geo: link carries the point");
  const ios = RCB.shelterNavLinks(SHELTER, me, "ios", LABELS);
  assert.deepEqual(namesOf(ios), ["Apple Maps", "Google Maps", "Waze"]);
  assert.deepEqual(mainsOf(ios), ["Apple Maps"]);
  assert.equal(ios.some((a) => a.sub !== undefined), false, "no entry of the iOS sheet carries a sub-line");
  assert.equal(hrefOf(ios, "Waze"), hrefOf(android, "Waze"), "the device changes the order of the links, not a link");
  for (const other of ["other", undefined]) {
    const desktop = RCB.shelterNavLinks(SHELTER, me, other, LABELS);
    assert.deepEqual(namesOf(desktop), ["Google Maps", "OpenStreetMap", "Apple Maps"], `platform ${other}`);
    assert.deepEqual(mainsOf(desktop), ["Google Maps"], `platform ${other}`);
    assert.equal(hrefOf(desktop, "Apple Maps"), hrefOf(ios, "Apple Maps"), `platform ${other}`);
    assert.equal(hrefOf(desktop, "OpenStreetMap"), hrefOf(android, "OpenStreetMap"), `platform ${other}`);
  }
});

test("shelterNavLinks asks for a walking route to a shelter 1 km away and for a driving one to a shelter 5 km away, in Apple Maps, Google Maps and OpenStreetMap alike", () => {
  const near = southOf(SHELTER, 1), far = southOf(SHELTER, 5);
  assert.ok(Math.abs(RCB.km(near.lat, near.lon, SHELTER.lat, SHELTER.lon) - 1) < 0.001, "the visitor is 1 km from the shelter");
  assert.ok(Math.abs(RCB.km(far.lat, far.lon, SHELTER.lat, SHELTER.lon) - 5) < 0.001, "the visitor is 5 km from the shelter");
  const walk = RCB.shelterNavLinks(SHELTER, near, "ios", LABELS), drive = RCB.shelterNavLinks(SHELTER, far, "ios", LABELS);
  assert.equal(hrefOf(walk, "Apple Maps"), `https://maps.apple.com/?daddr=52.2297,21.0122&dirflg=w&q=${ADDRESS}`);
  assert.equal(hrefOf(drive, "Apple Maps"), `https://maps.apple.com/?daddr=52.2297,21.0122&dirflg=d&q=${ADDRESS}`);
  assert.equal(hrefOf(walk, "Google Maps"), "https://www.google.com/maps/dir/?api=1&destination=52.2297,21.0122&travelmode=walking");
  assert.equal(hrefOf(drive, "Google Maps"), "https://www.google.com/maps/dir/?api=1&destination=52.2297,21.0122&travelmode=driving");
  // OpenStreetMap is on the Android sheet (near) and on the desktop one (far): on foot near, by car far
  assert.equal(hrefOf(RCB.shelterNavLinks(SHELTER, near, "android", LABELS), "OpenStreetMap"), `https://www.openstreetmap.org/directions?engine=fossgis_osrm_foot&route=${at(near)};52.2297,21.0122`);
  assert.equal(hrefOf(RCB.shelterNavLinks(SHELTER, far, "other", LABELS), "OpenStreetMap"), `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${at(far)};52.2297,21.0122`);
  // Waze picks the mode itself: the same link near and far
  assert.equal(hrefOf(walk, "Waze"), "https://waze.com/ul?ll=52.2297,21.0122&navigate=yes");
  assert.equal(hrefOf(drive, "Waze"), hrefOf(walk, "Waze"));
});

test("the switch sits at RCB.WALK_KM, 2.5 km: a visitor 2.4 km away is still on foot, one 2.6 km away goes by car", () => {
  assert.equal(RCB.WALK_KM, 2.5);
  const mode = (km) => new URL(hrefOf(RCB.shelterNavLinks(SHELTER, southOf(SHELTER, km), "ios", LABELS), "Google Maps")).searchParams.get("travelmode");
  assert.equal(mode(2.4), "walking");
  assert.equal(mode(2.6), "driving");
});

test("shelterNavLinks without the visitor's location sets Apple Maps and Google Maps to driving and gives OpenStreetMap a pin of the point", () => {
  for (const me of [null, undefined]) for (const platform of ["android", "ios", "other"]) {
    const how = `me ${me}, platform ${platform}`;
    const links = RCB.shelterNavLinks(SHELTER, me, platform, LABELS);
    assert.equal(hrefOf(links, "Google Maps"), "https://www.google.com/maps/dir/?api=1&destination=52.2297,21.0122&travelmode=driving", how);
    assert.equal(links.some((a) => /\/directions|[?&]route=|dirflg=w|travelmode=walking/.test(a.href)), false, `${how}: no link asks for a route of the visitor`);
    // Apple Maps is on the iOS sheet and the desktop one; OpenStreetMap on the Android sheet and the desktop one
    if (platform !== "android") assert.equal(hrefOf(links, "Apple Maps"), `https://maps.apple.com/?daddr=52.2297,21.0122&dirflg=d&q=${ADDRESS}`, how);
    // no route from nowhere: the pin of the point, at zoom 18
    if (platform !== "ios") assert.equal(hrefOf(links, "OpenStreetMap"), "https://www.openstreetmap.org/?mlat=52.2297&mlon=21.0122#map=18/52.2297/21.0122", how);
  }
  // with a location, even 100 m away, the pin becomes a route on foot
  const close = southOf(SHELTER, 0.1);
  assert.equal(hrefOf(RCB.shelterNavLinks(SHELTER, close, "other", LABELS), "OpenStreetMap"), `https://www.openstreetmap.org/directions?engine=fossgis_osrm_foot&route=${at(close)};52.2297,21.0122`);
});

test("shelterNavLinks names the point by its address in the links, URL-encoded, or by the label the page passes when it has none", () => {
  const android = RCB.shelterNavLinks(SHELTER, null, "android", LABELS);
  assert.equal(android[0].href, `geo:52.2297,21.0122?q=52.2297,21.0122(${ADDRESS})`);
  // an app reads the address back from its q parameter: the spaces, the comma and the Polish letter survive
  assert.equal(new URL(android[0].href).searchParams.get("q"), `52.2297,21.0122(${SHELTER.addr})`);
  const ios = RCB.shelterNavLinks(SHELTER, null, "ios", LABELS);
  assert.equal(new URL(hrefOf(ios, "Apple Maps")).searchParams.get("q"), SHELTER.addr);
  // an ampersand in an address stays part of the name and does not start a parameter of its own
  const amp = { ...SHELTER, addr: "Piwnice & garaże, ul. Mickiewicza 2/4" };
  const href = hrefOf(RCB.shelterNavLinks(amp, null, "other", LABELS), "Apple Maps");
  assert.equal(new URL(href).searchParams.get("q"), amp.addr);
  assert.deepEqual([...new URL(href).searchParams.keys()], ["daddr", "dirflg", "q"]);
  // no address, or an empty one: the label of the page, in the language of the visitor
  for (const point of ["Punkt schronienia", "Shelter point", "Пункт сховища"]) {
    for (const p of [{ lat: 52.2297, lon: 21.0122 }, { lat: 52.2297, lon: 21.0122, addr: "" }]) {
      const first = RCB.shelterNavLinks(p, null, "android", { ...LABELS, point })[0];
      assert.equal(first.href, `geo:52.2297,21.0122?q=52.2297,21.0122(${encodeURIComponent(point)})`, JSON.stringify(p));
    }
  }
  // nothing of a name stays raw in a link: no space and no letter outside ASCII
  for (const a of [...android, ...ios, { href }]) assert.doesNotMatch(a.href, /[^!-~]/, a.href);
});

test("shelterNavLinks and WALK_KM are the ones of common.js: no page script keeps a map-app link or a walking limit of its own", () => {
  // docs/shelters.js built the five links in its navApps(), under a `const WALK_KM = 2.5` of its own
  const pages = readdirSync(new URL("../docs", import.meta.url)).filter((f) => f.endsWith(".js") && f !== "common.js");
  for (const f of pages) {
    const src = readFileSync(new URL("../docs/" + f, import.meta.url), "utf8");
    assert.doesNotMatch(src, /maps\.apple\.com|google\.com\/maps|waze\.com|openstreetmap\.org\/directions|openstreetmap\.org\/\?mlat|`geo:\$/, `${f}: keeps a map-app link of its own`);
  }
  const src = readFileSync(new URL("../docs/shelters.js", import.meta.url), "utf8");
  assert.match(src, /RCB\.shelterNavLinks\(\s*p,\s*S\.me,\s*ANDROID \? "android" : IOS \? "ios" : "other",/, "does not pass the point, the visitor's location and the platform to RCB.shelterNavLinks");
  assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+(?:shelterNavLinks|WALK_KM)\b/, "defines its own shelterNavLinks or WALK_KM");
  assert.match(src, /d <= RCB\.WALK_KM/, "the sheet's line on the route does not read RCB.WALK_KM");
});

// The changelog page (docs/changelog.js) labels each release as major/minor/patch and groups its changes in the
// page's order (breaking, feat, fix, perf, revert, other): both lived in docs/changelog.js where nothing ran them
// under node. They are RCB.bumpOf and RCB.changeGroups now.
test("bumpOf: 2.3.1 over 2.3.0 is patch", () => {
  assert.equal(RCB.bumpOf("2.3.1", "2.3.0"), "patch");
  assert.equal(RCB.bumpOf("1.37.4", "1.37.3"), "patch");
});

test("bumpOf: 2.4.0 over 2.3.9 is minor", () => {
  assert.equal(RCB.bumpOf("2.4.0", "2.3.9"), "minor");
  assert.equal(RCB.bumpOf("1.37.0", "1.36.5"), "minor");
});

test("bumpOf: 3.0.0 over 2.9.9 is major", () => {
  assert.equal(RCB.bumpOf("3.0.0", "2.9.9"), "major");
  assert.equal(RCB.bumpOf("2.0.0", "1.37.4"), "major");
});

test("bumpOf: empty string for the first release or an unreleased entry", () => {
  assert.equal(RCB.bumpOf("1.0.0", undefined), "");
  assert.equal(RCB.bumpOf("1.0.0", ""), "");
  assert.equal(RCB.bumpOf(null, "1.37.4"), "");
  assert.equal(RCB.bumpOf("", "1.37.4"), "");
});

test("changeGroups orders breaking, feat, fix, perf, revert, other and keeps each group's changes in arrival order", () => {
  const input = [
    { type: "docs", breaking: false, text: "update README" },
    { type: "revert", breaking: false, text: "undo cache change" },
    { type: "feat", breaking: true, text: "drop old query" },
    { type: "feat", breaking: false, text: "add filter" },
    { type: "test", breaking: false, text: "cover parser" },
  ];
  const grouped = RCB.changeGroups(input);
  assert.deepEqual(grouped.map((g) => g.group), ["breaking", "feat", "revert", "other"]);
  assert.deepEqual(grouped[0].changes, [input[2]], "breaking takes precedence over feat");
  assert.deepEqual(grouped[1].changes, [input[3]]);
  assert.deepEqual(grouped[2].changes, [input[1]]);
  assert.deepEqual(grouped[3].changes, [input[0], input[4]], "docs and test fall into other in arrival order");
  // all six groups in order when present, and an empty release gives no groups
  const all = [
    { type: "chore", text: "c" },
    { type: "revert", text: "r" },
    { type: "perf", text: "p" },
    { type: "fix", text: "x" },
    { type: "feat", text: "f" },
    { type: "fix", breaking: true, text: "b" },
  ];
  assert.deepEqual(RCB.changeGroups(all).map((g) => g.group), ["breaking", "feat", "fix", "perf", "revert", "other"]);
  assert.deepEqual(RCB.changeGroups([]), []);
});

test("bumpOf and changeGroups are the ones of common.js: changelog.js keeps no copy of either", () => {
  const src = readFileSync(new URL("../docs/changelog.js", import.meta.url), "utf8");
  assert.match(src, /\{[^}]*\bbumpOf\b[^}]*\}\s*=\s*RCB/, "does not take bumpOf from RCB");
  assert.match(src, /\{[^}]*\bchangeGroups\b[^}]*\}\s*=\s*RCB/, "does not take changeGroups from RCB");
  assert.match(src, /\bbumpOf\(rel\.version,\s*prev\)/, "does not call RCB.bumpOf");
  assert.match(src, /\bchangeGroups\(rel\.changes\)/, "does not call RCB.changeGroups");
  assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+(?:bumpOf|changeGroups|ORDER)\b/, "defines its own copy");
});

// The map page (docs/app.js) chooses what it paints and what it lists from its period: today in «Live» the alerts that
// are on now, today in «24 h» also the alerts of today and of the last 24 hours that have ended, a past day or period
// every alert that touched it. The rules came from live incidents (#229, #231, CAS-429, CAS-432) and lived in
// docs/app.js, which boots Leaflet on load, so nothing ran them under node. They are RCB.alertsOf and RCB.mapAlerts
// now; the page passes its state.
const MAP = { today: "2026-12-13", now: Date.parse("2026-12-13T03:00:00+01:00") }; // three in the morning in Warsaw
const mapRow = (id, status, started_at, last_at) => ({ id, category: "drill", status, started_at, ...(last_at ? { last_at } : {}) });
// what the strip keeps as on now, an active alert and a planned one alike: an exercise for tonight and an air alert
const LIVE = [mapRow("planned", "planned", "2026-12-13T23:30:00+01:00"), { ...mapRow("air-on", "active", "2026-12-13T02:45:00+01:00"), category: "air" }];
const COPY = [ // the archive as the copy on Pages holds it: its own rows of the two on now, and ones that are over
  mapRow("air-on", "active", "2026-12-13T02:45:00+01:00"), // another object with the id of a live alert
  mapRow("planned", "planned", "2026-12-13T23:30:00+01:00"),
  mapRow("ended-today", "ended", "2026-12-13T00:00:00+01:00"), // of today, with no hour on gov.pl
  mapRow("ended-2100", "ended", "2026-12-12T20:30:00+01:00", "2026-12-12T21:00:00+01:00"), // yesterday evening: 6 hours ago
  mapRow("ended-0100", "ended", "2026-12-12T00:30:00+01:00", "2026-12-12T01:00:00+01:00"), // yesterday night: 26 hours ago
  mapRow("yesterday-undated", "ended", "2026-12-12T00:00:00+01:00"), // yesterday, with no hour
  mapRow("began-before", "ended", "2026-12-09T12:00:00+01:00", "2026-12-11T10:00:00+01:00"), // for a past period
];
const mapState = (over) => ({ archive: COPY, live: { alerts: [] }, liveActive: LIVE, from: MAP.today, to: MAP.today, today: MAP.today, liveView: true, nowMs: MAP.now, ...over });
const mapIds = (rows) => rows.map((a) => a.id);

test("today in «Live» with the live list loaded: alertsOf and mapAlerts give that list alone", () => {
  const sel = mapState();
  assert.equal(RCB.alertsOf(sel), sel.liveActive);
  assert.equal(RCB.mapAlerts(sel), sel.liveActive);
  // not the copy's own rows of the same two alerts, nor the drill that ended today
  assert.deepEqual(mapIds(RCB.mapAlerts(sel)), ["planned", "air-on"]);
});

test("today in «Live» before the live list loads: only what the copy marks as on, active or planned, newest first", () => {
  const sel = mapState({ live: null, liveActive: [] });
  // the ones that touched today and are over stay out (#231); the exercise planned for tonight comes first, newest
  // first, though the copy lists this morning's alert before it
  assert.deepEqual(mapIds(RCB.alertsOf(sel)), ["planned", "air-on"]);
  assert.equal(RCB.alertsOf(sel)[1], COPY[0], "the copy's row, not another list's");
  assert.deepEqual(mapIds(RCB.mapAlerts(sel)), ["planned", "air-on"]);
  assert.equal(RCB.mapAlerts(sel).some((a) => a.ended), false, "nothing is marked ended in «Live»");
});

test("today in «24 h»: the alerts on now, then every alert of today and of the last 24 hours that has ended, marked and not repeated", () => {
  const sel = mapState({ liveView: false });
  const painted = RCB.mapAlerts(sel);
  assert.deepEqual(painted.map((a) => [a.id, a.ended === true]),
    [["planned", false], ["air-on", false], ["ended-today", true], ["ended-2100", true]]);
  // neither live alert is repeated from the copy's rows; the one from 26 hours ago and yesterday's with no hour stay out
  assert.equal(RCB.alertsOf(sel), sel.liveActive); // the list «Teraz» stays the alerts that are on now (#231)
  // The night the clocks go forward is 23 hours long: by its stamp yesterday's undated alert is 23.5 hours old at
  // 00:30, and only the missing hour keeps it out; a timed one of the same night is painted.
  const spring = mapState({
    today: "2027-03-28", from: "2027-03-28", to: "2027-03-28", liveView: false, liveActive: [], nowMs: Date.parse("2027-03-28T00:30:00+02:00"),
    archive: [mapRow("undated", "ended", "2027-03-27T00:00:00+01:00"), mapRow("timed", "ended", "2027-03-27T00:10:00+01:00", "2027-03-27T00:20:00+01:00")],
  });
  assert.deepEqual(RCB.mapAlerts(spring).map((a) => [a.id, a.ended === true]), [["timed", true]]);
});

test("a past day or a period gives every alert that touched it, as overlapping does, and marks none ended", () => {
  // liveView false is the «24 h» flag: a period that is not today alone paints no ended rows for it
  for (const [from, to] of [["2026-12-10", "2026-12-12"], ["2026-12-11", "2026-12-11"], ["2026-12-07", MAP.today]]) {
    for (const liveView of [true, false]) {
      const sel = mapState({ from, to, liveView }), want = RCB.overlapping(COPY, from, to, MAP.today);
      assert.ok(want.length > 0, `${from}..${to}: the copy holds an alert for it`);
      for (const rows of [RCB.alertsOf(sel), RCB.mapAlerts(sel)]) {
        assert.deepEqual(mapIds(rows), mapIds(want), `${from}..${to}, liveView ${liveView}`);
        assert.equal(rows.some((a) => a.ended), false, `${from}..${to}: an alert is marked ended`);
      }
    }
  }
  // the week that ends today, as «7 dni» gives it: today's alerts are in it too, among the copy's rows, newest first
  assert.deepEqual(mapIds(RCB.mapAlerts(mapState({ from: "2026-12-07", liveView: false }))),
    ["planned", "air-on", "ended-today", "ended-2100", "ended-0100", "yesterday-undated", "began-before"]);
});

test("alertsOf and mapAlerts are the ones of common.js: app.js keeps no copy of the selection", () => {
  const src = readFileSync(new URL("../docs/app.js", import.meta.url), "utf8");
  assert.match(src, /\{[^}]*\balertsOf\b[^}]*\}\s*=\s*RCB/, "does not take alertsOf from RCB");
  assert.match(src, /\{[^}]*\bmapAlerts\b[^}]*\}\s*=\s*RCB/, "does not take mapAlerts from RCB");
  assert.match(src, /\bpaint\(mapAlerts\(S\)\)/, "the map is not painted what mapAlerts returns");
  assert.match(src, /\bconst all = alertsOf\(S\)/, "the list «Teraz» does not take alertsOf");
  assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+(?:alertsOf|mapAlerts)\b/, "defines its own alertsOf or mapAlerts");
  assert.doesNotMatch(src, /ended:\s*true/, "marks the ended rows itself");
  assert.doesNotMatch(src, /a\.status === "active" \|\| a\.status === "planned"/, "filters the active rows of the copy itself");
});

test("geocodeQuery asks Nominatim for five results of Poland, in Polish, with no address breakdown", () => {
  // the query the shelters page's address search sends (dev-task #481): one place per line below
  const params = new URLSearchParams(RCB.geocodeQuery("Marszałkowska 1, Warszawa"));
  assert.deepEqual([...params.keys()].sort(),
    ["accept-language", "addressdetails", "countrycodes", "format", "limit", "q"]);
  assert.equal(params.get("q"), "Marszałkowska 1, Warszawa");
  assert.equal(params.get("format"), "jsonv2");
  assert.equal(params.get("countrycodes"), "pl");
  assert.equal(params.get("limit"), "5");
  assert.equal(params.get("accept-language"), "pl");
  assert.equal(params.get("addressdetails"), "0");
});

test("placeLabel drops the country, the voivodeship and postal codes, and keeps at most three parts", () => {
  assert.equal(RCB.placeLabel("Marszałkowska 1, Śródmieście, Warszawa, województwo mazowieckie, 00-001, Polska"),
    "Marszałkowska 1, Śródmieście, Warszawa");
  // more than three parts left after the cleanup: the label is cut at three
  assert.equal(RCB.placeLabel("Rynek, Stare Miasto, Gliwice, śląskie, województwo śląskie, 44-100, Polska"),
    "Rynek, Stare Miasto, Gliwice");
  // nothing to drop: the name comes back whole
  assert.equal(RCB.placeLabel("Kraków, małopolskie"), "Kraków, małopolskie");
});

test("geocodeQuery and placeLabel are the ones of common.js: shelters.js keeps no copy of them", () => {
  const src = readFileSync(new URL("../docs/shelters.js", import.meta.url), "utf8");
  assert.match(src, /RCB\.geocodeQuery\(q\)/, "geocode() does not build its query with RCB.geocodeQuery");
  assert.match(src, /RCB\.placeLabel\(x\.display_name\)/, "the results are not labelled with RCB.placeLabel");
  assert.doesNotMatch(src, /display_name\.split/, "splits display_name itself");
  assert.doesNotMatch(src, /countrycodes/, "builds the Nominatim query itself");
});

