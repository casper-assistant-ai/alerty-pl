// Node test of scripts/agent_health.cjs: one self-closing issue per failing agent workflow.
// Alone: node --test tests/agent_health.test.mjs ; CI runs every tests/*.test.mjs in its "Node tests" step.
import { createRequire } from "node:module";
import test from "node:test";
import assert from "node:assert/strict";

const require = createRequire(import.meta.url);
const H = require("../scripts/agent_health.cjs");

const WF = { id: 7, name: "Issue worker", path: ".github/workflows/issue-worker.lock.yml" };
let n = 100;
const run = (conclusion, at = "2026-11-24T10:05:00Z") => ({
  id: ++n, status: "completed", conclusion, event: "schedule", run_attempt: 1, created_at: at, updated_at: at,
  html_url: `https://example.test/runs/${n}`,
});
const job = (name, conclusion, steps = []) => ({
  name, conclusion, started_at: "2026-11-24T10:06:00Z", completed_at: "2026-11-24T10:38:00Z",
  steps: steps.map(([s, c]) => ({ name: s, conclusion: c })),
});
const crashed = [job("agent", "failure", [["Execute Claude Code CLI", "failure"]]), job("conclusion", "success")];
const parserOnly = [job("agent", "failure", [["Execute Claude Code CLI", "success"], ["Parse agent logs for step summary", "failure"]])];
// pr-fixer 45835195530: the agent job passed (its `no fix` went out) and only the handler step failed.
const handlerOnly = [job("agent", "success", [["Execute Claude Code CLI", "success"]]), job("conclusion", "failure", [["Handle agent failure", "failure"]])];
// A run as GitHub lists it: no jobs, and no conclusion while it is not completed.
const listed = (id, status, conclusion, run_attempt, at) => ({ id, status, conclusion, run_attempt, event: "schedule", created_at: at, updated_at: at, html_url: `https://example.test/runs/${id}` });

// runs: the completed runs; going: the in-progress ones. jobsById: by run id, or by "run id/attempt".
function fakeGithub(runs, jobsById, issues = [], going = [], annotationsById = {}) {
  const calls = [];
  const github = {
    rest: {
      actions: {
        listWorkflowRuns: async ({ branch }) => ({ data: { workflow_runs: [...going, ...runs].filter((r) => (r.head_branch || "main") === branch) } }),
        listJobsForWorkflowRunAttempt: async ({ run_id, attempt_number }) => ({ data: { jobs: structuredClone(jobsById[`${run_id}/${attempt_number}`] ?? jobsById[run_id] ?? []) } }),
      },
      checks: {
        listAnnotations: async ({ check_run_id }) => ({ data: annotationsById[check_run_id] ?? [] }),
      },
      issues: {
        create: async (a) => { calls.push(["create", a]); return { data: { number: 200 } }; },
        update: async (a) => { calls.push(["update", a]); return { data: {} }; },
        createComment: async (a) => { calls.push(["comment", a]); return { data: {} }; },
      },
    },
  };
  return { calls, args: { github, owner: "o", repo: "r", workflow: WF, openIssues: issues, core: { info() {} } } };
}

test("a step-summary parser crash after the agent's work is not a failure", () => {
  assert.deepEqual(H.failedSteps(parserOnly), []);
  assert.deepEqual(H.failedSteps(crashed), ["agent / Execute Claude Code CLI"]);
});

test("a failed handler step alone is no failure of the agent", async () => {
  const mirror = job("conclusion", "failure", [["Handle agent failure", "failure"]]);
  assert.deepEqual(H.failedSteps(handlerOnly), []);
  assert.deepEqual(H.failedSteps([...crashed, mirror]), ["agent / Execute Claude Code CLI", "conclusion / Handle agent failure"]);
  assert.deepEqual(H.failedSteps([mirror]), ["conclusion / Handle agent failure"]); // no agent job in the list
  const r = run("failure");
  const { calls, args } = fakeGithub([r], { [r.id]: handlerOnly }, [{ number: 232, title: "x", body: H.marker(WF.path) }]);
  assert.equal(await H.reconcile(args), "closed #232");
  assert.equal(calls.at(-1)[1].state, "closed");
});

