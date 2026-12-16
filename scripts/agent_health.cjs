// Agent health: one issue per workflow while its runs fail, closed by itself when a run succeeds again: for a
// gh-aw agent from the first failed run, for a plain workflow (no agent) from the second in a row. Replaces gh-aw's issue per failure ("[aw] X: engine driver crashed", "timed out")
// and its ever-growing "[aw] Detection Runs" tracker, both turned off in the workflows' frontmatter.
//
// The state lives in GitHub itself: every call rebuilds the issue from the workflow's latest runs,
// so a missed event (runs started with GITHUB_TOKEN fire no workflow_run) is caught by the schedule.
// Used by .github/workflows/agent-health.yml through actions/github-script; tests: tests/agent_health.test.mjs.

const LABEL = "agent-health";
const LABELS = ["agentic-workflows", LABEL];
// Steps whose failure says nothing about the agent's work. gh-aw v1.2.2's step-summary parser throws
// "Maximum call stack size exceeded" on long sessions after the agent finished and its outputs went out.
const IGNORED_STEPS = new Set(["Parse agent logs for step summary"]);
// Conclusions that are neither a success nor a failure of the agent.
const NEUTRAL = new Set(["cancelled", "skipped", "action_required", "neutral", "stale"]);
// A job or step that did not do its work.
const BAD = new Set(["failure", "timed_out", "cancelled"]);
// The conclusion job's copy of the agent job's result: it fails whenever the agent job does. Alone, with a green
// agent job, it counts only when gh-aw says the session was unfinished (noteUnfinished): pr-fixer 45835195530 on
// 2026-11-26 had sent its `no fix`, while a Pi session that its model refused for good ends green with nothing done.
const HANDLER_STEP = "Handle agent failure";
const SHOWN = 10;

const marker = (path) => `<!-- agent-health: ${path} -->`;

/** Whether the agent job failed by itself: false when it is there and none of its failed steps counts. */
function agentFailed(jobs) {
  const agent = (jobs || []).find((j) => j.name === "agent");
  if (!agent) return true;
  const bad = (agent.steps || []).filter((s) => BAD.has(s.conclusion));
  return BAD.has(agent.conclusion) && !(bad.length && !bad.some((s) => !IGNORED_STEPS.has(s.name)));
}

/** The conclusion job whose «Handle agent failure» failed although the agent job passed, or undefined. */
function handlerAlone(jobs) {
  if (!(jobs || []).some((j) => j.name === "agent" && j.conclusion === "success")) return undefined;
  return jobs.find((j) => (j.steps || []).some((s) => s.name === HANDLER_STEP && BAD.has(s.conclusion)));
}

/**
 * Mark the conclusion job that failed alone as `unfinished` when its annotations name a report_incomplete: the
 * session ended with no final safe output, or said it could not finish (scripts/agent_failures.py, the same rule).
 * From 2026-12-13 to 16 fifteen such runs passed for good ones and closed the issues of failing agents.
 */
function noteUnfinished(jobs, annotations) {
  const job = handlerAlone(jobs);
  if (job) job.unfinished = (annotations || []).some((a) => /report_incomplete/.test(a.message || ""));
  return jobs;
}

/** The failed steps of a run's jobs that count, as "job / step" strings. */
function failedSteps(jobs) {
  const real = agentFailed(jobs) || (jobs || []).some((j) => j.unfinished);
  const out = [];
  for (const job of jobs || []) {
    if (!BAD.has(job.conclusion)) continue;
    const bad = (job.steps || []).filter((s) => BAD.has(s.conclusion));
    if (!bad.length) out.push(`${job.name} (${job.conclusion})`);
    for (const s of bad) {
      if (IGNORED_STEPS.has(s.name) || (s.name === HANDLER_STEP && !real)) continue;
      const note = job.unfinished && s.name === HANDLER_STEP ? " (unfinished session)" : s.conclusion === "failure" ? "" : ` (${s.conclusion})`;
      out.push(`${job.name} / ${s.name}${note}`);
    }
  }
  return out;
}

/** A run that is being re-run, as its first attempt: GitHub lists the run in progress with no conclusion while
 * its second attempt runs (agent-retry.yml), and the first attempt's jobs say whether it failed. */
function firstAttempt(run, jobs) {
  return { ...run, status: "completed", conclusion: (jobs || []).some((j) => BAD.has(j.conclusion)) ? "failure" : "success", run_attempt: 1, first_attempt: true };
}

