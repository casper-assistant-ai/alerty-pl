#!/usr/bin/env python3
"""Start again the agent runs that the model provider stopped, so their work does not wait for the next schedule.

    agent_retry.py [--repo OWNER/NAME] [--hours 12] [--watch MINUTES] [--dry-run] [--now ISO]

A gh-aw agent run whose model refused it (a 429 or 5xx, no answer in time), answered too slowly for the
run's time limit or cut its last answer lost its whole session; the next scheduled run of a queue agent
such as the issue-worker comes up to two hours later, a daily agent loses its day, and an agent started by
an event never runs again for that event (#146 waited from 19:21 to 21:25 UTC on 2026-11-25). This script
starts such a run again, when:

- the run's last attempt failed in the agent job, or that job passed and gh-aw said the session was
  unfinished (agent_failures.unfinished: Pi exits 0 after the model refused it for good), and the session
  shows that the model was the cause (`trouble`);
- the agent sent no output that a second attempt would repeat (a PR, an issue, a closing, a push,
  a dispatch; a comment or a label is harmless);
- attempts are left: three in all after a refusal (DELAY apart), two after a slow model, a cut answer or a
  session that just stopped (SLOW_DELAY: the same model at the same hour is as slow); it finished within
  `--hours`, and no newer run of that workflow for the same event and title is running or succeeded;
- its time has come: for the quota of a provider that names its reset (z.ai's 1308, in Beijing time,
  UTC+8; the agents' provider until 2026-12-13) one minute after it.

«Start again» is a re-run (`POST /actions/runs/{id}/rerun`: same event, same inputs, a new attempt). A
re-run keeps the workflow file of its own commit, so a scheduled or dispatched run whose lock file changed
on main since (the Model keeper switched the models, a fix landed) is dispatched anew instead.

At most one run is started per pass; the next due one waits STAGGER (5 minutes), so the waiting
sessions do not all start at once and meet the limit of requests per minute.

A run that its model ended in the last two hours also starts the Model keeper (agent-models.yml), once an
hour at most: it measures the models at once and asks for another order when the first one is down.

With `--watch N` it keeps looking for N minutes while a retry is due later, sleeping until the next
one (at most 10 minutes at a time), so a retry due 40 minutes later is still met by one job.
The pure functions are tested in tests/test_agent_retry.py; only fetch-like helpers talk to GitHub.
Python 3 stdlib only.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_failures import (
    ANSI,
    CANARY,
    STAMP,
    agent_failed,
    gh,
    handler_alone,
    model_error,
    note_unfinished,
    on_main,
    out_of_time,
    pi_session,
    unfinished,
)

WORKFLOWS = Path(".github/workflows")
MAX_ATTEMPTS = 3            # the first run and two retries
SLOW_ATTEMPTS = 2           # after a slow model, a cut answer or a session that just stopped: one retry
DELAY = dt.timedelta(minutes=10)
SLOW_DELAY = dt.timedelta(minutes=30)
AFTER_RESET = dt.timedelta(minutes=1)
UNKNOWN_RESET = dt.timedelta(minutes=30)
# one start at a time: after a quota reset every waiting run fell due in the same minute, and the
# burst of sessions met 429 [1302] «Rate limit reached for requests» (11-27 07:21 and 07:35 UTC)
STAGGER = dt.timedelta(minutes=5)
KEEPER = "agent-models.yml"                  # the Model keeper: measures the models and switches them
KEEPER_WINDOW = dt.timedelta(hours=2)        # a run that its model ended so recently starts it
KEEPER_REST = dt.timedelta(hours=1)          # when its own last run is this old
BEIJING = dt.timezone(dt.timedelta(hours=8))
NEEDS_INPUT = {"CI doctor"}   # a dispatch of it names the failed run to explain; only a re-run keeps that input
BUSY = {"queued", "in_progress", "waiting", "requested", "pending"}
# Safe outputs a second attempt may repeat without harm; any other one means the work went out.
HARMLESS = {"noop", "missing_tool", "missing_data", "report_incomplete", "add_comment", "add_labels"}
SAFE_TOOL = re.compile(r'"name"\s*:\s*"mcp__safeoutputs__(\w+)"')
RESET = re.compile(r"reset at (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")
CODE = re.compile(r"\[(1\d{3})\]")
TEXT_STATUS = re.compile(r"API Error: (?:Request rejected \()?(\d{3})")


def _time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def _iso(t):
    return t.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def api_error(log_text):
    """The model API error that ended a Claude Code session, or None (a Pi session: agent_failures.model_error).

    Returns {"status": 429, "code": "1308", "text": ..., "reset": datetime|None}. Only Claude Code's own
    records count (the final `result` with terminal_reason api_error, or an assistant message marked
    is_api_error_message): the session also quotes issues and logs that name these errors."""
    last = None
    for raw in (log_text or "").splitlines():
        line = ANSI.sub("", STAMP.sub("", raw.split("\t")[-1])).strip()
        if not line.startswith("{") or not ('"type":"result"' in line or "is_api_error_message" in line):
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        status, text = None, ""
        if rec.get("type") == "result":
            text = str(rec.get("result") or "")
            m = TEXT_STATUS.match(text)
            if rec.get("terminal_reason") == "api_error":
                status = rec.get("api_error_status") or (int(m.group(1)) if m else None)
            elif rec.get("is_error") and m:  # older Claude Code: no terminal_reason, the status is in the text
                status = int(m.group(1))
            else:
                last = None  # the session went on after an earlier API error
                continue
        elif rec.get("type") == "assistant" and rec.get("is_api_error_message"):
            status = rec.get("api_error_status")
            content = (rec.get("message") or {}).get("content") or []
            text = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
        else:
            continue
        if not isinstance(status, int) or not (status == 429 or status >= 500):
            last = None  # a later, different API error (401, 400...) is not a provider limit
            continue
        code = CODE.search(text)
        reset = RESET.search(text)
        last = {"status": status, "code": code.group(1) if code else None, "text": text[:200],
                "reset": dt.datetime.fromisoformat(reset.group(1)).replace(tzinfo=BEIJING) if reset else None}
    return last


def trouble(log_text, why=None):
    """What the model did to the session, or None when the model was not the cause:
    {"what": text, "attempts": in all, "delay": after the run's end, "reset": datetime or None}.

    `why` is agent_failures.unfinished() of the run: gh-aw's words for a session that ended without its
    final output. A session that stopped by itself with nothing said is tried once more; one that reported
    why it could not finish (report_incomplete) and was not slow is the process-doctor's."""
    err = api_error(log_text)
    if err:
        wait = {"delay": UNKNOWN_RESET if err["code"] == "1308" else DELAY, "reset": err["reset"] if err["code"] == "1308" else None}
        return {"what": f"API {err['status']}" + (f" [{err['code']}]" if err["code"] else ""), "attempts": MAX_ATTEMPTS, **wait}
    s = pi_session(log_text)
    if not s:
        return None
    slow = {"attempts": SLOW_ATTEMPTS, "delay": SLOW_DELAY, "reset": None}
    err = model_error(s)
    if err:
        return {"what": f"the model refused: {err['status'] or err['text'][:40]}", "attempts": MAX_ATTEMPTS, "delay": DELAY, "reset": None}
    if out_of_time(s):
        return {"what": "the model was too slow", **slow}
    if s["stop"] == "length":
        return {"what": "the model's last answer was cut", **slow}
    if why and s["settled"] and s["stop"] == "stop" and not s["said"]:
        return {"what": "the session stopped without a final output", **slow}
    return None


def sent_outputs(log_text):
    """Safe-output tools the agent called that a second attempt would repeat."""
    s = pi_session(log_text)
    called = s["outputs"] if s else SAFE_TOOL.findall(log_text or "")
    return sorted({m for m in called if m not in HARMLESS})


def due_at(run, what):
    """When the run may start again: after the quota's reset when the provider named it, else its delay after the end."""
    if what.get("reset"):
        return what["reset"] + AFTER_RESET
    return _time(run.get("updated_at") or run["created_at"]) + what["delay"]


def superseded(run, runs):
    """A newer run of the same workflow for the same event (schedule and dispatch count as one) and title
    makes the retry pointless: it is running, it succeeded, or it failed too and is the one to re-run
    (two re-runs of one queue agent would take the same issue)."""
    group = lambda r: "queue" if r.get("event") in ("schedule", "workflow_dispatch") else r.get("event")
    start = _time(run["created_at"])
    for r in runs:
        if r["id"] == run["id"] or not on_main(r) or _time(r["created_at"]) <= start:
            continue
        if group(r) != group(run) or r.get("display_title") != run.get("display_title"):
            continue
        if r.get("status") in BUSY or r.get("conclusion") in ("success", "failure", "timed_out"):
            return r
    return None


def candidates(runs, now, hours):
    """Failed runs worth a look, newest first: last attempt failed, attempts left, recent."""
    return [r for r in runs if r.get("status") == "completed" and r.get("conclusion") == "failure" and on_main(r)
            and (r.get("run_attempt") or 1) < MAX_ATTEMPTS
            and now - _time(r.get("updated_at") or r["created_at"]) <= dt.timedelta(hours=hours)]


def decide(run, runs, jobs, log_text, now):
    """("retry"|"wait"|"skip", reason, due) for one failed run."""
    why = unfinished(jobs)
    if not agent_failed(jobs) and not why:
        return "skip", "the agent job did not fail", None
    newer = superseded(run, runs)
    if newer:
        return "skip", f"run {newer['id']} came after it", None
    what = trouble(log_text, why)
    if not what:
        return "skip", "the model was not the cause", None
    if (run.get("run_attempt") or 1) >= what["attempts"]:
        return "skip", f"{what['what']}, attempt {run.get('run_attempt') or 1} of {what['attempts']}", None
    sent = sent_outputs(log_text)
    if sent:
        return "skip", f"outputs already sent: {', '.join(sent)}", None
    due = due_at(run, what)
    if due > now:
        return "wait", f"{what['what']}, retry at {_iso(due)}", due
    return "retry", what["what"], due


def agents(repo):
    """The gh-aw agent workflows: a .lock.yml whose .md source is in the checkout. Not the canary, whose runs toolchain.py reads."""
    out = []
    for w in gh(f"repos/{repo}/actions/workflows?per_page=100")["workflows"]:
        if w["path"].endswith(".lock.yml") and not w["path"].endswith(f"/{CANARY}") and Path(w["path"].replace(".lock.yml", ".md")).exists():
            out.append(w)
    return out


def job_log(repo, jobs, name):
    job = next((j for j in jobs if j.get("name") == name), None)
    if not job:
        return ""
    try:
        return gh(f"repos/{repo}/actions/jobs/{job['id']}/logs", raw=True)
    except RuntimeError as e:
        print(f"  log of job {job['id']} not read: {e}", file=sys.stderr)
        return ""


def agent_log(repo, jobs):
    """The agent job's log."""
    return job_log(repo, jobs, "agent")


def explain(repo, jobs):
    """Ask GitHub why the conclusion job failed alone, when it did (agent_failures.note_unfinished)."""
    job = handler_alone(jobs)
    if job:
        try:
            note_unfinished(jobs, gh(f"repos/{repo}/check-runs/{job['id']}/annotations"))
        except RuntimeError as e:
            print(f"  annotations of job {job['id']} not read: {e}", file=sys.stderr)


def outdated(repo, workflow, run):
    """Whether a scheduled or dispatched run should be dispatched anew: main has another lock file than the commit
    it ran on. The files are compared, not the dates: a commit's date says when it was made, and the repair made at
    11:32 UTC on 2026-12-16 reached main at 20:33, so a run of 19:49 was re-run with the old models. The new run
    has main's lock file, so it is re-run, not dispatched, when it fails in turn."""
    if run.get("event") not in ("schedule", "workflow_dispatch") or workflow["name"] in NEEDS_INPUT:
        return False
    try:
        own, main = (gh(f"repos/{repo}/contents/{workflow['path']}?ref={ref}")["sha"] for ref in (run["head_sha"], "main"))
    except RuntimeError as e:
        print(f"  {workflow['path']} of run {run['id']} and of main not compared: {e}", file=sys.stderr)
        return False
    return own != main


def dispatch(repo, workflow_id, post=None):
    return _post(["-X", "POST", f"repos/{repo}/actions/workflows/{workflow_id}/dispatches", "-f", "ref=main"], post)


def rerun(repo, run_id, post=None):
    return _post(["-X", "POST", f"repos/{repo}/actions/runs/{run_id}/rerun"], post)


def _post(args, post=None):
    out = (post or subprocess.run)(["gh", "api", *args], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:200])