test("a green agent job whose session ended unfinished is a failure: gh-aw's annotation says so", async () => {
  // process-doctor 49742388864 on 2026-12-16: its model cut the last answer, Pi exited 0, and agent-health took the
  // run for a recovery
  const said = { message: "The workflow recorded a report_incomplete signal; … Collector classification: missing_terminal_safe_output." };
  const other = { message: "Unable to download artifact(s): Artifact not found for name: detection" };
  const bad = run("failure", "2026-12-16T08:00:00Z"), good = run("success", "2026-12-16T09:00:00Z");
  const jobs = handlerOnly.map((j, i) => ({ ...j, id: 900 + i }));
  const issue = { number: 493, title: "x", body: H.marker(WF.path) };
  let { calls, args } = fakeGithub([bad], { [bad.id]: jobs }, [issue], [], { 901: [other, said] });
  assert.equal(await H.reconcile(args), "updated #493");
  assert.match(calls[0][1].body, /conclusion \/ Handle agent failure \(unfinished session\)/);
  // without those words the agent did its work, and a good run after it recovers as before
  ({ args } = fakeGithub([bad], { [bad.id]: jobs }, [issue], [], { 901: [other] }));
  assert.equal(await H.reconcile(args), "closed #493");
  ({ args } = fakeGithub([good, bad], { [bad.id]: jobs, [good.id]: [job("agent", "success")] }, [issue], [], { 901: [said] }));
  assert.equal(await H.reconcile(args), "closed #493");
  assert.deepEqual(H.failedSteps(H.noteUnfinished(structuredClone(crashed), [said])), ["agent / Execute Claude Code CLI"]);
});

test("a run on a branch is no run of the agent", async () => {
  const tried = { ...run("failure", "2026-12-16T10:00:00Z"), head_branch: "toolchain/v1.5.0" };
  const good = { ...run("success", "2026-12-16T09:00:00Z"), head_branch: "main" };
  const { calls, args } = fakeGithub([tried, good], { [tried.id]: crashed, [good.id]: [job("agent", "success")] });
  assert.equal(await H.reconcile(args), "ok");
  assert.equal(calls.length, 0);
});

test("a run being re-run counts by its first attempt, so an older good run recovers nothing", async () => {
  // 2026-11-25: issue 158 was closed as recovered by run 45663764218 of 17:35 UTC while 45684338261 (19:23)
  // was in progress on attempt 2 and its first attempt had failed.
  const good = run("success", "2026-11-25T17:35:00Z");
  const again = listed(45684338261, "in_progress", null, 2, "2026-11-25T19:23:00Z");
  let { calls, args } = fakeGithub([good], { [good.id]: [job("agent", "success")], "45684338261/1": crashed }, [], [again]);
  assert.equal(await H.reconcile(args), "opened #200");
  assert.match(calls[0][1].title, /1 failed run in a row/);
  assert.match(calls[0][1].body, /\[45684338261\]\([^)]*\) \| 2026-11-25 19:23 UTC \(first attempt; re-run under way\)/);
  assert.doesNotMatch(calls[0][1].body, /45663764218/);
  assert.deepEqual(H.namedFailures({ body: calls[0][1].body }), [{ id: 45684338261, at: Date.parse("2026-11-25T19:23:00Z") }]);
  // a first run still waiting for its runner is nothing
  const waiting = listed(45690000000, "in_progress", null, 1, "2026-11-25T20:05:00Z");
  const ok = run("success", "2026-11-25T20:30:00Z");
  ({ calls, args } = fakeGithub([ok], { [ok.id]: [job("agent", "success")] }, [], [waiting]));
  assert.equal(await H.reconcile(args), "ok");
  assert.equal(calls.length, 0);
});

test("a good run older than a failure the issue names closes nothing", async () => {
  const issue = { number: 158, title: "x", body: `${H.marker(WF.path)}\n| Run | Started | Event | Agent job | Failed steps |\n| --- | --- | --- | --- | --- |\n` +
    `| [45684338261](https://example.test/runs/45684338261) | 2026-11-25 19:23 UTC | schedule | 7 min | agent / Execute Claude Code CLI |` };
  // the failure is no longer listed and the newest good run, 17:35, is older than it
  const good = run("success", "2026-11-25T17:35:00Z");
  let { calls, args } = fakeGithub([good], { [good.id]: [job("agent", "success")] }, [issue]);
  assert.equal(await H.reconcile(args), "kept #158");
  assert.equal(calls.length, 0);
  // the same run, re-run to a success, is that failure recovered
  const redone = listed(45684338261, "completed", "success", 2, "2026-11-25T19:23:00Z");
  ({ calls, args } = fakeGithub([redone], { [redone.id]: [job("agent", "success")] }, [issue]));
  assert.equal(await H.reconcile(args), "closed #158");
  assert.match(calls[0][1].body, /Recovered: \[run 45684338261\]/);
  // a good run after the failure closes it as before
  const later = run("success", "2026-11-25T20:30:00Z");
  ({ args } = fakeGithub([later], { [later.id]: [job("agent", "success")] }, [issue]));
  assert.equal(await H.reconcile(args), "closed #158");
});

// A run the quota gate skipped (scripts/zai_gate.py): `success` in ten seconds, its agent job `skipped`.
const gateSkip = [job("pre_activation", "success"), job("agent", "skipped"), job("conclusion", "skipped")];