/**
 * The newest runs of a workflow on main, whatever their state; a try on a branch (toolchain.yml) says nothing about it.
 * One question per workflow and call of main(), `again` asks anew: all workflows together have 1,000 requests an hour,
 * and with a list per state this script took 150 of them each time, twice an hour since the Clock starts it.
 */
function lister(github, owner, repo) {
  const known = new Map();
  return (file, again = false) => {
    if (again || !known.has(file)) {
      known.set(file, github.rest.actions.listWorkflowRuns({ owner, repo, workflow_id: file, branch: "main", per_page: 100 })
        .then(({ data }) => [...data.workflow_runs].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))));
    }
    return known.get(file);
  };
}

/**
 * The runs of a workflow that count, newest first: its completed runs and, for a run being re-run, that run's
 * first attempt. On 2026-11-25 the issue worker's 45684338261 and 45690181810 were in progress on attempt 2, the
 * completed ones showed the good run 45663764218 of 17:35 first, and issue 158 was closed as recovered.
 */
async function countedRuns(github, owner, repo, listed) {
  const counted = await Promise.all(listed.filter((r) => r.status === "completed" || (r.run_attempt || 1) > 1).map(async (run) =>
    run.status === "completed" ? run
      : firstAttempt(run, (await github.rest.actions.listJobsForWorkflowRunAttempt({ owner, repo, run_id: run.id, attempt_number: 1, per_page: 100 })).data.jobs)));
  return counted;
}

/** The failures an issue's table names, newest first: [{id, at}] from its rows `| [id](url) | 2026-11-25 19:23 UTC |`. */
function namedFailures(issue) {
  return [...(issue.body || "").matchAll(/^\| \[(\d+)\]\([^)]*\) \| (\d{4}-\d\d-\d\d \d\d:\d\d) UTC\b/gm)]
    .map((m) => ({ id: Number(m[1]), at: Date.parse(`${m[2].replace(" ", "T")}:00Z`) }));
}

/** Minutes a step or job ran, or null. */
function minutes(a, b) {
  if (!a || !b) return null;
  return Math.round((Date.parse(b) - Date.parse(a)) / 60000);
}

/**
 * Whether the quota gate (scripts/zai_gate.py) skipped a `success` run: its `agent` job is `skipped`. Such a run is
 * green in ten seconds and says nothing about the agent (on 2026-11-30 the skip of 46486835035, 18:40 UTC, shut
 * the process-doctor's #316 over two failed runs; the re-run of 21:26 UTC was the run that did the work).
 */
function gateSkipped(jobs) {
  const agent = (jobs || []).find((j) => j.name === "agent");
  return !!agent && agent.conclusion === "skipped";
}

/**
 * The failure streak of one workflow: runs newest first (those of countedRuns), jobsOf(run) gives its jobs.
 * Returns {streak: [{run, steps, mins}], recovered: run|null}; recovered is the newest good run. A `success` run
 * that the quota gate skipped (gateSkipped) is passed over like a NEUTRAL one: it recovers nothing.
 */
async function streakOf(runs, jobsOf) {
  const streak = [];
  for (const run of runs) {
    if (run.status !== "completed" || NEUTRAL.has(run.conclusion)) continue;
    const jobs = await jobsOf(run);
    if (run.conclusion === "success") {
      if (gateSkipped(jobs)) continue; // the agent never ran: neither a recovery nor a failure
      return { streak, recovered: run };
    }
    const steps = failedSteps(jobs);
    if (!steps.length) return { streak, recovered: run }; // only an ignored step failed: the agent did its work
    const agent = (jobs || []).find((j) => j.name === "agent");
    streak.push({ run, steps, mins: agent ? minutes(agent.started_at, agent.completed_at) : null });
    if (streak.length >= 30) break;
  }
  return { streak, recovered: null };
}

function title(name, streak) {
  const timedOut = streak.some((f) => f.steps.some((s) => /timed_out|cancelled/.test(s)));
  return `[aw] ${name}: ${streak.length} failed run${streak.length > 1 ? "s" : ""} in a row${timedOut ? " (timeout)" : ""}`;
}

