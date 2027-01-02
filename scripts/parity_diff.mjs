import { readFileSync } from "node:fs";
import { renderHistoria } from "../worker/historia.js";
import {
  renderDistrict, renderHub, renderPlace, renderPoint, renderStreet, renderWoj,
} from "../worker/schrony.js";
import { DatabaseSync } from "node:sqlite";

const db = new DatabaseSync(process.argv[2] || "/tmp/alerty.sqlite");
const shards = process.argv[3] || "/tmp/shelter-shards";
const shard = (rel) => JSON.parse(readFileSync(shards + "/" + rel, "utf8"));
const samples = [
  ["/schrony/", renderHub(shard("index.json"))],
  ["/schrony/lubelskie/", renderWoj(shard("woj/lubelskie.json"))],
  ["/schrony/adamow/", renderPlace(shard("city/adamow.json"))],
  ["/schrony/adamow/ul-tecza/", renderStreet(shard("street/adamow/ul-tecza.json"))],
  ["/schrony/adamow/szkolna-4d-661a7b3b/", renderPoint(shard("point/adamow/szkolna-4d-661a7b3b.json"))],
  ["/schrony/warszawa/dzielnica-mokotow/", renderDistrict(shard("district/warszawa/mokotow.json"))],
];
const alerts = db.prepare("SELECT date, ptype, voivodeships, powiaty, whole, payload FROM alerts").all();
for (const p of ["/historia/2026/", "/historia/2026/12/", "/historia/2026-12-28/", "/historia/cwiczenia/", "/historia/cwiczenia/2026-12/", "/historia/wojewodztwo/lubelskie/"]) {
  samples.push([p, renderHistoria(p, alerts)]);
}
let bad = 0;
for (const [path, html] of samples) {
  const rel = path.replace(/^\//, "") + "index.html";
  const want = readFileSync("docs/" + rel, "utf8");
  if (html === want) {
    console.log("OK", path);
    continue;
  }
  bad++;
  const a = (html || "").split("\n");
  const b = want.split("\n");
  console.log("DIFF", path, "gotLines", a.length, "wantLines", b.length, "gotLen", (html || "").length, "wantLen", want.length);
  let n = 0;
  for (let i = 0; i < Math.max(a.length, b.length) && n < 5; i++) {
    if (a[i] !== b[i]) {
      const ga = a[i] ?? "";
      const wb = b[i] ?? "";
      let j = 0;
      while (j < ga.length && j < wb.length && ga[j] === wb[j]) j++;
      console.log(" line", i + 1, "col", j);
      console.log("  got ", JSON.stringify(ga.slice(Math.max(0, j - 50), j + 90)));
      console.log("  want", JSON.stringify(wb.slice(Math.max(0, j - 50), j + 90)));
      n++;
    }
  }
}
console.log("bad", bad);
process.exit(bad ? 1 : 0);
