// Node test for the incursions of the map page: the geometry of a flight and the sentence of origin of a weapon,
// RCB.routeTrack, RCB.routeAt, RCB.routeShifted and RCB.raidOrigin of docs/common.js (no npm, just node:test).
// docs/attacks.js plays a case of events/incursions.json and needs Leaflet, a map and the page on load, so nothing
// ran its geometry under node; the four work on points a caller projects (dev-task #417).
// Run by `node --test tests/*.test.mjs`; alone: node --test tests/attacks.test.mjs
import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";

// docs/common.js is a plain script: an IIFE over `const RCB`. The pages load docs/i18n.js (the shared chrome) and
// docs/i18n-map.js (the texts of the map page, map.raid.* among them) before it; no ?lang and no stored choice is
// Polish. Evaluate the three with a document stub whose querySelector answers null, then return RCB.
const read = (p) => readFileSync(new URL("../docs/" + p, import.meta.url), "utf8");
const RCB = new Function("document", `${read("i18n.js")}\n${read("i18n-map.js")}\n${read("common.js")}\n;return RCB;`)({ querySelector: () => null });

// a projected point as Leaflet's Point: x, y and its distance to another
const point = (x, y) => ({ x, y, distanceTo: (q) => Math.hypot(q.x - x, q.y - y) });
// the routes of the geometry tests are already in pixels, y down as on screen: the projection is the identity
const pixels = ([x, y]) => point(x, y);
const xy = (p) => [p.x, p.y];
const near = (a, b, eps, what) => assert.ok(Math.abs(a - b) < eps, `${what}: ${a} is not ${b}`);
// north ten pixels, then east ten: two legs of the same length, so a share of the route is easy to place
const CORNER = [[0, 0], [0, -10], [10, -10]];

test("routeTrack gives the length before each point and the whole length; a route of one point has the length 1", () => {
  const t = RCB.routeTrack(CORNER, pixels);
  assert.deepEqual(t.pts.map(xy), CORNER, "the points as projected, in their order");
  assert.deepEqual(t.cum, [0, 10, 20], "nothing before the first point, the first leg before the second");
  assert.equal(t.len, 20);
  near(RCB.routeTrack([[0, 0], [3, 4]], pixels).len, 5, 1e-12, "a diagonal leg counts its true length");
  const lone = RCB.routeTrack([[3, 4]], pixels);
  assert.deepEqual(lone.cum, [0]);
  assert.equal(lone.len, 1, "no length to share: 1, so a share of the route is never 0 / 0");
});

test("routeAt: half the route is the corner, a quarter the middle of the first leg, 0 and 1 the first and the last point", () => {
  const at = (f) => RCB.routeAt(RCB.routeTrack(CORNER, pixels), f);
  let a = at(0.5);
  assert.deepEqual(xy(a.p), [0, -10], "the corner");
  assert.equal(a.i, 1, "the end of the first leg");
  a = at(0.25);
  assert.deepEqual(xy(a.p), [0, -5], "the middle of the first leg");
  assert.equal(a.i, 1);
  near(a.k, 0.5, 1e-12, "half way along that leg");
  a = at(0);
  assert.deepEqual(xy(a.p), [0, 0], "the first point");
  assert.equal(a.i, 1);
  assert.equal(a.k, 0);
  a = at(1);
  assert.deepEqual(xy(a.p), [10, -10], "the last point");
  assert.equal(a.i, 2, "the end of the second leg");
  assert.equal(a.k, 1);
  a = at(0.75);
  assert.deepEqual(xy(a.p), [5, -10], "the middle of the second leg");
  assert.equal(a.i, 2);
});

