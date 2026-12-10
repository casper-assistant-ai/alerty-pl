// Node test of the filter of the history page (docs/common.js: archiveMatches and foldText, the period through
// inPeriod): the one rule docs/history.js applies to the rows of data/archive.json — the category, the
// voivodeship, the year, a powiat deep-linked from the analytics page and the text search.
// Alone: node --test tests/history.test.mjs ; CI runs every tests/*.test.mjs in its "Node tests" step.
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";

const source = readFileSync(new URL("../docs/common.js", import.meta.url), "utf8");
const RCB = new Function("document", `${source}\n;return RCB;`)({ querySelector: () => null });
const docs = (f) => readFileSync(new URL("../docs/" + f, import.meta.url), "utf8");

// the fields of the page, empty: an empty field narrows nothing; the whole archive has no period
const NONE = Object.freeze({ cat: "", voiv: "", year: "", q: "", powiat: "", period: { from: null, to: null } });
// an archive row as the parser writes it: the ids are the gazetteer's (a powiat is <województwo/powiat>)
const row = (over = {}) => ({ date: "2026-05-17", category: "weather", voivodeships: ["opolskie"], powiaty: ["opolskie/nyski"], whole: [],
  title: "Alert RCB - ostrzeżenie meteorologiczne", message: "Potężne burze z gradem", ...over });
const keep = (rows, f) => rows.filter((a) => RCB.archiveMatches(a, { ...NONE, ...f }));
const passes = (a, f) => keep([a], f).length === 1;

test("an empty filter keeps every row: each field narrows nothing while it is empty", () => {
  const rows = [row(), row({ date: "2024-01-05", category: "air" }), row({ voivodeships: ["lubelskie"], powiaty: [], whole: ["lubelskie"] })];
  assert.equal(keep(rows, {}).length, 3);
  for (const f of [{ cat: "" }, { voiv: "" }, { year: "" }, { q: "" }, { q: "   " }, { powiat: "" }, { period: { from: null, to: null } }]) {
    assert.equal(keep(rows, f).length, 3, JSON.stringify(f));
  }
});

test("a powiat is matched by an alert that lists it and by one that covers its whole voivodeship, as on the map", () => {
  const nyski = row(); // lists opolskie/nyski
  const whole = row({ powiaty: [], whole: ["opolskie"] }); // the whole voivodeship: the powiat is on the map too
  const kluczborski = row({ powiaty: ["opolskie/kluczborski"] }); // another powiat of the same voivodeship
  const lubelskie = row({ voivodeships: ["lubelskie"], powiaty: ["lubelskie/lubelski"] });
  const f = { powiat: "opolskie/nyski" };
  assert.equal(passes(nyski, f), true);
  assert.equal(passes(whole, f), true);
  assert.equal(passes(kluczborski, f), false);
  assert.equal(passes(lubelskie, f), false);
  assert.deepEqual(keep([lubelskie, kluczborski, whole, nyski], f), [whole, nyski]);
  // the powiat filter combines with the fields: the powiat's rows that are of another category or year are left out
  assert.equal(passes(nyski, { ...f, cat: "weather" }), true);
  assert.equal(passes(nyski, { ...f, cat: "air" }), false);
  assert.equal(passes(nyski, { ...f, year: "2025" }), false);
});

test("an unknown powiat of a voivodeship matches that voivodeship's whole-voivodeship alerts alone", () => {
  // ?powiat=opolskie/niktnie: no alert lists it and the chip keeps the raw name; the part before the slash still counts
  const whole = row({ powiaty: [], whole: ["opolskie"] });
  const f = { powiat: "opolskie/nieznany" };
  assert.equal(passes(whole, f), true);
  assert.equal(passes(row(), f), false); // opolskie/nyski is listed, the unknown powiat is not
  assert.equal(passes(row({ whole: ["opolskie"] }), f), true); // listed and whole: once
  assert.equal(passes(row({ voivodeships: ["lubelskie"], powiaty: ["lubelskie/lubelski"], whole: ["lubelskie"] }), f), false);
  // a name without the slash is its own voivodeship's part
  assert.equal(passes(whole, { powiat: "opolskie" }), true);
  assert.equal(passes(row(), { powiat: "opolskie" }), false);
});

