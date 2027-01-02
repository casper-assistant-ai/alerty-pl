#!/usr/bin/env node
/** Render sample Worker pages from a local SQLite file and diff them against docs/. */
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { renderHistoria } from "../worker/historia.js";
import {
  renderDistrict, renderHub, renderPlace, renderPoint, renderStreet, renderWoj,
} from "../worker/schrony.js";

const db = new DatabaseSync(process.argv[2] || "/tmp/alerty.sqlite");
const docs = new URL("../docs/", import.meta.url);

function one(sql, ...bind) {
  return db.prepare(sql).get(...bind);
}

function htmlPath(urlPath) {
  const rel = urlPath.replace(/^\//, "") + (urlPath.endsWith("/") ? "index.html" : "");
  return new URL(rel, docs);
}

function showDiff(name, got, want) {
  if (got === want) {
    console.log("OK", name);
    return true;
  }
  const a = got.split("\n");
  const b = want.split("\n");
  const n = Math.max(a.length, b.length);
  let shown = 0;
  console.log("DIFF", name, "got", got.length, "want", want.length);
  for (let i = 0; i < n && shown < 12; i++) {
    if (a[i] !== b[i]) {
      console.log(" line", i + 1);
      console.log("  got ", JSON.stringify(a[i] ?? ""));
      console.log("  want", JSON.stringify(b[i] ?? ""));
      shown++;
    }
  }
  return false;
}

const samples = [];

samples.push(["/schrony/", renderHub(JSON.parse(one("SELECT value FROM meta WHERE key='schrony_hub'").value))]);
samples.push(["/schrony/lubelskie/", renderWoj(JSON.parse(one("SELECT payload FROM woj_hubs WHERE slug='lubelskie'").payload))]);
samples.push(["/schrony/adamow/", renderPlace(JSON.parse(one("SELECT payload FROM places WHERE slug='adamow'").payload))]);
samples.push(["/schrony/adamow/ul-tecza/", renderStreet(JSON.parse(one("SELECT payload FROM streets WHERE place_slug='adamow' AND slug='ul-tecza'").payload))]);
samples.push(["/schrony/adamow/szkolna-4d-661a7b3b/", renderPoint(JSON.parse(one("SELECT payload FROM points WHERE url='/schrony/adamow/szkolna-4d-661a7b3b/'").payload))]);
const dist = one("SELECT payload FROM districts WHERE place_slug='warszawa' AND slug='mokotow'");
if (dist) samples.push(["/schrony/warszawa/dzielnica-mokotow/", renderDistrict(JSON.parse(dist.payload))]);

const alerts = db.prepare("SELECT date, ptype, voivodeships, powiaty, whole, payload FROM alerts").all();
for (const p of ["/historia/2026/", "/historia/2026/12/", "/historia/2026-12-28/", "/historia/cwiczenia/", "/historia/cwiczenia/2026-12/", "/historia/wojewodztwo/lubelskie/"]) {
  samples.push([p, renderHistoria(p, alerts)]);
}

let ok = 0, bad = 0;
for (const [path, html] of samples) {
  const want = readFileSync(htmlPath(path), "utf8");
  if (showDiff(path, html || "", want)) ok++;
  else bad++;
}
console.log(`parity ${ok} ok, ${bad} diff`);
process.exit(bad ? 1 : 0);
