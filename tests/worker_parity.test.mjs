import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

test("Worker HTML matches the committed shelter, street, city and history pages", { timeout: 180000 }, () => {
  const db = "/tmp/alerty-parity.sqlite";
  const shards = "/tmp/shelter-shards";
  if (!existsSync(db)) {
    const load = spawnSync("python3", ["-I", "scripts/d1_load.py", "--sqlite", db], { encoding: "utf8" });
    assert.equal(load.status, 0, load.stderr || load.stdout);
  }
  if (!existsSync(shards + "/index.json")) {
    const built = spawnSync("python3", ["-I", "scripts/build_shelter_shards.py", "--dest", shards], { encoding: "utf8" });
    assert.equal(built.status, 0, built.stderr || built.stdout);
  }
  const diff = spawnSync("node", ["scripts/parity_diff.mjs", db, shards], { encoding: "utf8" });
  assert.equal(diff.status, 0, diff.stdout + diff.stderr);
});

test("rendering a shelter point stays inside a 10 ms CPU budget on this machine", { timeout: 180000 }, async () => {
  const { renderPoint } = await import("../worker/schrony.js");
  const shards = "/tmp/shelter-shards";
  if (!existsSync(shards + "/point/adamow/szkolna-4d-661a7b3b.json")) {
    const built = spawnSync("python3", ["-I", "scripts/build_shelter_shards.py", "--dest", shards], { encoding: "utf8" });
    assert.equal(built.status, 0, built.stderr || built.stdout);
  }
  const payload = JSON.parse(readFileSync(shards + "/point/adamow/szkolna-4d-661a7b3b.json", "utf8"));
  const t0 = performance.now();
  for (let i = 0; i < 20; i++) renderPoint(payload);
  const ms = (performance.now() - t0) / 20;
  assert.ok(ms < 10, `point render ${ms.toFixed(2)} ms`);
});
