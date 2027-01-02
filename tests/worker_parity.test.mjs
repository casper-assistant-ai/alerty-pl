import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";

test("Worker HTML matches the committed shelter, street, city and history pages", { timeout: 180000 }, () => {
  const db = "/tmp/alerty-parity.sqlite";
  if (!existsSync(db)) {
    const load = spawnSync("python3", ["-I", "scripts/d1_load.py", "--sqlite", db], { encoding: "utf8" });
    assert.equal(load.status, 0, load.stderr || load.stdout);
  }
  const diff = spawnSync("node", ["scripts/parity_diff.mjs", db], { encoding: "utf8" });
  assert.equal(diff.status, 0, diff.stdout + diff.stderr);
});

test("rendering a shelter point stays inside a 10 ms CPU budget on this machine", { timeout: 180000 }, async () => {
  const { DatabaseSync } = await import("node:sqlite");
  const { renderPoint } = await import("../worker/schrony.js");
  const db = new DatabaseSync("/tmp/alerty-parity.sqlite");
  const row = db.prepare("SELECT payload FROM points WHERE url = ?").get("/schrony/adamow/szkolna-4d-661a7b3b/");
  const payload = JSON.parse(row.payload);
  const t0 = performance.now();
  for (let i = 0; i < 20; i++) renderPoint(payload);
  const ms = (performance.now() - t0) / 20;
  assert.ok(ms < 10, `point render ${ms.toFixed(2)} ms`);
});