test("a run the quota gate skipped is no recovery", async () => {
  // 2026-11-30: the skip of 46486835035 (18:40 UTC) shut the process-doctor's #316 over two failed runs.
  const f1 = run("failure", "2026-11-30T09:00:00Z"), f2 = run("failure", "2026-11-30T14:00:00Z");
  const skipped = run("success", "2026-11-30T18:40:00Z"), good = run("success", "2026-11-30T21:26:00Z");
  const jobs = { [f1.id]: crashed, [f2.id]: crashed, [skipped.id]: gateSkip, [good.id]: [job("agent", "success")] };
  const jobsOf = async (r) => jobs[r.id];
  // alone it recovers nothing
  assert.deepEqual(await H.streakOf([skipped], jobsOf), { streak: [], recovered: null });
  // over the two failures it is passed over: the streak stands
  const over = await H.streakOf([skipped, f2, f1], jobsOf);
  assert.equal(over.recovered, null);
  assert.deepEqual(over.streak.map((f) => f.run.id), [f2.id, f1.id]);
  // the next run whose agent ran is the recovery (it ends the streak, as any success does)
  const after = await H.streakOf([good, skipped, f2, f1], jobsOf);
  assert.equal(after.recovered.id, good.id);
  assert.deepEqual(after.streak, []);
  // so the issue of the two failures is rewritten and stays open
  const open = [{ number: 316, title: "x", body: H.marker(WF.path) }];
  let { calls, args } = fakeGithub([skipped, f2, f1], jobs, open);
  assert.equal(await H.reconcile(args), "updated #316");
  assert.deepEqual(calls.map((c) => c[0]), ["update"]);
  assert.equal(calls[0][1].state, undefined);
  assert.match(calls[0][1].title, /2 failed runs in a row/);
  // while agent-retry re-runs that skip (attempt 2), its first attempt is the same skip: still no recovery
  ({ calls, args } = fakeGithub([f2, f1], { ...jobs, "46486835035/1": gateSkip }, open, [listed(46486835035, "in_progress", null, 2, "2026-11-30T18:40:00Z")]));
  assert.equal(await H.reconcile(args), "updated #316");
  assert.equal(calls[0][1].state, undefined);
  // a `success` run whose agent job ran closes it, as before
  ({ calls, args } = fakeGithub([good, skipped, f2, f1], jobs, open));
  assert.equal(await H.reconcile(args), "closed #316");
  assert.equal(calls.at(-1)[1].state, "closed");
});

test("a failed run opens one issue with the marker and both labels", async () => {
  const r = run("failure");
  const { calls, args } = fakeGithub([r, run("success", "2026-11-24T09:00:00Z")], { [r.id]: crashed });
  assert.equal(await H.reconcile(args), "opened #200");
  assert.equal(calls.length, 1);
  const [kind, a] = calls[0];
  assert.equal(kind, "create");
  assert.match(a.title, /^\[aw\] Issue worker: 1 failed run in a row/);
  assert.ok(a.body.includes(H.marker(WF.path)));
  assert.deepEqual(a.labels, ["agentic-workflows", "agent-health"]);
});

test("more failures rewrite the same issue instead of adding comments", async () => {
  const a1 = run("failure", "2026-11-24T10:00:00Z"), a2 = run("failure", "2026-11-24T09:00:00Z");
  const issue = { number: 95, title: "old", body: H.marker(WF.path) };
  const { calls, args } = fakeGithub([a1, run("cancelled"), a2], { [a1.id]: crashed, [a2.id]: crashed }, [issue]);
  assert.equal(await H.reconcile(args), "updated #95");
  assert.deepEqual(calls.map((c) => c[0]), ["update"]);
  assert.match(calls[0][1].title, /2 failed runs in a row/);
});

test("an unchanged streak leaves the issue alone", async () => {
  const a1 = run("failure");
  const { args } = fakeGithub([a1], { [a1.id]: crashed });
  const { streak } = await H.streakOf([a1], async () => crashed);
  args.openIssues = [{ number: 95, title: H.title(WF.name, streak), body: H.body(WF.name, WF.path, streak) }];
  assert.equal(await H.reconcile(args), "kept #95");
});

test("a success closes the open issue with one comment", async () => {
  const ok = run("success"), bad = run("failure", "2026-11-24T09:00:00Z");
  const { calls, args } = fakeGithub([ok, bad], { [bad.id]: crashed }, [{ number: 95, title: "x", body: H.marker(WF.path) }]);
  assert.equal(await H.reconcile(args), "closed #95");
  assert.deepEqual(calls.map((c) => c[0]), ["comment", "update"]);
  assert.equal(calls[1][1].state, "closed");
});

test("a run whose only failed step is the parser closes the issue too", async () => {
  const p = run("failure"), bad = run("failure", "2026-11-24T09:00:00Z");
  const { calls, args } = fakeGithub([p, bad], { [p.id]: parserOnly, [bad.id]: crashed }, [{ number: 95, title: "x", body: H.marker(WF.path) }]);
  assert.equal(await H.reconcile(args), "closed #95");
  assert.equal(calls.at(-1)[1].state, "closed");
});

