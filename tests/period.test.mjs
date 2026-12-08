// Node test of the period logic of the map and history pages (docs/common.js: periodFromQuery, clampPeriod,
// span, isISO; historyPeriod, inPeriod, historyLink; overlapping, the one rule of the map and the analytics page)
// and of the map page's ?podklad= (baseFromQuery).
// Alone: node --test tests/period.test.mjs ; CI runs every tests/*.test.mjs in its "Node tests" step.
import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";

const source = readFileSync(new URL("../docs/common.js", import.meta.url), "utf8");
const RCB = new Function("document", `${source}\n;return RCB;`)({ querySelector: () => null });
const TODAY = "2026-11-23", START = "2021-01-01";

test("isISO accepts real calendar days only", () => {
  for (const ok of ["2026-11-23", "2024-02-29", "2021-01-01"]) assert.equal(RCB.isISO(ok), true, ok);
  for (const bad of ["2026-02-31", "2026-13-01", "2025-02-29", "23.11.2026", "2026-11-2", "", null, undefined]) {
    assert.equal(RCB.isISO(bad), false, String(bad));
  }
});

test("no query opens today alone", () => {
  assert.deepEqual(RCB.periodFromQuery("", TODAY), { from: TODAY, to: TODAY });
  assert.deepEqual(RCB.periodFromQuery("?kategoria=air", TODAY), { from: TODAY, to: TODAY });
});

test("?od=&do= opens a period; ?od alone runs to today", () => {
  assert.deepEqual(RCB.periodFromQuery("?od=2026-11-01&do=2026-11-10", TODAY), { from: "2026-11-01", to: "2026-11-10" });
  assert.deepEqual(RCB.periodFromQuery("?od=2026-11-01", TODAY), { from: "2026-11-01", to: TODAY });
  assert.deepEqual(RCB.periodFromQuery("?do=2026-11-10", TODAY), { from: "2026-11-10", to: "2026-11-10" });
});

test("today opens in the Live view; ?tryb=24h opens «24 h» (CAS-432)", () => {
  for (const live of ["", "?tryb=live", "?tryb=", "?kategoria=air&podklad=esri", "?tryb=LIVE"]) assert.equal(RCB.liveFromQuery(live), true, live);
  for (const h24 of ["?tryb=24h", "?tryb=24h&kategoria=air"]) assert.equal(RCB.liveFromQuery(h24), false, h24);
});

test("old ?dzien= links open one day, and ?do= wins over ?dzien=", () => {
  assert.deepEqual(RCB.periodFromQuery("?dzien=2026-10-21", TODAY), { from: "2026-10-21", to: "2026-10-21" });
  assert.deepEqual(RCB.periodFromQuery("?dzien=2026-10-21&od=2026-10-01", TODAY), { from: "2026-10-01", to: "2026-10-21" });
  assert.deepEqual(RCB.periodFromQuery("?dzien=2026-10-21&do=2026-10-25", TODAY).to, "2026-10-25");
});

test("garbage in the query falls back to today instead of breaking the page", () => {
  assert.deepEqual(RCB.periodFromQuery("?od=wczoraj&do=2026-02-31", TODAY), { from: TODAY, to: TODAY });
  assert.deepEqual(RCB.periodFromQuery("?od=%3Cscript%3E&dzien=", TODAY), { from: TODAY, to: TODAY });
});

test("clampPeriod swaps a backwards period and cuts it to the archive", () => {
  assert.deepEqual(RCB.clampPeriod("2026-11-10", "2026-11-01", START, TODAY), { from: "2026-11-01", to: "2026-11-10" });
  assert.deepEqual(RCB.clampPeriod("2019-05-01", "2026-11-10", START, TODAY), { from: START, to: "2026-11-10" });
  assert.deepEqual(RCB.clampPeriod("2026-11-01", "2027-03-01", START, TODAY), { from: "2026-11-01", to: TODAY });
});

test("clampPeriod keeps a period that lies wholly outside the archive as a one-day period at its edge", () => {
  assert.deepEqual(RCB.clampPeriod("2030-01-01", "2030-02-01", START, TODAY), { from: TODAY, to: TODAY });
  assert.deepEqual(RCB.clampPeriod("2010-01-01", "2010-02-01", START, TODAY), { from: START, to: START });
});