test("routeAt: the heading is 0 (north) on the first leg and 90 (east) on the second, clockwise as on screen", () => {
  const t = RCB.routeTrack(CORNER, pixels);
  near(RCB.routeAt(t, 0.25).deg, 0, 1e-9, "north");
  near(RCB.routeAt(t, 0.75).deg, 90, 1e-9, "east");
  // the heading turns the icon, which points north: south is 180, west -90 (the same turn as 270), south-east 135
  const heading = (path) => RCB.routeAt(RCB.routeTrack(path, pixels), 0.5).deg;
  near(heading([[0, 0], [0, 10]]), 180, 1e-9, "south (y is down)");
  near(heading([[0, 0], [-10, 0]]), -90, 1e-9, "west");
  near(heading([[0, 0], [10, 10]]), 135, 1e-9, "south-east");
});

test("routeAt: a route of one point gives that point at any share", () => {
  const lone = RCB.routeTrack([[3, 4]], pixels);
  for (const f of [0, 0.5, 1]) assert.deepEqual(xy(RCB.routeAt(lone, f).p), [3, 4], `f = ${f}`);
});

// a shift is off ground degrees, as a latitude is: that many degrees to the west are off / cos(latitude) of longitude
const cos = (lat) => Math.cos(lat * Math.PI / 180);

test("routeShifted: no shift gives the same path; a flight due north moves off degrees to the west, one due east off degrees to the north", () => {
  const north = [[50, 20], [51, 20]], east = [[50, 20], [50, 21]];
  assert.equal(RCB.routeShifted(north, 0), north, "the same path, not a copy");
  const west = RCB.routeShifted(north, 0.1);
  assert.equal(west.length, north.length);
  west.forEach((p, i) => {
    assert.equal(p[0], north[i][0], `point ${i} stays on its latitude`);
    near((p[1] - north[i][1]) * cos(p[0]), -0.1, 1e-9, `point ${i}, in degrees to the west`);
  });
  const up = RCB.routeShifted(east, 0.1);
  up.forEach((p, i) => {
    near(p[0] - east[i][0], 0.1, 1e-9, `point ${i}, in degrees to the north`);
    assert.equal(p[1], east[i][1], `point ${i} stays on its longitude`);
  });
  // the left of the flight: a negative shift is its right, east of a flight due north
  assert.ok(RCB.routeShifted(north, -0.1).every((p, i) => p[1] > north[i][1]), "east of the route");
});

test("routeShifted: the first and the last point move too, each along its own leg; a corner takes the direction across it", () => {
  const bend = [[50, 20], [51, 20], [51, 21]];
  const moved = RCB.routeShifted(bend, 0.1);
  assert.equal(moved[0][0], 50, "the first point: west of the leg due north");
  assert.ok(moved[0][1] < 20, "the first point: west of the leg due north");
  near(moved[2][0] - bend[2][0], 0.1, 1e-9, "the last point: north of the leg due east");
  assert.equal(moved[2][1], 21, "the last point: north of the leg due east");
  assert.ok(moved[1][0] > 50 && moved[1][1] < 20, "the corner: to the left of the line from the first point to the last, north and west");
  // a two-point route: both points take the same direction, so the shifted route is the same leg, moved
  const two = RCB.routeShifted([[50, 20], [50, 21]], 0.1);
  near(two[1][1] - two[0][1], 1, 1e-12, "as long as before");
  assert.deepEqual([two[0][0], two[1][0]].map((v) => v.toFixed(9)), ["50.100000000", "50.100000000"], "both moved north alike");
});

test("raidOrigin: a Russian missile over Ukraine is «odpalona z Rosji, przeleciała nad Ukrainą», never «z Ukrainy»", () => {
  // the rule of AGENTS.md: from is the country that launched it, via the one it only flew over before Poland
  const s = RCB.raidOrigin({ kind: "missile", from: "Russia", via: "Ukraine" }, RCB.t);
  assert.equal(s, "odpalona z Rosji, przeleciała nad Ukrainą");
  assert.doesNotMatch(s, /z Ukrainy/, "the transit country is never the origin");
  assert.equal(RCB.raidOrigin({ kind: "drone", from: "Russia-Kaliningrad", via: "Belarus" }, RCB.t), "wystrzelony z obwodu królewieckiego (Rosja), przeleciał nad Białorusią");
});