function body(name, path, streak) {
  const rows = streak.slice(0, SHOWN).map(({ run, steps, mins }) =>
    `| [${run.id}](${run.html_url}) | ${run.created_at.replace("T", " ").slice(0, 16)} UTC${run.first_attempt ? " (first attempt; re-run under way)" : ""} | ${run.event} | ${mins ?? "?"} min | ${steps.join("<br>")} |`);
  const first = streak[streak.length - 1].run;
  return [
    marker(path),
    `**${name}** has failed ${streak.length} time${streak.length > 1 ? "s" : ""} in a row, since ${first.created_at.replace("T", " ").slice(0, 16)} UTC.`,
    "",
    "| Run | Started | Event | Agent job | Failed steps |",
    "| --- | --- | --- | --- | --- |",
    ...rows,
    streak.length > SHOWN ? `\n…and ${streak.length - SHOWN} older failed runs.` : "",
    "",
    "This issue is kept by `agent-health.yml`: it is rewritten after every run of the workflow and closes by itself " +
      "when a run succeeds. Fix the cause in the workflow or close it with the reason; do not open a second one.",
  ].join("\n");
}

/** Reconcile one workflow ({id, name, path}) with its issue, which opens at `least` failed runs in a row. Returns what was done. */
async function reconcile({ github, owner, repo, workflow, openIssues, closedIssues = [], core, least = 1, runsOf = lister(github, owner, repo) }) {
  const runs = await countedRuns(github, owner, repo, await runsOf(fileOf(workflow)));
  const jobsOf = async (run) => {
    const { data: { jobs } } = await github.rest.actions.listJobsForWorkflowRunAttempt({ owner, repo, run_id: run.id, attempt_number: run.run_attempt || 1, per_page: 100 });
    const alone = handlerAlone(jobs);
    if (!alone) return jobs;
    return noteUnfinished(jobs, (await github.rest.checks.listAnnotations({ owner, repo, check_run_id: alone.id, per_page: 50 })).data);
  };
  const { streak, recovered } = await streakOf(runs, jobsOf);
  const issue = openIssues.find((i) => (i.body || "").includes(marker(workflow.path)));
  if (!streak.length) {
    if (!issue) return "ok";
    // Only a good run newer than every failure the issue names recovers it: one that the runs listed no longer
    // show (it fell off the page of 40) is not answered by a good run that is older than it.
    const named = namedFailures(issue).filter((f) => !recovered || f.id !== recovered.id);
    if (recovered && named.some((f) => !(Date.parse(recovered.created_at) > f.at))) {
      core.info(`${workflow.name}: kept #${issue.number}: run ${recovered.id} is older than the failures it names`);
      return `kept #${issue.number}`;
    }
    const how = recovered ? `[run ${recovered.id}](${recovered.html_url}) succeeded at ${recovered.updated_at.replace("T", " ").slice(0, 16)} UTC` : "no failed run is left";
    await github.rest.issues.createComment({ owner, repo, issue_number: issue.number, body: `Recovered: ${how}. Closing.` });
    await github.rest.issues.update({ owner, repo, issue_number: issue.number, state: "closed", state_reason: "completed" });
    core.info(`${workflow.name}: closed #${issue.number}`);
    return `closed #${issue.number}`;
  }
  // A streak whose issue was closed after its newest failure was handled (the process-doctor closes an
  // issue when its cause is fixed, before the agent runs again): no second issue for the same runs.
  const newest = Date.parse(streak[0].run.updated_at || streak[0].run.created_at);
  const prev = closedIssues
    .filter((i) => i.closed_at && (i.body || "").includes(marker(workflow.path)))
    .sort((a, b) => Date.parse(b.closed_at) - Date.parse(a.closed_at))[0];
  if (prev && Date.parse(prev.closed_at) > newest) {
    if (!issue) return `handled in #${prev.number}`;
    if (issue.number > prev.number) {
      await github.rest.issues.createComment({ owner, repo, issue_number: issue.number,
        body: `Closing: the same failed runs as #${prev.number}, which was closed after them. A new failure opens a new issue.` });
      await github.rest.issues.update({ owner, repo, issue_number: issue.number, state: "closed", state_reason: "not_planned" });
      core.info(`${workflow.name}: closed duplicate #${issue.number} of #${prev.number}`);
      return `closed duplicate #${issue.number}`;
    }
  }
  const t = title(workflow.name, streak), b = body(workflow.name, workflow.path, streak);
  if (!issue) {
    if (streak.length < least) return `failed ${streak.length} time, waits for the next run`;
    const { data: made } = await github.rest.issues.create({ owner, repo, title: t, body: b, labels: LABELS });
    core.info(`${workflow.name}: opened #${made.number}`);
    return `opened #${made.number}`;
  }
  if (issue.title === t && issue.body === b) return `kept #${issue.number}`;
  await github.rest.issues.update({ owner, repo, issue_number: issue.number, title: t, body: b });
  core.info(`${workflow.name}: updated #${issue.number}`);
  return `updated #${issue.number}`;
}