// ---------- the base layer of the map page: ?podklad= (#178) ----------

test("baseFromQuery: no ?podklad=, an empty one or mapa is the grey canvas; a known value is that base", () => {
  assert.equal(RCB.baseFromQuery(""), "mapa");
  assert.equal(RCB.baseFromQuery("?srodek=50.06140,19.93808&zoom=6&pozary=1"), "mapa");
  assert.equal(RCB.baseFromQuery("?podklad="), "mapa");
  assert.equal(RCB.baseFromQuery("?podklad=mapa"), "mapa");
  for (const b of ["esri", "nasa", "sentinel"]) assert.equal(RCB.baseFromQuery(`?podklad=${b}&srodek=50.06140,19.93808`), b, b);
});

test("baseFromQuery: a value that names no base is null, so the page keeps its default base instead of a layer", () => {
  for (const bad of ["xyz", "ESRI", "esri%20", "map", "wayback", "sentinel-2", "%3Cscript%3E"]) {
    assert.equal(RCB.baseFromQuery(`?podklad=${bad}`), null, bad);
  }
  assert.equal(RCB.baseFromQuery("?podklad=esri&podklad=xyz"), "esri"); // a repeated parameter: the first one counts, as URLSearchParams.get reads it
  assert.equal(RCB.baseFromQuery("?podklad=xyz&podklad=nasa"), null);
});

