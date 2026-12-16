// The chain of .github/workflows/clock.yml: its script is read from the workflow file and run against a stand-in for GitHub.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";

const FILE = readFileSync(new URL("../.github/workflows/clock.yml", import.meta.url), "utf8");
const SCRIPT = FILE.slice(FILE.indexOf("script: |\n") + 10).split("\n").map((l) => l.slice(12)).join("\n");
const tick = Object.getPrototypeOf(async () => {}).constructor("github", "context", "core", SCRIPT);
const ME = 77;
const ago = (minutes) => new Date(Date.now() - minutes * 60000).toISOString();

async function run({ waited = 25, others = [], refuse = {} } = {}) {
  const calls = [];
  const said = [];
  const github = { rest: { actions: {
    createWorkflowDispatch: async ({ workflow_id, ref }) => {
      if (refuse[workflow_id]) throw new Error(refuse[workflow_id]);
      calls.push(`${workflow_id}@${ref}`);
    },
    listWorkflowRuns: async ({ workflow_id }) => {
      assert.equal(workflow_id, "clock.yml");
      return { data: { workflow_runs: [...others, { id: ME, status: "in_progress", created_at: ago(waited) }, { id: 1, status: "completed", created_at: ago(52) }] } };
    },
  } } };
  const core = { info: (s) => said.push(["info", s]), warning: (s) => said.push(["warning", s]), setFailed: (s) => said.push(["failed", s]) };
  await tick(github, { repo: { owner: "o", repo: "r" }, runId: ME }, core);
  return { calls, said };
}

test("a run that waited starts the data update, the health check and then the next run, all on main", async () => {
  assert.deepEqual(await run(), { calls: ["update.yml@main", "agent-health.yml@main", "clock.yml@main"], said: [] });
});

test("without the wait timer the chain stops with an error instead of spinning, and the data are still updated", async () => {
  const { calls, said } = await run({ waited: 0 });
  assert.deepEqual(calls, ["update.yml@main", "agent-health.yml@main"]);
  assert.equal(said[0][0], "failed");
  assert.match(said[0][1], /waited 0 minutes.*lost its wait timer/);
});

test("a second chain is never started: a run that waits already takes the next turn", async () => {
  const { calls, said } = await run({ others: [{ id: 78, status: "pending", created_at: ago(3) }] });
  assert.deepEqual(calls, ["update.yml@main", "agent-health.yml@main"]);
  assert.deepEqual(said, [["info", "another run waits already"]]);
});

test("a refused start of one workflow stops neither the other nor the clock; a clock that cannot go on fails", async () => {
  const { calls, said } = await run({ refuse: { "update.yml": "HTTP 502" } });
  assert.deepEqual(calls, ["agent-health.yml@main", "clock.yml@main"]);
  assert.deepEqual(said, [["warning", "update.yml was not started: HTTP 502"]]);
  await assert.rejects(run({ refuse: { "clock.yml": "HTTP 502" } }), /HTTP 502/);
});

test("the run waits in the environment «clock», makes no deployment and runs only on main", () => {
  assert.match(FILE, /\n {4}environment:\n {6}name: clock\n {6}deployment: false/);
  assert.match(FILE, /\n {4}if: github\.ref == 'refs\/heads\/main'\n/);
  assert.doesNotMatch(FILE, /\n {2}schedule:/);      // a scheduled run would wait behind the chain and be cancelled by its next link
});

test("no agent opens a session after a good run of another workflow: the Clock alone ends fifty of them a day", () => {
  // until 2026-12-16 the CI doctor spent ten minutes of the model on every run of CI, Update data and the gate that ended well
  const dir = new URL("../.github/workflows/", import.meta.url);
  const woken = readdirSync(dir).filter((f) => f.endsWith(".lock.yml") && /\n {2}workflow_run:\n/.test(readFileSync(new URL(f, dir), "utf8")));
  assert.ok(woken.includes("ci-doctor.lock.yml"));
  for (const f of woken) {
    const job = /\n {2}pre_activation:\n(.*?)\n {4}steps:/s.exec(readFileSync(new URL(f, dir), "utf8"));
    assert.match(job[1], /\n {4}if: >?[^]*github\.event\.workflow_run\.conclusion == 'failure'/, f);
  }
});