/** gh-aw's own failure notices, which agent-health replaces: an issue per failure and the detection tracker. */
function isLegacy(issue) {
  if (issue.state !== "open" || issue.pull_request) return false;
  const body = issue.body || "";
  if (body.includes("<!-- agent-health:")) return false;
  return body.includes("<!-- gh-aw-failure-issue: true") || issue.title === "[aw] Detection Runs";
}

/** Close gh-aw's old failure issues with a pointer to the health issue of that agent, if any is open. */
async function retireLegacy({ github, owner, repo, core }) {
  const open = await github.paginate(github.rest.issues.listForRepo, { owner, repo, state: "open", labels: "agentic-workflows", per_page: 100 });
  const health = open.filter((i) => (i.body || "").includes("<!-- agent-health:"));
  const done = [];
  for (const issue of open.filter(isLegacy)) {
    const wf = ((issue.body || "").match(/gh-aw-failure-issue: true, workflow_id: ([\w.-]+)/) || [])[1];
    const now = wf && health.find((h) => h.body.includes(`/${wf}.lock.yml -->`));
    const where = now ? `Its runs still fail: see #${now.number}.` : wf ? "Its runs pass again." : "";
    const text = issue.title === "[aw] Detection Runs"
      ? "Closing: detector failures stay in each run's diagnostics now (threat-detection.report-as-issue: false), so this tracker no longer grows."
      : `Closing: gh-aw no longer opens an issue per failure. agent-health.yml keeps one self-closing issue per failing agent instead. ${where}`;
    await github.rest.issues.createComment({ owner, repo, issue_number: issue.number, body: text.trim() });
    await github.rest.issues.update({ owner, repo, issue_number: issue.number, state: "closed", state_reason: "not_planned" });
    core.info(`closed legacy #${issue.number}`);
    done.push(`closed legacy #${issue.number}`);
  }
  return done;
}

// The process-doctor agent reads the failures behind every health issue and fixes the process.
const DOCTOR = "process-doctor.lock.yml";
const DOCTOR_SAID = /process[ -]doctor/i; // its comments carry its name (and gh-aw's footer)
const DOCTOR_COOLDOWN_MS = 2 * 3600 * 1000;
// While its issues stay open (a health issue it already read, its own workflow-change issues) the doctor
// looks again once a day, also when GitHub dropped its daily schedule. Every 4 hours, as until 2026-12-16, it
// read the same report up to six times a day, half an hour of the free model each time.
const DOCTOR_RECHECK_MS = 24 * 3600 * 1000;
const DOCTOR_OWNS = ["agent-health", "workflow-change"];
// A workflow change the maintainer refused (a `run:` script) waits for Casper or the owner: the doctor can
// neither close it nor file it again, so a recheck for it is the same answer at the price of a run.
const NEEDS_CASPER = "needs-casper";
const BUSY = new Set(["queued", "in_progress", "waiting", "requested", "pending"]);

/**
 * Start the process-doctor for the open health issues it has not commented on yet, at most once per
 * DOCTOR_COOLDOWN_MS and never while a doctor run is waiting or running. Issues opened with
 * GITHUB_TOKEN start no workflow by themselves; a workflow_dispatch made with it does. An issue
 * labelled NEEDS_CASPER is in neither list: not fresh, not rechecked.
 */