test("raidOrigin: a weapon without via has the first clause alone; Ukraine's own air defence reads «podczas rosyjskiego ataku» and no clause of a launch", () => {
  // the Bartoszyce drone of 2026-05-09, with no via at all and with via: null (as the file writes it)
  const drone = { kind: "drone", from: "Russia-Kaliningrad" };
  assert.equal(RCB.raidOrigin(drone, RCB.t), "wystrzelony z obwodu królewieckiego (Rosja)");
  assert.equal(RCB.raidOrigin({ ...drone, via: null }, RCB.t), "wystrzelony z obwodu królewieckiego (Rosja)");
  // Przewodów, 2022-11-15: from: Ukraine is the air defence of Ukraine, during Russia's attack
  assert.equal(RCB.raidOrigin({ kind: "missile", role: "air_defense", from: "Ukraine" }, RCB.t), "podczas rosyjskiego ataku");
  // a country that has no text of its own adds no clause
  assert.equal(RCB.raidOrigin({ kind: "drone", from: "Nowhere" }, RCB.t), "", "nothing to say");
  assert.equal(RCB.raidOrigin({ kind: "missile", from: "Russia", via: "Nowhere" }, RCB.t), "odpalona z Rosji");
});

test("raidOrigin reads the page's language: English «launched from Russia, flew over Ukraine», Ukrainian «запущена з Росії, пролетіла над Україною»", () => {
  const w = { kind: "missile", from: "Russia", via: "Ukraine" };
  assert.equal(RCB.raidOrigin(w, (k, p) => RCB.t(k, p, "en")), "launched from Russia, flew over Ukraine");
  assert.equal(RCB.raidOrigin(w, (k, p) => RCB.t(k, p, "uk")), "запущена з Росії, пролетіла над Україною");
  assert.equal(RCB.raidOrigin({ kind: "missile", role: "air_defense", from: "Ukraine" }, (k, p) => RCB.t(k, p, "en")), "during a Russian attack");
});

test("every weapon of events/incursions.json gets its sentence in the three languages: a launcher or a transit country without a text would show none", () => {
  const weapons = JSON.parse(read("events/incursions.json")).events.flatMap((e) => e.weapons || []);
  assert.ok(weapons.length >= 5, `${weapons.length} weapons`);
  // the three forms that make a transit country the origin (tests/test_incursions.py refuses the first in the texts of the file)
  const WRONG = /\bz Ukrainy|from Ukraine|з України/i;
  for (const code of ["pl", "en", "uk"]) {
    const tr = (k, p) => RCB.t(k, p, code);
    for (const w of weapons) {
      const s = RCB.raidOrigin(w, tr);
      assert.ok(s, `${w.label_pl} (${code}): no sentence`);
      if (w.role === "air_defense") continue;
      assert.ok(s.includes(tr("map.raid.from." + w.from)), `${w.label_pl} (${code}): the launcher is named`);
      const via = w.via && tr("map.raid.flew." + w.kind, { via: tr("map.raid.via." + w.via) });
      assert.equal(Boolean(via) && s.includes(via), Boolean(w.via), `${w.label_pl} (${code}): the clause of the flight when via is set, and only then`);
      assert.doesNotMatch(s, WRONG, `${w.label_pl} (${code}): the transit country is not the origin`);
    }
  }
});

test("the geometry and the sentence of origin are the ones of common.js: attacks.js keeps no copy of the four", () => {
  // docs/attacks.js carried track, at, shifted and origin next to its flight; nothing ran them under node
  const src = read("attacks.js");
  assert.doesNotMatch(src, /(?:^|[^\w.{])(?:const|let|var|function)\s+(?:track|at|shifted|origin|routeTrack|routeAt|routeShifted|raidOrigin)\b/, "defines a copy of one of the four");
  for (const name of ["routeTrack", "routeAt", "routeShifted", "raidOrigin"]) {
    assert.match(src, new RegExp(`\\bRCB\\.${name}\\(`), `does not take ${name} from RCB`);
  }
});