test("issues of other workflows are not touched", async () => {
  const ok = run("success");
  const { calls, args } = fakeGithub([ok], {}, [{ number: 90, title: "x", body: H.marker(".github/workflows/pr-fixer.lock.yml") }]);
  assert.equal(await H.reconcile(args), "ok");
  assert.equal(calls.length, 0);
});

test("gh-aw's old failure issues and the detection tracker are retired, other notices stay", async () => {
  const issues = [
    { number: 84, state: "open", title: "[aw] Issue worker: engine driver crashed", body: "<!-- gh-aw-failure-issue: true, workflow_id: issue-worker, branch: main -->" },
    { number: 88, state: "open", title: "[aw] PR fixer: engine driver crashed", body: "<!-- gh-aw-failure-issue: true, workflow_id: pr-fixer, branch: main -->" },
    { number: 82, state: "open", title: "[aw] Detection Runs", body: "tracker" },
    { number: 8, state: "open", title: "[aw] No-Op Runs", body: "noop" },
    { number: 200, state: "open", title: "[aw] Issue worker: 1 failed run in a row", body: H.marker(".github/workflows/issue-worker.lock.yml") },
  ];
  const calls = [];
  const github = {
    paginate: async () => issues,
    rest: { issues: {
      listForRepo: () => {},
      createComment: async (a) => { calls.push(["comment", a]); },
      update: async (a) => { calls.push(["update", a]); },
    } },
  };
  const done = await H.retireLegacy({ github, owner: "o", repo: "r", core: { info() {} } });
  assert.deepEqual(done, ["closed legacy #84", "closed legacy #88", "closed legacy #82"]);
  const comment = (num) => calls.find((c) => c[0] === "comment" && c[1].issue_number === num)[1].body;
  assert.match(comment(84), /see #200/);
  assert.match(comment(88), /pass again/);
  assert.match(comment(82), /no longer grows/);
});

// dispatchDoctor's GitHub: `issues` is what listForRepo gives, `comments` by issue number, `runs` the
// doctor's; `calls` the dispatches, `said` what core.info prints.
function fakeDoctor({ issues, comments = {}, runs = [], missing = false, now }) {
  const calls = [], said = [];
  const github = {
    paginate: async (fn, args) => (args.issue_number ? comments[args.issue_number] || [] : issues),
    rest: {
      issues: { listForRepo: () => {}, listComments: () => {} },
      actions: {
        listWorkflowRuns: async () => { if (missing) throw Object.assign(new Error("nf"), { status: 404 }); return { data: { workflow_runs: runs } }; },
        createWorkflowDispatch: async (a) => { calls.push(a); },
      },
    },
  };
  return { calls, said, args: { github, owner: "o", repo: "r", core: { info: (line) => said.push(line) }, now } };
}

test("the process-doctor is dispatched once for health issues it has not seen, with a cooldown", async () => {
  const now = Date.parse("2026-11-24T12:00:00Z");
  const make = (o) => fakeDoctor({ ...o, now });
  const health = [{ name: "agentic-workflows" }, { name: "agent-health" }];
  const seen = { number: 96, comments: 1, labels: health }, fresh = { number: 99, comments: 0, labels: health };
  const fresh2 = { number: 98, comments: 2, labels: health };
  const change = { number: 97, comments: 0, labels: ["agentic-workflows", "workflow-change"] };
  const notice = { number: 95, comments: 0, labels: ["agentic-workflows"] };
  const said = { 96: [{ body: "**Process doctor:** cause z.ai 529" }], 98: [{ body: "Recovered" }] };

  let t = make({ issues: [notice] });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: nothing new");
  // issues it already read are looked at again only after the recheck interval
  t = make({ issues: [seen, change, notice], comments: said, runs: [{ status: "completed", created_at: "2026-11-24T09:00:00Z" }] });
  assert.match(await H.dispatchDoctor(t.args), /waits/);
  t = make({ issues: [seen, change], comments: said, runs: [{ status: "completed", created_at: "2026-11-24T07:30:00Z" }] });
  assert.match(await H.dispatchDoctor(t.args), /waits/);
  t = make({ issues: [seen, change], comments: said, runs: [{ status: "completed", created_at: "2026-11-23T10:30:00Z" }] });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: recheck of #96");
  assert.equal(t.calls[0].inputs.issue, "96");

  t = make({ issues: [seen, fresh, fresh2], comments: said });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: dispatched for #98");
  assert.deepEqual(t.calls, [{ owner: "o", repo: "r", workflow_id: "process-doctor.lock.yml", ref: "main", inputs: { issue: "98" } }]);

  t = make({ issues: [fresh], runs: [{ status: "in_progress", created_at: "2026-11-24T08:00:00Z" }] });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: already running");
  t = make({ issues: [fresh], runs: [{ status: "completed", created_at: "2026-11-24T11:00:00Z" }] });
  assert.match(await H.dispatchDoctor(t.args), /waits/);
  t = make({ issues: [fresh], runs: [{ status: "completed", created_at: "2026-11-24T09:00:00Z" }] });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: dispatched for #99");
  t = make({ issues: [fresh], missing: true });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: not installed");
  assert.equal(t.calls.length, 0);
});

test("a needs-casper issue is in neither list: no recheck for it, and it does not count as seen", async () => {
  // 2026-11-28..30: with no health issue open, agent-health started the doctor every 4 hours for #235 and
  // #255, two workflow-change issues labelled needs-casper: 10 dispatches in 43 hours for the same answer.
  const now = Date.parse("2026-11-30T12:00:00Z");
  const make = (o) => fakeDoctor({ ...o, now });
  const health = [{ name: "agentic-workflows" }, { name: "agent-health" }];
  const waiting = { number: 235, comments: 0, labels: ["agentic-workflows", "workflow-change", "needs-casper"] };
  const waiting2 = { number: 255, comments: 0, labels: ["agentic-workflows", "workflow-change", "needs-casper"] };
  const fresh = { number: 260, comments: 0, labels: health };
  const ranLongAgo = [{ status: "completed", created_at: "2026-11-30T03:00:00Z" }];

  let t = make({ issues: [waiting, waiting2], runs: ranLongAgo });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: nothing new");
  assert.equal(t.calls.length, 0);

  t = make({ issues: [fresh, waiting], runs: ranLongAgo });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: dispatched for #260");
  assert.match(t.said[0], /open: none\)/);

  // once the doctor has read the fresh issue, the recheck is for that issue alone, never for the waiting one
  const read = { number: 260, comments: 1, labels: health };
  const said = { 260: [{ body: "**Process doctor:** cause z.ai 529" }] };
  t = make({ issues: [read, waiting], comments: said, runs: [{ status: "completed", created_at: "2026-11-29T11:00:00Z" }] });
  assert.equal(await H.dispatchDoctor(t.args), "doctor: recheck of #260");
  assert.equal(t.calls[0].inputs.issue, "260");
});