async function dispatchDoctor({ github, owner, repo, core, ref = "main", now = Date.now() }) {
  const open = await github.paginate(github.rest.issues.listForRepo, { owner, repo, state: "open", labels: "agentic-workflows", per_page: 100 });
  const labels = (i) => (i.labels || []).map((l) => (typeof l === "string" ? l : l.name));
  const fresh = [], seen = [];
  for (const issue of open) {
    if (issue.pull_request || !labels(issue).some((l) => DOCTOR_OWNS.includes(l))) continue;
    if (labels(issue).includes(NEEDS_CASPER)) continue;
    if (!labels(issue).includes(LABEL)) { seen.push(issue.number); continue; } // its own workflow-change issue
    const comments = issue.comments
      ? await github.paginate(github.rest.issues.listComments, { owner, repo, issue_number: issue.number, per_page: 100 })
      : [];
    (comments.some((c) => DOCTOR_SAID.test(c.body || "")) ? seen : fresh).push(issue.number);
  }
  if (!fresh.length && !seen.length) return "doctor: nothing new";
  let runs;
  try {
    ({ data: { workflow_runs: runs } } = await github.rest.actions.listWorkflowRuns({ owner, repo, workflow_id: DOCTOR, per_page: 5 }));
  } catch (e) {
    if (e.status === 404) return "doctor: not installed";
    throw e;
  }
  if (runs.some((r) => BUSY.has(r.status))) return "doctor: already running";
  const last = runs.length ? Date.parse(runs[0].created_at) : 0;
  const wait = fresh.length ? DOCTOR_COOLDOWN_MS : DOCTOR_RECHECK_MS;
  if (now - last < wait) return `doctor: ran at ${runs[0].created_at}, waits`;
  const issue = Math.min(...(fresh.length ? fresh : seen));
  await github.rest.actions.createWorkflowDispatch({ owner, repo, workflow_id: DOCTOR, ref, inputs: { issue: String(issue) } });
  core.info(`dispatched the process-doctor for #${issue} (new: ${fresh.join(", ") || "none"}; open: ${seen.join(", ") || "none"})`);
  return fresh.length ? `doctor: dispatched for #${issue}` : `doctor: recheck of #${issue}`;
}

// GitHub gives each cron line of this repository about two runs a day, whatever it asks (2026-12-02 to 12-16: Update data 54 of
// some 1,390 slots, the site check and Agent retry 26 or 27), and moves a daily one by up to six hours (20 to 30 hours between
// two). A start made with GITHUB_TOKEN is never dropped, so agent-health, which the Clock starts twice an hour, starts every
// workflow whose last run is older than its period and this slack, in minutes: two hours for an agent, since its second run is a
// model session, and eight for a daily or weekly workflow, which would run twice when its late slot comes after all.
const SLACK = { plain: 5, agent: 120, daily: 480 };
// The Clock has no schedule, it starts itself every 25 minutes (clock.yml): [its file, the minutes after which the chain is broken].
const CLOCK = ["clock.yml", 75];

/** The minutes between two runs of a cron line of the lock files: a week when a weekday is named, the hour step
 * (every n hours, or a list of hours), else a day; a list of minutes spreads the runs over the hour. */
function periodOf(cron) {
  const [min, hour, , , dow] = cron.split(" ");
  const hours = hour.startsWith("*/") ? 60 * Number(hour.slice(2)) : Math.round(1440 / hour.split(",").length);
  return dow !== "*" ? 7 * 1440 : hour !== "*" ? hours : Math.round(60 / min.split(",").length);
}

/** Every workflow of the checkout with a schedule, and the Clock, as [file, the minutes it may go without a run], the plain ones first.
 * Read from the files: a table here that a test held against them refused every new schedule the process-doctor asked for. */