test("BASES is the list of the page's radio boxes, in their order: a new base is known to ?podklad= or fails here", () => {
  const html = readFileSync(new URL("../docs/index.html", import.meta.url), "utf8");
  const radios = [...html.matchAll(/<input type="radio" name="base" value="([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(RCB.BASES, radios);
  assert.equal(RCB.BASES[0], "mapa"); // the default, the one viewURL leaves out of the URL
});

test("the map page gives setBase only a base that baseFromQuery named, never the raw ?podklad= value", () => {
  const app = readFileSync(new URL("../docs/app.js", import.meta.url), "utf8");
  // an unknown value once reached setBase and fell through to its last branch, the Wayback imagery, while the
  // radio still said «Mapa» (#178). A boolean each: a failed match on the whole file would print all of it
  const has = (re) => re.test(app);
  assert.equal(has(/setBase\([^)]*q\.get\(/), false, "setBase is given the raw ?podklad= value again");
  assert.equal(has(/const wantBase = baseFromQuery\(location\.search\);/), true, "?podklad= is not read through baseFromQuery");
  assert.equal(has(/if \(wantBase && wantBase !== "mapa"\) setBase\(wantBase\);/), true, "setBase is not given the base baseFromQuery named");
});

// ---------- the start of the map page: what waits for the live service and what does not (#229) ----------

test("the map page draws the period of the URL, rcb:ready and its layers before the strip answers; today's map takes the live list after", async () => {
  // docs/app.js needs Leaflet and the page, so the end of main() alone runs here: from reading the URL to the end of
  // the function, with the real day helpers and a stub for the rest. The strip is a promise the test answers.
  // Until #229 all of it waited for the strip, and a live service that hung (6 s, then 2.5 s in #230) held the map blank.
  const app = readFileSync(new URL("../docs/app.js", import.meta.url), "utf8");
  const days = app.slice(app.indexOf("const DAY_MS ="), app.indexOf("// the weekday"));
  assert.ok(days.length < 500, "the day helpers were not found in docs/app.js");
  const { addDays, dayDiff } = new Function(`${days}\n;return { addDays, dayDiff };`)();
  const from = app.indexOf("  const { from: wantFrom, to: wantTo } = periodFromQuery(location.search, S.today);");
  const to = app.indexOf("\n}\n\nmain().catch(", from);
  assert.ok(from !== -1 && to !== -1, "the end of main() was not found in docs/app.js");
  const start = (search) => {
    const log = [];
    let answer;
    const S = { today: TODAY, start: START, from: null, to: null, base: "mapa", fires: false };
    const q = new URLSearchParams(search);
    const names = {
      periodFromQuery: RCB.periodFromQuery, liveFromQuery: RCB.liveFromQuery, location: { search }, S, baseFromQuery: RCB.baseFromQuery, CAT: { air: "Powietrze" }, q,
      isISO: RCB.isISO, addDays, dayDiff, nDays: () => dayDiff(S.start, S.today) + 1, todayISO: () => TODAY,
      $: () => ({ checked: false }), document: { querySelector: () => ({ checked: false }), addEventListener() {} },
      window: {}, map: { on() {} }, view: null, viewURL() {}, setInterval() {}, spark() {},
      setPeriod: (f, t, push, live) => { log.push(`setPeriod ${f}..${t}${live ? " live" : ""}`); S.from = f; S.to = t; },
      place: (f, t) => { log.push(`place ${f}..${t}`); S.from = f; S.to = t; },
      setBase: (b) => log.push(`setBase ${b}`), fires: () => log.push("fires"),
      dispatchEvent: (e) => log.push(`event ${e.type}`),
      RCB: { strip: () => { log.push("strip"); return new Promise((ok) => { answer = ok; }); } },
    };
    const done = new Function(...Object.keys(names), `return (async () => {\n${app.slice(from, to)}\n})();`)(...Object.values(names));
    return { log, S, answer: (res) => { answer(res); return done; } };
  };
  // a past day with the layers of the URL: all of it is drawn while the strip still waits, and nothing is redone after
  const past = start("?dzien=2026-11-20&podklad=esri&pozary=1");
  assert.deepEqual(past.log, ["setPeriod 2026-11-20..2026-11-20 live", "event rcb:ready", "setBase esri", "fires", "strip"]);
  await past.answer({ data: { alerts: [] }, meta: {}, active: [{ id: 1 }] });
  assert.equal(past.S.liveActive[0].id, 1, "the live list is kept for the tooltips and the list of today");
  assert.deepEqual(past.log.slice(5), [], "a past day takes nothing from the live list: no repaint");
  // today: drawn at once, then repainted with the live list when the strip answers
  const now = start("");
  assert.deepEqual(now.log, [`setPeriod ${TODAY}..${TODAY} live`, "event rcb:ready", "strip"]);
  await now.answer({ data: { alerts: [] }, meta: {}, active: [] });
  assert.deepEqual(now.log.slice(3), [`place ${TODAY}..${TODAY}`]);
  // ?tryb=24h: today in the «24 h» view, drawn at once like Live
  assert.deepEqual(start("?tryb=24h").log, [`setPeriod ${TODAY}..${TODAY}`, "event rcb:ready", "strip"]);
  // the strip that fails (neither the service nor the copy on Pages answered): the map stays as it was drawn
  const failed = start("?dzien=2026-11-20");
  await failed.answer(null);
  assert.deepEqual(failed.log, ["setPeriod 2026-11-20..2026-11-20 live", "event rcb:ready", "strip"]);
});

// ---------- today before the live list answers: what the copy marks as on, not all that touched today (#231) ----------

test("alertsOf: today without the live list holds the copy's active and planned alerts, not one that ended today; a past day shows all", () => {
  // Since #229 today's map is drawn before the strip answers, with S.live null. That first paint fell back to every
  // archive alert that touched today: an air alert that ended hours ago blinked as on, under «Teraz», until the list came.
  const app = readFileSync(new URL("../docs/app.js", import.meta.url), "utf8");
  const from = app.indexOf("const isToday = () =>"), to = app.indexOf("const regionsOf =");
  assert.ok(from !== -1 && to > from, "alertsOf was not found in docs/app.js");
  const at = (d, hm) => `${d}T${hm}:00+01:00`;
  const S = {
    today: TODAY, from: TODAY, to: TODAY, live: null, liveActive: [],
    archive: [ // the shape of data/archive.json: a status, started_at and last_at, no regions
      { id: "ended-today", status: "ended", started_at: at(TODAY, "22:56"), last_at: at(TODAY, "23:54") },
      { id: "expired-today", status: "expired", started_at: at("2026-11-22", "23:00"), last_at: at(TODAY, "01:00") },
      { id: "on", status: "active", started_at: at("2026-11-22", "10:00"), last_at: at("2026-11-22", "12:00") },
      { id: "planned", status: "planned", started_at: at(TODAY, "23:30"), last_at: at(TODAY, "23:30") },
      { id: "old", status: "expired", started_at: at("2026-11-20", "08:00"), last_at: at("2026-11-20", "09:00") },
    ],
  };
  // the slice names the helpers of docs/common.js as the page does (it destructures them from RCB): passed in here
  const { alertsOf } = new Function("S", "span", "overlapping", `${app.slice(from, to)}\n;return { alertsOf };`)(S, RCB.span, RCB.overlapping);
  const ids = () => alertsOf().map((a) => a.id);
  // without the live list: what strip() keeps from the copy too, newest first; the two that touched today and are over stay out
  assert.deepEqual(ids(), ["planned", "on"]);
  // with it: the live list alone
  S.live = { alerts: [] };
  S.liveActive = [{ id: "live", status: "active", started_at: at(TODAY, "12:00"), last_at: at(TODAY, "12:00") }];
  assert.deepEqual(ids(), ["live"]);
  // a past day takes nothing from the live list: every alert that touched it, as before (#385: through overlapping)
  S.from = S.to = "2026-11-22";
  assert.deepEqual(ids(), ["expired-today", "on"]);
  S.live = null;
  S.from = S.to = "2026-11-20";
  assert.deepEqual(ids(), ["old"]);
});

// ---------- the history page: the same ?od=&do=, with the whole archive as the default (#52) ----------

test("historyPeriod reads ?od=&do= as the map does; no date is the whole archive", () => {
  assert.deepEqual(RCB.historyPeriod(""), { from: null, to: null });
  assert.deepEqual(RCB.historyPeriod("?powiat=dolnoslaskie%2Fzgorzelecki&cat=air"), { from: null, to: null });
  assert.deepEqual(RCB.historyPeriod("?od=2026-11-01&do=2026-11-07"), { from: "2026-11-01", to: "2026-11-07" });
  assert.deepEqual(RCB.historyPeriod("?od=2026-11-01"), { from: "2026-11-01", to: null }); // od alone runs on
  assert.deepEqual(RCB.historyPeriod("?do=2026-11-07"), { from: "2026-11-07", to: "2026-11-07" }); // do alone is that day
  assert.deepEqual(RCB.historyPeriod("?dzien=2026-11-07"), { from: "2026-11-07", to: "2026-11-07" }); // the old one-day link, as on the map
});

test("historyPeriod ignores a date that is not a real day and swaps a backwards pair", () => {
  assert.deepEqual(RCB.historyPeriod("?od=wczoraj&do=2026-02-31"), { from: null, to: null });
  assert.deepEqual(RCB.historyPeriod("?od=%3Cscript%3E&do="), { from: null, to: null });
  assert.deepEqual(RCB.historyPeriod("?od=bad&do=2026-11-07"), { from: "2026-11-07", to: "2026-11-07" }); // the good end still counts
  assert.deepEqual(RCB.historyPeriod("?od=2026-11-07&do=2026-11-01"), { from: "2026-11-01", to: "2026-11-07" });
});

test("inPeriod keeps the alerts published on the period's days, both ends included; no period keeps all", () => {
  const week = RCB.historyPeriod("?od=2026-11-01&do=2026-11-07");
  const kept = (per, date) => RCB.inPeriod({ date }, per);
  for (const d of ["2026-11-01", "2026-11-04", "2026-11-07"]) assert.equal(kept(week, d), true, d);
  for (const d of ["2026-10-31", "2026-11-08"]) assert.equal(kept(week, d), false, d);
  const whole = RCB.historyPeriod("?q=Gostyń");
  for (const d of ["2019-01-01", "2026-11-07", "2026-11-23"]) assert.equal(kept(whole, d), true, d);
  const open = RCB.historyPeriod("?od=2026-11-01");
  assert.equal(kept(open, "2026-11-23"), true);
  assert.equal(kept(open, "2026-10-31"), false);
});

test("historyLink: the map's «pełna historia» keeps a chosen day or period, and opens the plain page today and on the whole archive", () => {
  const link = (from, to) => RCB.historyLink(from, to, START, TODAY);
  assert.equal(link(TODAY, TODAY), "historia.html");
  assert.equal(link(START, TODAY), "historia.html");
  assert.equal(link("2026-11-07", "2026-11-07"), "historia.html?od=2026-11-07&do=2026-11-07");
  assert.equal(link("2026-11-01", "2026-11-07"), "historia.html?od=2026-11-01&do=2026-11-07");
  assert.equal(link("2026-11-17", TODAY), "historia.html?od=2026-11-17&do=2026-11-23"); // a preset that ends today is a period too
  // what a link carries is what the archive page reads back
  const carried = link("2026-11-01", "2026-11-07").slice("historia.html".length);
  assert.deepEqual(RCB.historyPeriod(carried), { from: "2026-11-01", to: "2026-11-07" });
});

test("span: an ended alert covers its days; an active or planned one runs to today", () => {
  const a = (status, s, l) => ({ status, started_at: s, last_at: l });
  assert.deepEqual(RCB.span(a("ended", "2026-11-20T10:00:00+01:00", "2026-11-20T12:00:00+01:00"), TODAY), ["2026-11-20", "2026-11-20"]);
  assert.deepEqual(RCB.span(a("expired", "2026-11-19T23:00:00+01:00", "2026-11-21T01:00:00+01:00"), TODAY), ["2026-11-19", "2026-11-21"]);
  assert.deepEqual(RCB.span(a("active", "2026-11-19T10:00:00+01:00", "2026-11-19T12:00:00+01:00"), TODAY), ["2026-11-19", TODAY]);
  assert.deepEqual(RCB.span(a("planned", "2026-11-23T08:00:00+01:00", "2026-11-23T08:00:00+01:00"), TODAY), [TODAY, TODAY]);
});

test("span: a missing last_at or one before the start never gives an end before the start", () => {
  assert.deepEqual(RCB.span({ status: "ended", started_at: "2026-11-20T10:00:00+01:00" }, TODAY), ["2026-11-20", "2026-11-20"]);
  assert.deepEqual(RCB.span({ status: "ended", started_at: "2026-11-20T10:00:00+01:00", last_at: "2026-11-19T10:00:00+01:00" }, TODAY),
    ["2026-11-20", "2026-11-20"]);
});

// ---------- one rule for the alerts of a period: the map's and the analytics page's (#385) ----------
// Until #385 the analytics page took an alert by its start alone (inPeriod of docs/analytics.js) while the map's
// alertsOf went by span(): an alert that began before the period and was updated in it was on the map for the
// same ?od=&do= and missing from the cards. Both call RCB.overlapping now.

const row = (id, status, started, last) => ({ id, status, started_at: `${started}T10:00:00+01:00`, last_at: last && `${last}T12:00:00+01:00` });

test("overlapping: an alert is in a period when its span meets the period's days, wherever it began; newest first", () => {
  const all = [ // oldest first: the order of the rows is the function's to give
    row("still-on", "active", "2026-10-01"),
    row("ended-before", "ended", "2026-11-01", "2026-11-12"),
    row("began-before", "ended", "2026-11-03", "2026-11-15"),
    row("began-in", "ended", "2026-11-14", "2026-11-16"),
    row("on-since", "active", "2026-11-20"),
    row("planned-after", "planned", "2026-11-24"),
  ];
  const ids = (rows) => rows.map((a) => a.id);
  const of = (from, to) => RCB.overlapping(all, from, to, TODAY);
  // 13 to 23 November: the one that began ten days before the period and was last updated two days after its start is
  // in, and the active one that began before it; the one that ended the day before the period is out; newest first
  assert.deepEqual(ids(of("2026-11-13", "2026-11-23")), ["on-since", "began-in", "began-before", "still-on"]);
  // in no period that ends before its start, and in the one that holds that day
  for (const [from, to] of [["2026-10-20", "2026-11-02"], ["2026-11-01", "2026-11-02"]]) assert.equal(ids(of(from, to)).includes("began-before"), false, `${from}..${to}`);
  assert.equal(ids(of("2026-10-20", "2026-11-03")).includes("began-before"), true, "the day it began is in the period");
  // the day an alert ended is in, the day after is out; a planned alert counts from the day it is planned for
  assert.equal(ids(of("2026-11-12", "2026-11-12")).includes("ended-before"), true, "the day it ended");
  assert.equal(ids(of("2026-11-13", "2026-11-13")).includes("ended-before"), false, "the day after it ended");
  assert.equal(ids(of("2026-11-13", "2026-11-23")).includes("planned-after"), false, "planned after the period");
  assert.equal(ids(of("2026-11-13", "2026-11-24")).includes("planned-after"), true, "planned on its last day");
});

test("analytics: inPeriod counts the period's days as the map's preset does, and the same number of days before, by the span", () => {
  // docs/analytics.js needs the page, so inPeriod alone runs here, with the helpers it names passed in as the page
  // has them above it
  const ana = readFileSync(new URL("../docs/analytics.js", import.meta.url), "utf8");
  const from = ana.indexOf("function inPeriod("), to = ana.indexOf("function delta(");
  assert.ok(from !== -1 && to > from, "inPeriod was not found in docs/analytics.js");
  const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const { inPeriod } = new Function("overlapping", "startOfDay", "DAY", `${ana.slice(from, to)}\n;return { inPeriod };`)(RCB.overlapping, startOfDay, 86400000);
  const all = [ // newest first, as the page sorts the archive
    row("november", "ended", "2026-11-10", "2026-11-10"),
    row("began-before", "ended", "2026-10-20", "2026-10-26"), // began before the period and was updated in it
    row("first-day", "ended", "2026-10-25", "2026-10-25"),
    row("before", "ended", "2026-10-10", "2026-10-11"),
    { id: "still-on", status: "active", started_at: "2026-08-01T10:00:00" }, // the oldest; in the browser's own time, as now
  ];
  const now = new Date(2026, 10, 23, 0, 30); // 23 November, half an hour after midnight
  const ids = (rows) => rows.map((a) => a.id);
  const cur = inPeriod(all, 30, now);
  // 30 days that end today, the map's «30 dni» (app.js: addDays(today, 1 - 30) to today): 25.10 to 23.11, from at midnight
  assert.deepEqual([cur.from.getFullYear(), cur.from.getMonth(), cur.from.getDate(), cur.from.getHours()], [2026, 9, 25, 0]);
  assert.equal(cur.days, 30);
  // by the start alone (20.10 10:00 is before now less 30 days, 24.10 00:30) «began-before» was in neither count
  assert.deepEqual(ids(cur.rows), ["november", "first-day", "began-before", "still-on"]);
  // the 30 days before, 25.09 to 24.10: what began in them, and what ran on into the period or still does
  assert.deepEqual(ids(cur.prev), ["began-before", "before", "still-on"]);
  // the whole archive: every row, no period before it, from the oldest alert; its length in days as before
  const whole = inPeriod(all, "all", now);
  assert.equal(whole.rows, all);
  assert.equal(whole.prev, null);
  assert.equal(whole.from.getTime(), new Date("2026-08-01T10:00:00").getTime());
  assert.equal(whole.days, 114); // 114 days less 9 h 30 min, rounded as stats() did
});

test("the map and the analytics page both give a period to overlapping: neither keeps a rule of its own", () => {
  const read = (f) => readFileSync(new URL("../docs/" + f, import.meta.url), "utf8");
  const app = read("app.js"), ana = read("analytics.js");
  for (const [f, src] of [["app.js", app], ["analytics.js", ana]]) {
    assert.match(src, /\{[^}]*\boverlapping\b[^}]*\}\s*=\s*RCB/, `${f}: does not take overlapping from RCB`);
  }
  const of = app.slice(app.indexOf("function alertsOf("), app.indexOf("const regionsOf ="));
  assert.match(of, /\n {2}return overlapping\(S\.archive, from, to, S\.today\);\n\}/, "alertsOf does not end by giving the period to overlapping");
  assert.doesNotMatch(of, /return s <= to && e >= from/, "alertsOf keeps the period rule of its own");
  // the analytics page: the period and the one before it, both through overlapping
  const period = ana.slice(ana.indexOf("function inPeriod("), ana.indexOf("function delta("));
  assert.equal((period.match(/\boverlapping\(/g) || []).length, 2, "inPeriod does not take both periods from overlapping");
  assert.doesNotMatch(period, /\.filter\(/, "inPeriod keeps a filter of its own");
});