test("a streak whose issue was closed after its last failure opens no second issue", async () => {
  const bad = run("failure", "2026-11-24T06:43:00Z");
  const closed = [{ number: 101, closed_at: "2026-11-24T14:17:00Z", body: H.marker(WF.path) },
                  { number: 50, closed_at: "2026-11-20T10:00:00Z", body: H.marker(WF.path) }];
  let { calls, args } = fakeGithub([bad], { [bad.id]: crashed });
  args.closedIssues = closed;
  assert.equal(await H.reconcile(args), "handled in #101");
  assert.equal(calls.length, 0);

  // the duplicate opened before this rule closes as not planned
  ({ calls, args } = fakeGithub([bad], { [bad.id]: crashed }, [{ number: 109, title: "x", body: H.marker(WF.path) }]));
  args.closedIssues = closed;
  assert.equal(await H.reconcile(args), "closed duplicate #109");
  assert.deepEqual(calls.map((c) => c[0]), ["comment", "update"]);
  assert.equal(calls[1][1].state_reason, "not_planned");

  // a failure after the close is news: a new issue
  const later = run("failure", "2026-11-24T15:00:00Z");
  ({ args } = fakeGithub([later, bad], { [later.id]: crashed, [bad.id]: crashed }));
  args.closedIssues = closed;
  assert.equal(await H.reconcile(args), "opened #200");
});

test("a workflow_run event also rechecks workflows with an open issue", () => {
  const a = { path: ".github/workflows/a.lock.yml" }, b = { path: ".github/workflows/b.lock.yml" }, c = { path: ".github/workflows/c.lock.yml" };
  const open = [{ body: `x\n${H.marker(b.path)}` }];
  assert.deepEqual(H.pick([a, b, c], null, open), [a, b, c]);
  assert.deepEqual(H.pick([a, b, c], a.path, open), [a, b]);
  assert.deepEqual(H.pick([a, b, c], c.path, []), [c]);
});

// GitHub drops most scheduled events (daily status #336: 4 of 96 slots of Update data and 2 of 48 of the gate on
// 03.12-04.12); agent-health starts a workflow whose last run is old.
const plain = (id, status, at) => ({ id, status, conclusion: status === "completed" ? "success" : null, event: "schedule", created_at: at, updated_at: at });
const NOW = "2026-12-04T11:17:00Z";
function plainGithub(byWorkflow, refuse = {}) {
  const calls = [];
  let made = 9000;
  const github = { rest: { actions: {
    listWorkflowRuns: async ({ workflow_id }) => ({ data: { workflow_runs: byWorkflow[workflow_id] || [] } }),
    cancelWorkflowRun: async (a) => { calls.push(["cancel", a.run_id]); return { data: {} }; },
    createWorkflowDispatch: async (a) => {
      calls.push(["dispatch", a.workflow_id]);
      if (refuse[a.workflow_id]) throw Object.assign(new Error("refused"), { status: refuse[a.workflow_id] });
      // GitHub then lists the started run first: young, and queued until a runner takes it
      (byWorkflow[a.workflow_id] ||= []).unshift(plain(++made, "queued", NOW));
      return { data: {} };
    },
  } } };
  return { calls, args: { github, owner: "o", repo: "r", core: { info() {} }, now: Date.parse(NOW), table: [["update.yml", 65], ["agent-pr-gate.yml", 120]] } };
}