function scheduleTable(fs, dir = ".github/workflows") {
  const files = fs.readdirSync(dir).filter((f) => f.endsWith(".yml") && (!AGENT_FILE.test(f) || fs.existsSync(`${dir}/${f.replace(AGENT_FILE, ".md")}`))).sort();
  const rows = files.map((f) => [f, /^ {2}schedule:\n(?:\s*#.*\n)*\s*- cron: "([^"]+)"/m.exec(fs.readFileSync(`${dir}/${f}`, "utf8"))])
    .filter(([, cron]) => cron).map(([f, cron]) => {
      const period = periodOf(cron[1]);
      return [f, period + (period >= 1440 ? SLACK.daily : AGENT_FILE.test(f) ? SLACK.agent : SLACK.plain)];
    });
  return [...(files.includes(CLOCK[0]) ? [CLOCK] : []), ...rows.filter(([f]) => !AGENT_FILE.test(f)), ...rows.filter(([f]) => AGENT_FILE.test(f))];
}

// A start of an agent workflow is a model session, and a burst of sessions met 429 [1302] (2026-11-27 07:21 and
// 07:35 UTC; AGENTS.md): as scripts/agent_retry.py re-runs one run per pass, stalled() starts at most one agent
// per call and lists the others as waiting for the next run. The plain workflows start no session.
const AGENT_FILE = /\.lock\.yml$/;
// The states of the workflow list that mean its owner switched it off; a missing state is not one of them.
const OFF = new Set(["disabled_manually", "disabled_inactivity", "disabled_fork"]);

/**
 * Start each watched workflow whose newest run is older than its limit. A run still going means the workflow
 * is alive: nothing is started behind it. A run still queued for longer than the limit never got a runner
 * (four daily runs have been queued since 2026-12-02) and holds the workflow's concurrency group, so it is
 * cancelled before the start. A workflow switched off (`off`, by file name and state) is its owner's decision,
 * and a refused cancel or start is one line, so the other workflows are still handled. At most one agent
 * workflow (AGENT_FILE) is started per call, the first stalled one of the table; the others wait for the next
 * run, which finds the started one young and starts the next. A refused start began no session, so it takes
 * no slot: one refused for good (a 403, a 422) must not hold the others back. Returns what was done.
 */
async function stalled({ github, owner, repo, core, table, ref = "main", now = Date.now(), off = new Map(), runsOf = lister(github, owner, repo) }) {
  const done = [];
  let started = false;
  for (const [workflow_id, limit] of table) {
    if (off.has(workflow_id)) { done.push(`${workflow_id}: not started (${off.get(workflow_id)})`); continue; }
    const alive = (list) => list.some((r) => r.status === "in_progress") || (list.length > 0 && now - Date.parse(list[0].created_at) < limit * 60000);
    let runs;
    try {
      runs = await runsOf(workflow_id);
      if (alive(runs)) continue;
      runs = await runsOf(workflow_id, true); // dispatchDoctor may have started it a moment ago
      if (alive(runs)) continue;
    } catch (e) {
      if (e.status === 404) { done.push(`${workflow_id}: not installed`); continue; }
      throw e;
    }
    const mins = runs.length ? Math.round((now - Date.parse(runs[0].created_at)) / 60000) : null;
    const last = mins === null ? "no run" : `last run ${mins} min old`;
    if (started && AGENT_FILE.test(workflow_id)) { done.push(`${workflow_id}: waits for the next run (${last})`); continue; }
    const stuck = runs.filter((r) => BUSY.has(r.status));
    try {
      for (const run of stuck) await github.rest.actions.cancelWorkflowRun({ owner, repo, run_id: run.id });
      await github.rest.actions.createWorkflowDispatch({ owner, repo, workflow_id, ref });
    } catch (e) {
      done.push(`${workflow_id}: not started (${e.status || e.message}; ${last})`);
      continue;
    }
    started = started || AGENT_FILE.test(workflow_id);
    core.info(`stalled: ${workflow_id} started again (${last}${stuck.length ? `; run ${stuck.map((r) => r.id).join(", ")} cancelled` : ""})`);
    done.push(`stalled: ${workflow_id} started again (${last})`);
  }
  return done;
}

/** Start the Agent PR gate for an agent's pull request that none of its runs has seen. Its schedule is half an hour on paper and
 * two hours in practice, and a PR needs it twice: the ledger PRs of 2026-12-16 waited longer than the agent had worked. */
const GATE = "agent-pr-gate.yml";
const BOT = "github-actions[bot]";
async function gateNewPull({ github, owner, repo, core, ref = "main", runsOf = lister(github, owner, repo) }) {
  const { data } = await github.rest.pulls.list({ owner, repo, state: "open", sort: "created", direction: "desc", per_page: 30 });
  const labels = (p) => (p.labels || []).map((l) => l.name);
  const newest = data.find((p) => p.user && p.user.login === BOT && labels(p).includes("agent") && !labels(p).includes("gate-stopped"));
  if (!newest) return [];
  const unseen = (runs) => !runs.some((r) => BUSY.has(r.status) || r.created_at > newest.created_at);
  if (!unseen(await runsOf(GATE)) || !unseen(await runsOf(GATE, true))) return [];
  await github.rest.actions.createWorkflowDispatch({ owner, repo, workflow_id: GATE, ref });
  core.info(`${GATE} started for #${newest.number}`);
  return [`${GATE} started for the new #${newest.number}`];
}

// The plain workflows fail too, and nobody looked: «Update shelters» failed every day from 2026-11-29 to 12-13, the CAO
// validation on every change of a workflow since 11-26. One failed run is often GitHub's own (a 5xx), so the issue opens
// at the second in a row. Left out: the three whose failures start the CI doctor (ci-doctor.md), and this one itself.
const PLAIN_LEAST = 2;
const OTHERS_WATCH = new Set(["ci.yml", "update.yml", "agent-pr-gate.yml", "agent-health.yml"]);
const fileOf = (w) => w.path.replace(/^.*\//, "");
// The canary of the Toolchain keeper is no agent of the team: it runs once in weeks, and toolchain.py reads its runs. An issue
// about a bad hour of the model on main would stay open until the next release of gh-aw.
const CANARY = "agent-canary.lock.yml";
const isAgent = (w) => AGENT_FILE.test(w.path) && fileOf(w) !== CANARY;
const isPlain = (w) => /^\.github\/workflows\/[\w.-]+\.yml$/.test(w.path) && !AGENT_FILE.test(w.path) && !OFF.has(w.state) && !OTHERS_WATCH.has(fileOf(w));

/** Reconcile one plain workflow. Its newest run on main tells most of the time that there is nothing to do: no look at its jobs. */
async function reconcilePlain(a) {
  const { workflow, openIssues, runsOf = lister(a.github, a.owner, a.repo) } = a;
  const last = (await runsOf(fileOf(workflow))).find((r) => r.status === "completed");
  if ((!last || !BAD.has(last.conclusion)) && !openIssues.some((i) => (i.body || "").includes(marker(workflow.path)))) return "ok";
  return reconcile({ ...a, runsOf, least: PLAIN_LEAST });
}

/** Entry point for actions/github-script: the gh-aw agents (workflows with a .md source), then the plain workflows. */
// Which workflows a call reconciles: all of them on the schedule or a manual run; on a workflow_run event
// the one that finished plus every workflow with an open issue. GitHub often skips the :17/:47 schedule
// for hours (24.11.2026: 14:29-15:30 UTC), so open issues and duplicates are rechecked on any event.
function pick(agents, only, openIssues) {
  if (!only) return agents;
  return agents.filter((w) => w.path === only || openIssues.some((i) => (i.body || "").includes(marker(w.path))));
}

async function main({ github, context, core }) {
  const { owner, repo } = context.repo;
  const fs = require("fs");
  const all = await github.paginate(github.rest.actions.listRepoWorkflows, { owner, repo, per_page: 100 });
  const agents = all.filter((w) => isAgent(w) && fs.existsSync(w.path.replace(AGENT_FILE, ".md")));
  const only = context.payload.workflow_run && context.payload.workflow_run.path;
  const openIssues = await github.paginate(github.rest.issues.listForRepo, { owner, repo, state: "open", labels: LABEL, per_page: 100 });
  const todo = pick(agents, only, openIssues);
  const { data: closedIssues } = await github.rest.issues.listForRepo({ owner, repo, state: "closed", labels: LABEL, sort: "updated", direction: "desc", per_page: 100 });
  const done = [];
  const runsOf = lister(github, owner, repo);
  for (const workflow of todo) done.push(`${workflow.name}: ${await reconcile({ github, owner, repo, workflow, openIssues, closedIssues, core, runsOf })}`);
  const plain = pick(all.filter((w) => isPlain(w) && fs.existsSync(w.path)), only, openIssues);
  for (const workflow of plain) done.push(`${workflow.name}: ${await reconcilePlain({ github, owner, repo, workflow, openIssues, closedIssues, core, runsOf })}`);
  done.push(...(await retireLegacy({ github, owner, repo, core })));
  const ref = (context.payload.repository || {}).default_branch || "main";
  done.push(await dispatchDoctor({ github, owner, repo, core, ref }));
  const off = new Map(all.filter((w) => OFF.has(w.state)).map((w) => [fileOf(w), w.state]));
  if (!off.has(GATE)) done.push(...(await gateNewPull({ github, owner, repo, core, ref, runsOf })));
  done.push(...(await stalled({ github, owner, repo, core, ref, off, runsOf, table: scheduleTable(fs) })));
  await core.summary.addList(done.length ? done : ["nothing to do"]).write();
}

module.exports = { main, pick, reconcile, reconcilePlain, isAgent, isPlain, retireLegacy, dispatchDoctor, gateNewPull, stalled, scheduleTable, periodOf, isLegacy, streakOf, countedRuns, lister, failedSteps, agentFailed, noteUnfinished, firstAttempt, namedFailures, title, body, marker, IGNORED_STEPS };