test("foldText folds case, diacritics and ł; the search finds them in the title or in the message", () => {
  assert.equal(RCB.foldText("Łódź ZIMA Ćwiczenia óŹćę"), "lodz zima cwiczenia ozce");
  assert.equal(RCB.foldText(""), "");
  const flood = row({ title: "Alert RCB - powódź", message: "Podtopienia w dolinie" });
  const lodz = row({ title: "Alert RCB - burza", message: "Łódź i okolice" });
  const zima = row({ title: "Ostrzeżenie – ZIMA", message: "Oblodzenie" });
  assert.equal(passes(flood, { q: "powodz" }), true); // the title
  assert.equal(passes(lodz, { q: "lodz" }), true); // the message
  assert.equal(passes(zima, { q: "zima" }), true); // upper case in the row
  assert.equal(passes(row(), { q: "xqz" }), false);
  assert.equal(passes(row(), { q: "powodz" }), false); // a word of no text of the row
  // the search text is folded the same way, and trimmed as the field was
  assert.equal(passes(flood, { q: "  Powódź  " }), true);
  assert.equal(passes(lodz, { q: "ŁÓDŹ" }), true);
  assert.equal(passes(zima, { q: "Zima" }), true);
  // the title and the message are searched as one text, the two joined by one space
  assert.equal(passes(row(), { q: "meteorologiczne potezne" }), true);
  assert.equal(passes(row(), { q: "meteorologicznepotezne" }), false);
  // several rows: the search keeps the ones that match, in their order
  assert.deepEqual(keep([zima, lodz, flood], { q: "powodz" }), [flood]);
});

test("the category, the voivodeship and the year narrow the rows together", () => {
  const a = row(); // weather, opolskie, 2026-05-17
  for (const [f, want] of [
    [{ cat: "weather" }, true], [{ cat: "air" }, false], [{ cat: "Weather" }, false],
    [{ voiv: "opolskie" }, true], [{ voiv: "lubelskie" }, false],
    [{ year: "2026" }, true], [{ year: "2025" }, false], [{ year: "26" }, false],
    // an empty field among set ones narrows nothing; one set field the row fails leaves it out
    [{ cat: "weather", voiv: "", year: "2026" }, true], [{ cat: "", voiv: "opolskie", year: "2026" }, true],
    [{ cat: "weather", voiv: "opolskie", year: "2026" }, true],
    [{ cat: "weather", voiv: "opolskie", year: "2025" }, false],
    [{ cat: "air", voiv: "opolskie", year: "2026" }, false],
    [{ cat: "weather", voiv: "lubelskie", year: "2026" }, false],
  ]) assert.equal(passes(a, f), want, JSON.stringify(f));
  // a row that lists several voivodeships passes for each of them
  const both = row({ voivodeships: ["opolskie", "lubelskie"], powiaty: ["opolskie/nyski", "lubelskie/lubelski"] });
  assert.equal(passes(both, { voiv: "opolskie" }), true);
  assert.equal(passes(both, { voiv: "lubelskie" }), true);
  assert.equal(passes(both, { voiv: "slaskie" }), false);
  assert.equal(keep([row({ category: "air", date: "2025-01-02" }), a, row({ category: "air" })], { cat: "air" }).length, 2);
  assert.equal(keep([row({ category: "air", date: "2025-01-02" }), a, row({ category: "air" })], { year: "2025" }).length, 1);
});

test("the period goes through inPeriod, on the day the row was published", () => {
  const a = row(); // 2026-05-17
  const wh = [
    [{ from: "2026-05-17", to: "2026-05-17" }, true], // one day
    [{ from: "2026-05-01", to: "2026-05-31" }, true],
    [{ from: "2026-05-17", to: null }, true], // od alone runs on
    [{ from: null, to: "2026-05-17" }, true],
    [{ from: "2026-05-18", to: null }, false],
    [{ from: null, to: "2026-05-16" }, false],
    [{ from: "2026-06-01", to: "2026-06-30" }, false],
  ];
  for (const [per, want] of wh) {
    assert.equal(passes(a, { period: per }), want, JSON.stringify(per));
    assert.equal(passes(a, { period: per }), RCB.inPeriod(a, per), "the answer of inPeriod");
  }
  // the period combines with the fields
  assert.equal(passes(a, { period: { from: "2026-05-01", to: "2026-05-31" }, cat: "weather", voiv: "opolskie", year: "2026", q: "burze", powiat: "opolskie/nyski" }), true);
  assert.equal(passes(a, { period: { from: "2026-05-18", to: null }, cat: "weather" }), false);
  assert.equal(passes(a, { period: { from: "2026-05-01", to: "2026-05-31" }, cat: "air" }), false);
});

test("history.js takes the filter from RCB and no page script keeps a copy of its rules", () => {
  // docs/history.js filtered in its apply() and folded the search text next to it; the rule is common.js's now
  const pages = readdirSync(new URL("../docs", import.meta.url)).filter((f) => f.endsWith(".js") && f !== "common.js");
  for (const f of pages) {
    const src = docs(f);
    assert.doesNotMatch(src, /normalize\("NFD"\)/, `${f}: folds a text itself`);
    assert.doesNotMatch(src, /a\.powiaty\.includes\(/, `${f}: filters on the powiats itself`);
  }
  const page = docs("history.js");
  assert.match(page, /\{[^}]*\barchiveMatches\b[^}]*\}\s*=\s*RCB/, "history.js: does not take archiveMatches from RCB");
  assert.match(page, /archiveMatches\(a, filter\)/, "history.js: does not filter its rows through archiveMatches");
  assert.equal(typeof RCB.archiveMatches, "function");
  assert.equal(typeof RCB.foldText, "function");
});