test("a plain workflow whose last run is older than its limit is started again; a younger one is left alone", async () => {
  const { calls, args } = plainGithub({
    "update.yml": [plain(47310575995, "completed", "2026-12-04T09:52:00Z")],          // 85 min: over the 65 of two missed slots
    "agent-pr-gate.yml": [plain(47320239510, "completed", "2026-12-04T10:54:00Z")],   // 23 min: under the 120
  });
  assert.deepEqual(await H.stalled(args), ["stalled: update.yml started again (last run 85 min old)"]);
  assert.deepEqual(calls, [["dispatch", "update.yml"]]);
});

test("a run still going means the workflow is alive: nothing is started behind it", async () => {
  const { calls, args } = plainGithub({
    "update.yml": [plain(1, "in_progress", "2026-12-04T07:00:00Z"), plain(2, "completed", "2026-12-04T06:30:00Z")],
    "agent-pr-gate.yml": [plain(3, "queued", "2026-12-04T10:30:00Z")],                // 47 min in the queue: young
  });
  assert.deepEqual(await H.stalled(args), []);
  assert.deepEqual(calls, []);
});

test("a run queued for longer than the limit never got a runner: cancelled before the start; no run at all is started", async () => {
  // Four daily runs have been queued since 2026-12-02; such a run holds its workflow's concurrency group.
  const { calls, args } = plainGithub({
    "update.yml": [plain(46877940504, "queued", "2026-12-04T08:00:00Z"), plain(5, "completed", "2026-12-04T07:00:00Z")],
    "agent-pr-gate.yml": [],
  });
  assert.deepEqual(await H.stalled(args), ["stalled: update.yml started again (last run 197 min old)", "stalled: agent-pr-gate.yml started again (no run)"]);
  assert.deepEqual(calls, [["cancel", 46877940504], ["dispatch", "update.yml"], ["dispatch", "agent-pr-gate.yml"]]);
});

test("a workflow's runs are asked from GitHub once per pass, and anew only before a start", async () => {
  const { calls, args } = plainGithub({
    "update.yml": [plain(1, "completed", "2026-12-04T11:00:00Z")],
    "agent-pr-gate.yml": [plain(2, "completed", "2026-12-04T09:00:00Z")],             // 137 min: over its 120
  });
  const asked = [];
  const list = args.github.rest.actions.listWorkflowRuns;
  args.github.rest.actions.listWorkflowRuns = (a) => { asked.push(`${a.workflow_id}@${a.branch}`); return list(a); };
  args.runsOf = H.lister(args.github, "o", "r");
  for (const file of ["update.yml", "agent-pr-gate.yml"]) await args.runsOf(file);    // as reconcile() did before
  await H.stalled(args);
  assert.deepEqual(asked, ["update.yml@main", "agent-pr-gate.yml@main", "agent-pr-gate.yml@main"]);
  assert.deepEqual(calls, [["dispatch", "agent-pr-gate.yml"]]);
});

test("an agent's pull request that no gate run has seen starts the gate", async () => {
  // #502 (2026-12-16): opened at 21:00:01, the gate of 20:39 was too young for its limit, and the next one came at 21:15
  const pull = (number, created_at, labels = ["agent", "process"], login = "github-actions[bot]") => ({ number, created_at, labels: labels.map((name) => ({ name })), user: { login } });
  const pass = async (pulls, runs) => {
    const { calls, args } = plainGithub({ "agent-pr-gate.yml": runs });
    args.github.rest.pulls = { list: async () => ({ data: pulls }) };
    return [await H.gateNewPull(args), calls];
  };
  const seen = plain(1, "completed", "2026-12-04T11:00:00Z");
  const late = pull(502, "2026-12-04T11:05:00Z");
  assert.deepEqual(await pass([late], [seen]), [["agent-pr-gate.yml started for the new #502"], [["dispatch", "agent-pr-gate.yml"]]]);
  assert.deepEqual(await pass([late], []), [["agent-pr-gate.yml started for the new #502"], [["dispatch", "agent-pr-gate.yml"]]]);
  for (const [pulls, runs] of [
    [[], [seen]],
    [[pull(502, "2026-12-04T10:59:00Z")], [seen]],                                                  // the gate saw it
    [[late], [plain(2, "in_progress", "2026-12-04T10:50:00Z"), seen]],                              // its next round sees it
    [[pull(503, "2026-12-04T11:05:00Z", ["agent"], "somebody")], [seen]],                           // an outsider's
    [[pull(504, "2026-12-04T11:05:00Z", ["agent", "gate-stopped"])], [seen]],                       // waits for its owner
  ]) assert.deepEqual(await pass(pulls, runs), [[], []]);
});