def wake_keeper(repo, now, dry_run=False):
    """Start the Model keeper unless it ran within KEEPER_REST; the line for the report, or None."""
    try:
        runs = gh(f"repos/{repo}/actions/workflows/{KEEPER}/runs?per_page=1")["workflow_runs"]
        if runs and now - _time(runs[0]["created_at"]) < KEEPER_REST:
            return None
        if not dry_run:
            dispatch(repo, KEEPER)
        return f"the model failed a run: the Model keeper {'would start' if dry_run else 'started'} to measure the models"
    except RuntimeError as e:
        return f"the Model keeper did not start: {e}"


def scan(repo, now, hours, dry_run, seen, logs=None):
    """One pass over every agent; returns (lines, next due time or None). `logs` keeps the agent logs of
    runs that wait, so a watch does not download them again."""
    logs = {} if logs is None else logs
    lines, nxt, started, ailing = [], None, False, False
    for w in agents(repo):
        runs = gh(f"repos/{repo}/actions/workflows/{w['id']}/runs?per_page=30")["workflow_runs"]
        for r in candidates(runs, now, hours):
            key = (r["id"], r.get("run_attempt") or 1)
            if key in seen:
                continue
            jobs = gh(f"repos/{repo}/actions/runs/{r['id']}/attempts/{key[1]}/jobs?per_page=100")["jobs"]
            explain(repo, jobs)
            if key not in logs:
                logs[key] = agent_log(repo, jobs) if agent_failed(jobs) or unfinished(jobs) else ""
            ailing = ailing or (now - _time(r.get("updated_at") or r["created_at"]) <= KEEPER_WINDOW
                                and trouble(logs[key], unfinished(jobs)) is not None)
            verdict, reason, due = decide(r, runs, jobs, logs[key], now)
            label = f"{w['name']} run {r['id']} attempt {key[1]} ({r.get('event')})"
            if verdict == "skip":
                seen.add(key)
                logs.pop(key, None)
                continue
            if verdict == "wait":
                lines.append(f"{label}: {reason}")
                nxt = due if nxt is None or due < nxt else nxt
                continue
            if started:  # STAGGER: the next one waits for the next pass
                due = now + STAGGER
                lines.append(f"{label}: {reason}, waits {int(STAGGER.total_seconds() // 60)} minutes after the last re-run")
                nxt = due if nxt is None or due < nxt else nxt
                continue
            started = True
            seen.add(key)
            logs.pop(key, None)
            if dry_run:
                lines.append(f"{label}: {reason}, would re-run")
                continue
            try:
                if outdated(repo, w, r):
                    dispatch(repo, w["id"])
                    lines.append(f"{label}: {reason}, a new run started on main: its workflow changed since")
                else:
                    rerun(repo, r["id"])
                    lines.append(f"{label}: {reason}, re-run started ({r['html_url']})")
            except RuntimeError as e:
                lines.append(f"{label}: {reason}, re-run refused: {e}")
    if ailing and (line := wake_keeper(repo, now, dry_run)):
        lines.append(line)
    return lines, nxt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "casper-assistant-ai/alerty-pl"))
    ap.add_argument("--hours", type=float, default=12)
    ap.add_argument("--watch", type=float, default=0, help="minutes to keep waiting for retries due later")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", help="ISO time instead of the clock (tests, dry runs)")
    a = ap.parse_args(argv)
    clock = (lambda: _time(a.now)) if a.now else (lambda: dt.datetime.now(dt.UTC))
    stop = clock() + dt.timedelta(minutes=a.watch)
    seen, logs, report = set(), {}, []
    while True:
        now = clock()
        lines, nxt = scan(a.repo, now, a.hours, a.dry_run, seen, logs)
        report += [f"{_iso(now)} {l}" for l in lines]
        for l in lines:
            print(l)
        if nxt is None or nxt > stop or a.now:
            break
        time.sleep(max(30, min(600, (nxt - clock()).total_seconds() + 5)))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("## Agent retry\n\n" + ("\n".join(f"- {l}" for l in report) or "- nothing to retry") + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