test("a workflow that this pass has started already is not started twice", async () => {
  // dispatchDoctor starts the process-doctor, and the list that stalled() remembers is older than that
  const { calls, args } = plainGithub({
    "update.yml": [plain(1, "completed", "2026-12-04T09:00:00Z")], "agent-pr-gate.yml": [plain(2, "completed", "2026-12-04T11:00:00Z")],
  });
  args.runsOf = H.lister(args.github, "o", "r");
  await args.runsOf("update.yml");
  await args.github.rest.actions.createWorkflowDispatch({ workflow_id: "update.yml" });
  calls.length = 0;
  assert.deepEqual(await H.stalled(args), []);
  assert.deepEqual(calls, []);
});

test("a scheduled agent workflow is watched by its period: one queued past it is cancelled and started again; a younger and a weekly one are left alone", async () => {
  // Daily status #342: Daily status, Parser doctor, Process retro and Site designer queued since 2026-12-02.
  // The refused one is first in the table: a refused start begins no session, so it takes no slot and the next one is started.
  const { calls, args } = plainGithub({
    "daily-status.lock.yml": [plain(46877940504, "queued", "2026-12-02T17:22:00Z"), plain(5, "completed", "2026-12-01T10:06:00Z")], // 2515 min: over the 1560 of a daily one
    "pr-reviewer.lock.yml": [plain(9, "completed", "2026-12-04T09:00:00Z")],   // 137 min: under the 300 of one every 3 h
    "site-designer.lock.yml": [plain(8, "completed", "2026-12-02T10:50:00Z")], // 2 days: under the 8 days of a weekly one
  }, { "process-retro.lock.yml": 502 });
  args.table = [["process-retro.lock.yml", 1560], ["daily-status.lock.yml", 1560], ["pr-reviewer.lock.yml", 300], ["site-designer.lock.yml", 10200]];
  args.off = new Map([["site-designer.lock.yml", "disabled_manually"]]);
  assert.deepEqual(await H.stalled(args), [
    "process-retro.lock.yml: not started (502; no run)",
    "stalled: daily-status.lock.yml started again (last run 2515 min old)",
    "site-designer.lock.yml: not started (disabled_manually)",
  ]);
  assert.deepEqual(calls, [["dispatch", "process-retro.lock.yml"], ["cancel", 46877940504], ["dispatch", "daily-status.lock.yml"]]);
});

test("stalled agents are started one per run, as agent-retry re-runs one run per pass: three give one start and two waiting lines, and each next call starts the next one", async () => {
  // A start of an agent is a model session, and a burst of sessions met 429 [1302] (2026-11-27 07:21 and 07:35 UTC).
  // The plain workflows start no session, so Update data does not count.
  const { calls, args } = plainGithub({
    "update.yml": [plain(1, "completed", "2026-12-04T09:52:00Z")],             // 85 min: over its 65
    "daily-status.lock.yml": [plain(2, "queued", "2026-12-02T17:22:00Z")],     // 2515 min: over its 1560, and it never got a runner
    "process-retro.lock.yml": [plain(3, "completed", "2026-12-02T17:37:00Z")], // 2500 min
    "site-designer.lock.yml": [],                                            // no run at all
  });
  args.table = [["update.yml", 65], ["daily-status.lock.yml", 1560], ["process-retro.lock.yml", 1560], ["site-designer.lock.yml", 10200]];
  assert.deepEqual(await H.stalled(args), [
    "stalled: update.yml started again (last run 85 min old)",
    "stalled: daily-status.lock.yml started again (last run 2515 min old)",
    "process-retro.lock.yml: waits for the next run (last run 2500 min old)",
    "site-designer.lock.yml: waits for the next run (no run)",
  ]);
  assert.deepEqual(calls, [["dispatch", "update.yml"], ["cancel", 2], ["dispatch", "daily-status.lock.yml"]]);
  // the next run: the two started have a young run and are left alone, and the first waiting one is started
  calls.length = 0;
  assert.deepEqual(await H.stalled(args), ["stalled: process-retro.lock.yml started again (last run 2500 min old)", "site-designer.lock.yml: waits for the next run (no run)"]);
  assert.deepEqual(calls, [["dispatch", "process-retro.lock.yml"]]);
  calls.length = 0;
  assert.deepEqual(await H.stalled(args), ["stalled: site-designer.lock.yml started again (no run)"]);
  assert.deepEqual(calls, [["dispatch", "site-designer.lock.yml"]]);
  calls.length = 0;
  assert.deepEqual(await H.stalled(args), []);
  assert.deepEqual(calls, []);
});

test("every workflow with a schedule is watched by its own period, and the Clock with them", () => {
  // Read from the files, so a new scheduled workflow cannot be left out (process retro and parser doctor, #342) and a new
  // schedule needs no change of the script
  assert.deepEqual(["0 */2 * * *", "20 11 * * *", "51 9 * * 1", "10 1,5,9,13,17,21 * * *", "7,37 * * * *"].map(H.periodOf), [120, 1440, 10080, 240, 30]);
  const fs = require("fs");
  const dir = ".github/workflows";
  const read = (f) => fs.readFileSync(`${dir}/${f}`, "utf8");
  const table = new Map(H.scheduleTable(fs));
  const scheduled = fs.readdirSync(dir).filter((f) => f.endsWith(".yml") && read(f).includes("\n  schedule:\n")
    && (!f.endsWith(".lock.yml") || fs.existsSync(`${dir}/${f.replace(/\.lock\.yml$/, ".md")}`)));
  assert.ok(scheduled.length >= 20);
  assert.deepEqual([...table.keys()].sort(), [...scheduled, "clock.yml"].sort());
  // half-hourly, hourly and three-hourly plain workflows; daily and weekly ones wait for a late slot; agents get two hours
  assert.deepEqual(["clock.yml", "update.yml", "site-check.yml", "agent-models.yml", "toolchain.yml", "codeql.yml", "issue-worker.lock.yml", "process-doctor.lock.yml"].map((f) => table.get(f)),
    [75, 35, 65, 185, 1920, 10560, 240, 1920]);
  assert.equal(table.has("ci-doctor.lock.yml"), false);        // started by events alone
  const order = [...table.keys()].map((f) => f.endsWith(".lock.yml"));
  assert.deepEqual(order, [...order].sort());                  // a refused list of an agent's runs never keeps a plain one waiting
  // it can start each of them, and a start without inputs does what the schedule does (three only listed what they would do)
  for (const f of table.keys()) {
    assert.match(read(f), /\n {2}"?workflow_dispatch"?:/, f);
    assert.doesNotMatch(read(f), /\n {6}dry_run:\n(?: {8}.*\n)* {8}default: true/, f);
  }
});

test("a plain workflow gets its issue at the second failed run in a row, for one request while it works", async () => {
  const wf = { id: 31, name: "Update shelters", path: ".github/workflows/shelters.yml", state: "active" };
  const broken = [job("update", "failure", [["Commit when shelters changed", "failure"]])];
  const [first, second, good] = [run("failure", "2026-12-05T05:00:00Z"), run("failure", "2026-12-06T05:00:00Z"), run("success", "2026-12-07T05:00:00Z")];
  const jobs = { [first.id]: broken, [second.id]: broken, [good.id]: [job("update", "success")] };
  const of = (runs, issues) => { const t = fakeGithub(runs, jobs, issues); return { calls: t.calls, args: { ...t.args, workflow: wf } }; };
  assert.equal(await H.reconcilePlain(of([first]).args), "failed 1 time, waits for the next run");
  const { calls, args: twice } = of([second, first]);
  assert.equal(await H.reconcilePlain(twice), "opened #200");
  assert.equal(calls[0][1].title, "[aw] Update shelters: 2 failed runs in a row");
  assert.match(calls[0][1].body, /update \/ Commit when shelters changed/);
  const issue = { number: 333, title: "x", body: H.marker(wf.path) };
  assert.equal(await H.reconcilePlain(of([good, second, first], [issue]).args), "closed #333");
  const { args } = of([good, second, first]);
  args.github.rest.actions.listJobsForWorkflowRunAttempt = () => assert.fail("a good last run needs no look at its jobs");
  assert.equal(await H.reconcilePlain(args), "ok");
});

test("which workflows are plain", () => {
  const is = (path, state = "active") => H.isPlain({ path: `.github/workflows/${path}`, state });
  assert.deepEqual(["shelters.yml", "workflow-maintainer.yml", "cao-validate.yml"].map((p) => is(p)), [true, true, true]);
  assert.deepEqual(["ci.yml", "update.yml", "agent-pr-gate.yml", "agent-health.yml", "issue-worker.lock.yml"].map((p) => is(p)), [false, false, false, false, false]);
  assert.equal(is("shelters.yml", "disabled_manually"), false);
  assert.equal(H.isPlain({ path: "dynamic/github-code-scanning/codeql", state: "active" }), false);
  // the canary is neither: its runs are the Toolchain keeper's, weeks apart
  assert.deepEqual(["pr-fixer.lock.yml", "agent-canary.lock.yml", "ci.yml"].map((f) => H.isAgent({ path: `.github/workflows/${f}` })), [true, false, false]);
  assert.equal(is("agent-canary.lock.yml"), false);
});
