#!/usr/bin/env python3
"""Failures of the alerty-pl agent workflows, gathered for the process-doctor agent.

    agent_failures.py [--days 7] [--repo OWNER/NAME] [--patterns process/failure-patterns.md]
                      [--out FILE.json] [--md FILE.md]

Reads, through the `gh` CLI (GH_TOKEN): every gh-aw agent workflow (a .lock.yml with its .md
source), its completed runs of the last N days and the runs being re-run (counted by their failed first
attempt), the failed steps of each failed run (gh-aw's
step-summary parser crash after the agent's work is left out, as in scripts/agent_health.cjs, and
so is the conclusion job's mirror of it; a CLI step that ran to the step limit is a timeout), and
the error lines of the failed job's log, without its escape sequences (of a job that died before its
CLI step, the error lines its steps printed). A request GitHub refused for a moment (an HTTP 5xx, a
secondary rate limit, a timeout) is asked again; a listing that is still refused is left out and named
under the report's title, so one refusal never ends the report. Each failed run gets one
signature (provider overload, timeout, turn limit, network, permission, safe outputs, auth, engine
crash, unknown).
A signature that failed at least RECUR_RUNS runs on RECUR_DAYS days is recurring: the doctor
turns it into a rule. It also lists the open agent-tooling issues (label `agentic-workflows`)
and whether the doctor already commented on them, and each workflow's timeout against its
longest agent job.

The pure functions (classify, signal_lines, summarize, markdown, ...) are tested in
tests/test_agent_failures.py; only fetch() talks to GitHub. Python 3 stdlib only.
"""
import argparse
import datetime as dt
import json
import os
import re
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORKFLOWS = Path(".github/workflows")
# gh-aw v1.2.2's step-summary parser throws on long sessions after the agent finished (agent_health.cjs)
IGNORED_STEPS = {"Parse agent logs for step summary"}
CLI_STEP = "Execute Claude Code CLI"      # the agent job's step that carries the workflow's timeout-minutes
HANDLER_STEP = "Handle agent failure"     # the conclusion job's copy of the agent job's result
STEP_LIMIT = 0.95                         # of timeout-minutes: a failed CLI step that ran this long stopped at its limit
NEUTRAL = {"cancelled", "skipped", "action_required", "neutral", "stale"}
BAD = {"failure", "timed_out", "cancelled"}
RECUR_RUNS, RECUR_DAYS = 3, 2
LOG_RUNS = 6        # failed runs per workflow whose log is read; older ones are `unread`
LOG_LINES = 20      # error lines kept per run
PRE_LINES = 5       # error lines of the steps before the CLI, kept per run that died there
DOCTOR = re.compile(r"process[ -]doctor", re.I)

# Order matters: the first match names the run. They are matched against signal_lines() only:
# a whole gh-aw job log names every error type in its own config ("rate_limit_error" and so on).
SIGNATURES = [
    ("timeout", r"timed out after|has exceeded the maximum execution time|\(timed_out\)|\(timeout\)|\(cancelled\)"),
    # The quota does not put its code after the colon: «API Error: Request rejected (429) · [1308][Usage limit
    # reached for 5 hour. Your limit will reset at …]» (and [1302] «Rate limit reached for requests») read
    # `engine-crash` in 20 runs of the seven days to 2026-11-27. A 429, a 529 or a 5xx among the first 40
    # characters of the API line ([^[]{0,40}: anything but the bracket of a code or a request id) names it.
    ("provider-overload", r"API Error: [^[]{0,40}\b(429|529|5\d\d)\b|overloaded|\[1305\]|(usage|rate) limit reached|too many requests"),
    ("turn-limit", r"error_max_turns|max(imum)?[ _-]turns"),
    ("network", r"firewall|blocked (by|domain)|ENOTFOUND|ECONNREFUSED|ECONNRESET|ETIMEDOUT|EAI_AGAIN|socket hang up"),
    ("auth", r"API Error: 401|invalid[ _]api[ _]key|authentication_error|bad credentials"),
    ("permission", r"resource not accessible by integration|refusing to allow|permission denied|API Error: 403"),
    ("safe-outputs", r"safe[ _-]?outputs?\b"),
    ("engine-crash", r"exited with code|process completed with exit code|engine driver crashed|segmentation fault"),
]
# the names a failed run can be signed with in the report: the signatures above, and the two the
# report gives a run whose log named nothing (`unknown`) or could not be read (`unread`)
SIGNABLE = {name for name, _ in SIGNATURES} | {"unknown", "unread"}
STAMP = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ")
# Every terminal escape sequence a job log can hold (CSI, OSC, the other ESC sequences) and the control
# characters that remain in a line after splitlines() (NUL, backspace, bell, DEL...); tabs stay.
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[ -/]*[0-~])|[\x00-\x08\x0b-\x1f\x7f]")
API_ERROR = re.compile(r"API Error: [^\"\\]{0,160}")
JSON_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")   # a JSON line keeps the quota line's middle dot as an escape
REQUEST_ID = re.compile(r"\[\d{14}[0-9a-f]{8,}\]")
PARSER_CRASH = re.compile(r"Maximum call stack size exceeded")
# What a step before the CLI prints when it fails: gh's own error lines (`gh: HTTP 502: Bad Gateway (…)`),
# a tool's `Error:` or `error:`, a Python exception (`RuntimeError: gh api …`, how this script itself ended the
# step «Gather the agents' failures» of the process-doctor on 2026-11-30), and GitHub's secondary rate limit,
# which gh words as `gh: API error (HTTP 403): You have exceeded a secondary rate limit`. Matched at the start of
# a line, so the chatter of an agent session never counts. Two more since the issue-worker's run 47656656621
# (2026-12-06) showed its exit line alone: the last line of a traceback whose exception is qualified by its module
# (`urllib.error.URLError:`, `json.decoder.JSONDecodeError:`), and the line a script prints with its own name when
# GitHub refused its request, as `scripts/retro.py` does (`retro: GitHub API 502 (Bad Gateway) on GET …`, the
# `ApiError` main() exits with).
PRE_STEP = re.compile(r"^(?:gh: )?(?:HTTP [45]\d\d|[\w.]*[Ee]rror:)|^[a-z][\w-]*: GitHub API|secondary rate limit")
# A request to ask again: what gh says of an HTTP 5xx or 429, a secondary rate limit, a timeout or a connection
# that did not establish. A 404 or a 401 is an answer. RETRIES are the seconds between the tries, the wait gh
# names (`retry after 60s`, `Retry-After: 60`) instead, at most RETRY_MAX.
MOMENTARY = re.compile(r"HTTP (?:5\d\d|429)|secondary rate limit|timeout|timed out|error connecting", re.I)
RETRY_AFTER = re.compile(r"retry[- ]after\D{0,3}(\d+)", re.I)
RETRIES = (5, 15, 30)
RETRY_MAX = 60


def _char(match):
    """The character of a JSON line's \\uXXXX escape, for the API Error search only. A control character and
    the half of a surrogate pair (an emoji is written as two) stay escapes: the API_ERROR match stops before
    them as before any backslash, and nothing that UTF-8 cannot hold reaches the report."""
    code = int(match.group(1), 16)
    if code < 0x20 or 0x7F <= code <= 0x9F or 0xD800 <= code <= 0xDFFF:
        return match.group(0)
    return chr(code)


def classify(steps, signals=()):
    """One signature for a failed run from its failed steps and its signal lines."""
    text = "\n".join(list(steps) + list(signals))
    for name, rx in SIGNATURES:
        if re.search(rx, text, re.I):
            return name
    return "unknown"


def signal_lines(log_text, limit=LOG_LINES, pre_step=False):
    """What a failed job log says about the failure: the runner's ##[error] lines (the parser crash
    left out), the model API errors (request ids folded, so repeats count once) and Claude's final
    result record. Everything else in a gh-aw log is configuration and tool chatter.

    A job that died before its CLI step (`pre_step`, see before_cli) has no API error and no result
    record: its log ended in «Process completed with exit code 1» and nothing else named the cause
    (pr-fixer 46264925418 and pr-reviewer 46266031199 on 2026-11-29: the `gh` call of their first step
    was refused with an HTTP 5xx). So the last PRE_LINES lines its steps printed that name an error
    (PRE_STEP) are kept before that exit line."""
    out, pre = [], []
    def add(line, to=out):
        line = line.strip()[:300]
        if line and line not in to:
            to.append(line)
    for raw in (log_text or "").splitlines():
        line = ANSI.sub("", STAMP.sub("", raw))
        if "##[error]" in line:
            if not PARSER_CRASH.search(line):
                add(line.split("##[error]", 1)[1])
            continue
        if pre_step and PRE_STEP.search(line.strip()):
            add(line, pre)
            continue
        # The escapes are decoded for the API Error search only: the quota line's «·» would end the match
        # before the code and the reset time (Beijing time, UTC+8). The result record is parsed undecoded:
        # strict JSON refuses a decoded control character, and a decoded surrogate pair (an emoji) is two
        # lone surrogates, which the report cannot be written with.
        for m in API_ERROR.findall(JSON_ESCAPE.sub(_char, line)):
            add(REQUEST_ID.sub("[…]", m))
        if line.lstrip().startswith("{") and '"type":"result"' in line:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("is_error") or r.get("subtype") not in (None, "success"):
                add(f"result: subtype={r.get('subtype')} is_error={r.get('is_error')} turns={r.get('num_turns')} "
                    f"terminal_reason={r.get('terminal_reason')} {str(r.get('result') or '')[:160]}")
    if pre:
        exit_line = next((i for i, l in enumerate(out) if l.startswith("Process completed with exit code")), len(out))
        out[exit_line:exit_line] = pre[-PRE_LINES:]
    return out[-limit:]


def before_cli(job):
    """Whether a failed job died before its CLI step ran: none of its failed steps is that step (a
    step ahead of it failed, or the job failed with no failed step), so the agent left nothing in the
    log and the lines of the steps before it are the only evidence."""
    return not any(s.get("name") == CLI_STEP for s in job.get("steps") or [] if s.get("conclusion") in BAD)


def _time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def counting(steps):
    """The failed steps that are not the ignored parser crash."""
    return [s for s in steps or [] if s.get("conclusion") in BAD and s["name"] not in IGNORED_STEPS]


def agent_failed(jobs):
    """Whether the agent job failed by itself: False when it is there and none of its failed steps counts
    (it succeeded, or only the ignored parser step failed)."""
    for job in jobs or []:
        if job.get("name") == "agent":
            bad = [s for s in job.get("steps") or [] if s.get("conclusion") in BAD]
            return job.get("conclusion") in BAD and not (bad and not counting(bad))
    return True


def at_step_limit(step, timeout):
    """A CLI step that failed after running at least 95% of the workflow's timeout-minutes stopped at the step
    limit: GitHub gives it conclusion `failure`, not `timed_out`, and the job runs on (site-fixer 45248741714:
    25m12s of 25)."""
    if not step.get("started_at") or not step.get("completed_at"):
        return False
    return (_time(step["completed_at"]) - _time(step["started_at"])).total_seconds() >= STEP_LIMIT * timeout * 60


def failed_steps(jobs, timeout=None):
    """Failed steps that count, as "job / step" strings; a failed job with no failed step counts as itself.
    The conclusion job's "Handle agent failure" fails whenever the agent job does: it is left out when the
    agent job failed only in the ignored parser step. A failed CLI step that ran to the step limit is
    named a timeout."""
    jobs = jobs or []
    real = agent_failed(jobs)
    out = []
    for job in jobs:
        if job.get("conclusion") not in BAD:
            continue
        bad = [s for s in job.get("steps") or [] if s.get("conclusion") in BAD]
        if not bad:
            out.append(f"{job['name']} ({job['conclusion']})")
        for s in counting(bad):
            if s["name"] == HANDLER_STEP and not real:
                continue
            tail = "" if s["conclusion"] == "failure" else f" ({s['conclusion']})"
            if timeout and s["conclusion"] == "failure" and s["name"] == CLI_STEP and at_step_limit(s, timeout):
                tail = " (timeout)"
            out.append(f"{job['name']} / {s['name']}{tail}")
    return out


def first_attempt(run, jobs):
    """A run that is being re-run (agent-retry.yml starts its second attempt), as its first attempt: GitHub
    lists the run as in progress with no conclusion, and the first attempt's jobs are
    `.../runs/<id>/attempts/1/jobs`. It counts as completed, failed when one of that attempt's jobs failed
    (issue-worker 45684338261 and 45690181810 on 2026-11-25: in progress on attempt 2 since 20:07 UTC, so the
    report of 20:08 saw neither, and agent-health closed issue 158 as recovered by a good run of 17:35)."""
    failed = any(j.get("conclusion") in BAD for j in jobs or [])
    return dict(run, status="completed", conclusion="failure" if failed else "success", run_attempt=1, jobs=jobs,
                rerun=True)


def minutes(a, b):
    if not a or not b:
        return None
    return round((_time(b) - _time(a)).total_seconds() / 60)


def timeout_of(md_text):
    """timeout-minutes of a gh-aw workflow source (gh-aw's default is 20)."""
    m = re.search(r"^timeout-minutes:\s*(\d+)", md_text or "", re.M)
    return int(m.group(1)) if m else 20


def known_patterns(text):
    """Signatures named in the first column of the table in process/failure-patterns.md.

    The process-doctor rows a signature bare (`timeout`) or with its scope in the same cell
    (`timeout (near the limit)`, `provider-overload (429 [1308], …)`): the leading word of the cell,
    before a space or a `(`, is the signature, and it counts when it is a name the report signs
    with. The header row and a cell about something else (`metadata (a title and a body the
    diff does not carry)`: a PR the reviewer rejected, not a failed run) give nothing."""
    out = set()
    for line in (text or "").splitlines():
        cells = [c.strip(" `") for c in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or not cells:
            continue
        word = re.split(r"[ (]", cells[0], maxsplit=1)[0].strip(" `")
        if word in SIGNABLE:
            out.add(word)
    return out


def summarize(workflows, issues, patterns, now, days, not_read=()):
    """Pure: the report from workflows [{name, file, timeout, runs:[{..., jobs, steps, log}]}] and issues;
    `not_read` are the notes of the listings GitHub did not answer («the runs of Site fixer, HTTP 504»)."""
    agents, failures, sigs = [], [], {}
    for wf in workflows:
        ok = bad = 0
        mins = []
        for r in wf["runs"]:
            if r.get("status") != "completed" or r.get("conclusion") in NEUTRAL:
                continue
            agent = next((j for j in r.get("jobs") or [] if j.get("name") == "agent"), None)
            m = minutes(agent.get("started_at"), agent.get("completed_at")) if agent else None
            if m is not None:
                mins.append(m)
            steps = failed_steps(r.get("jobs"), wf["timeout"]) if r.get("conclusion") != "success" else []
            if not steps:
                ok += 1
                continue
            bad += 1
            signals = r.get("signals")
            sig = classify(steps, signals or [])
            if sig == "unknown" and signals is None:
                sig = "unread"
            day = (r.get("created_at") or "")[:10]
            failures.append({"workflow": wf["name"], "file": wf["file"], "run": r["id"], "url": r.get("html_url"),
                             "created_at": r.get("created_at"), "event": r.get("event"), "agent_minutes": m,
                             "steps": steps, "signature": sig, "errors": signals or [],
                             "rerun": bool(r.get("rerun"))})
            s = sigs.setdefault(sig, {"signature": sig, "runs": 0, "days": set(), "workflows": set()})
            s["runs"] += 1
            s["days"].add(day)
            s["workflows"].add(wf["name"])
        longest = max(mins) if mins else None
        agents.append({"workflow": wf["name"], "file": wf["file"], "ok": ok, "failed": bad,
                       "fail_rate": round(bad / (ok + bad), 2) if ok + bad else 0.0,
                       "median_minutes": statistics.median(mins) if mins else None,
                       "longest_minutes": longest, "timeout_minutes": wf["timeout"],
                       "near_timeout": longest is not None and longest >= 0.85 * wf["timeout"]})
    signatures = []
    for s in sorted(sigs.values(), key=lambda x: -x["runs"]):
        signatures.append({"signature": s["signature"], "runs": s["runs"], "days": len(s["days"]),
                           "workflows": sorted(s["workflows"]), "known": s["signature"] in patterns,
                           "recurring": s["signature"] != "unread" and s["runs"] >= RECUR_RUNS and len(s["days"]) >= RECUR_DAYS})
    failures.sort(key=lambda f: f["created_at"] or "", reverse=True)
    open_issues = [{"number": i["number"], "title": i["title"], "labels": i.get("labels") or [],
                    "updated_at": i.get("updated_at"), "doctor_commented": bool(i.get("doctor_commented"))}
                   for i in issues]
    return {"generated_at": now, "days": days, "agents": agents, "signatures": signatures,
            "failures": failures, "open_issues": open_issues, "not_read": list(not_read)}


def markdown(rep):
    L = [f"# Agent failures, last {rep['days']} days (to {rep['generated_at'][:16].replace('T', ' ')} UTC)", ""]
    L += [f"(not read: {note})" for note in rep.get("not_read") or []]
    L += ["## Agents", "",
         "| Agent | OK | Failed | Fail rate | Median agent min | Longest | Timeout | Near timeout |",
         "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for a in sorted(rep["agents"], key=lambda a: (-a["failed"], a["workflow"])):
        L.append(f"| {a['workflow']} | {a['ok']} | {a['failed']} | {int(a['fail_rate'] * 100)}% | "
                 f"{a['median_minutes'] if a['median_minutes'] is not None else '-'} | "
                 f"{a['longest_minutes'] if a['longest_minutes'] is not None else '-'} | {a['timeout_minutes']} | "
                 f"{'**yes**' if a['near_timeout'] else 'no'} |")
    L += ["", "## Signatures", ""]
    if not rep["signatures"]:
        L.append("No failed runs.")
    else:
        L += ["| Signature | Failed runs | Days | Agents | In failure-patterns.md | Recurring |",
              "| --- | --- | --- | --- | --- | --- |"]
        for s in rep["signatures"]:
            L.append(f"| {s['signature']} | {s['runs']} | {s['days']} | {', '.join(s['workflows'])} | "
                     f"{'yes' if s['known'] else 'no'} | {'**yes: needs a rule**' if s['recurring'] else 'no'} |")
    L += ["", "## Open agent-tooling issues", ""]
    L += [f"- #{i['number']} {i['title']} (labels: {', '.join(i['labels'])}; "
          f"process-doctor commented: {'yes' if i['doctor_commented'] else 'no'})" for i in rep["open_issues"]] or ["None."]
    L += ["", "## Failed runs, newest first", ""]
    for f in rep["failures"][:40]:
        L.append(f"### {f['workflow']}: run {f['run']}, {(f['created_at'] or '')[:16].replace('T', ' ')} UTC, "
                 f"{f['event']}, agent {f['agent_minutes'] if f['agent_minutes'] is not None else '?'} min, `{f['signature']}`"
                 f"{', the first attempt of a re-run that was under way' if f.get('rerun') else ''}")
        L.append(f"{f['url']}  ")
        L.append("Failed steps: " + "; ".join(f["steps"]))
        if f["errors"]:
            L += ["", "```text", *f["errors"], "```"]
        L.append("")
    return "\n".join(L) + "\n"


# ---- GitHub through the gh CLI ----

# Job logs hold terminal escape sequences, and newer gh (the runners') refuses to print them without
# this flag; older gh (2.45) has no such flag and prints them anyway.
ESCAPES = "--allow-escape-sequences"


def gh(path, raw=False, run=subprocess.run):
    cmd = ["gh", "api", "-H", "Accept: application/vnd.github+json", path]
    out = run(cmd + ([ESCAPES] if raw else []), capture_output=True, text=True, timeout=120)
    if raw and out.returncode != 0 and "unknown flag" in out.stderr:
        out = run(cmd, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(f"gh api {path}: {out.stderr.strip()[:200]}")
    return out.stdout if raw else json.loads(out.stdout)


def momentary(err):
    """Whether a refused request is worth asking again: an HTTP 5xx or 429, a secondary rate limit, a timeout
    (gh's own, or the 120 s this script gives a call). Anything else is an answer and raises as `gh` did."""
    return isinstance(err, subprocess.TimeoutExpired) or bool(MOMENTARY.search(str(err)))


def retry_after(err):
    """The seconds gh says to wait before the next try, at most RETRY_MAX; None when gh names none."""
    m = RETRY_AFTER.search(str(err))
    return min(int(m.group(1)), RETRY_MAX) if m else None


def cause(err):
    """Why a request failed, in a few words for the report's note: the rate limit, the HTTP status, the timeout,
    else the start of gh's line."""
    text = str(err)
    if "secondary rate limit" in text.lower():
        return "secondary rate limit"
    m = re.search(r"HTTP [45]\d\d", text)
    if m:
        return m.group(0)
    if momentary(err):
        return "timeout"
    return text[:80]


def retrying(get, sleep=time.sleep):
    """`get` (gh, or a stand-in in the tests) with a request that GitHub refused for a moment asked again,
    RETRIES apart and the wait gh names instead; after three more tries, or on any other error, it raises
    as `get` did. The step «Gather the agents' failures» of the process-doctor died four times from
    2026-11-30 to 2026-12-03 (46418880313, 46462965843, 47163563867, 47190848744; ledger
    `process/failure-patterns.md`): one refused call among about 700 raised from gh() and the script
    exited before writing anything."""
    def again(path, raw=False):
        tries = 0
        while True:
            try:
                return get(path, raw=raw)
            except (RuntimeError, subprocess.TimeoutExpired) as e:
                if tries >= len(RETRIES) or not momentary(e):
                    raise
                sleep(retry_after(e) or RETRIES[tries])
                tries += 1
    return again


def fetch(repo, days, now, get=None, sleep=time.sleep):
    """Every gh-aw workflow with its runs of the last N days and their jobs, and the open agent-tooling
    issues; third, the notes of what GitHub did not answer, for lines under the report's title. `get` is
    `gh`, or a stand-in in the tests; `sleep` waits between the tries of a refused request.

    A listing that is still refused after its tries is left out (its workflow, run or issue) and named, so
    the doctor works with the rest. Only the list of workflows itself still ends the run when GitHub does
    not answer it: with no workflow there is no report, and one that said «No failed runs» because nothing
    was read would be the worse answer."""
    get = retrying(get or gh, sleep)
    since = (dt.datetime.fromisoformat(now.replace("Z", "+00:00")) - dt.timedelta(days=days)).strftime("%Y-%m-%d")
    notes = []

    def listing(what, path):
        """The answer, or None when GitHub refused it: the report then says `not read: <what>, <cause>`."""
        try:
            return get(path)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            notes.append(f"{what}, {cause(e)}")
            return None

    workflows = []
    for w in get(f"repos/{repo}/actions/workflows?per_page=100")["workflows"]:
        src = Path(w["path"].replace(".lock.yml", ".md"))
        if w["path"].endswith(".lock.yml") and src.exists():
            workflows.append({"id": w["id"], "name": w["name"], "file": src.name, "timeout": timeout_of(src.read_text())})
    pool = ThreadPoolExecutor(8)
    # Completed runs, and the ones still going: a run that is being re-run is in progress (or queued) on its
    # second attempt, and its failed first attempt is in neither list; it counts by that attempt.
    statuses = ("completed", "in_progress", "queued")
    named = {"completed": "the runs of", "in_progress": "the running runs of", "queued": "the queued runs of"}
    pages = list(pool.map(lambda t: listing(f"{named[t[1]]} {t[0]['name']}",
                                            f"repos/{repo}/actions/workflows/{t[0]['id']}/runs?status={t[1]}"
                                            f"&per_page=100&created=%3E%3D{since}"),
                          [(w, s) for w in workflows for s in statuses]))
    kept, again = [], []
    for w, (done, *going) in zip(workflows, [pages[i:i + len(statuses)] for i in range(0, len(pages), len(statuses))],
                                 strict=True):
        if done is None:
            continue      # a workflow whose completed runs were not read is left out: its failures cannot be counted
        w["runs"] = [r for r in done["workflow_runs"] if r.get("conclusion") not in NEUTRAL]
        kept.append(w)
        again += [(w, r) for runs in going if runs for r in runs["workflow_runs"] if (r.get("run_attempt") or 1) > 1]
    workflows = kept
    every = [r for w in workflows for r in w["runs"]]
    jobs = pool.map(lambda r: listing(f"the jobs of run {r['id']}",
                                      f"repos/{repo}/actions/runs/{r['id']}/attempts/{r.get('run_attempt') or 1}/jobs?per_page=100"), every)
    first = pool.map(lambda ar: listing(f"the first attempt of run {ar[1]['id']}",
                                        f"repos/{repo}/actions/runs/{ar[1]['id']}/attempts/1/jobs?per_page=100"), again)
    for r, j in zip(every, jobs, strict=True):
        if j is not None:
            r["jobs"] = j["jobs"]
    for (w, r), j in zip(again, first, strict=True):
        if j is not None:
            w["runs"].append(first_attempt(r, j["jobs"]))
    for w in workflows:
        # a run whose jobs were not read is left out: with no job it would count as a success
        w["runs"] = [r for r in w["runs"] if "jobs" in r]
    to_read = []
    for w in workflows:
        failed = [r for r in w["runs"] if r.get("conclusion") != "success" and failed_steps(r["jobs"], w["timeout"])]
        for r in failed[:LOG_RUNS]:
            job = next((j for j in r["jobs"] if j.get("conclusion") in BAD and j["name"] == "agent"), None) \
                or next((j for j in r["jobs"] if j.get("conclusion") in BAD), None)
            if job:
                to_read.append((r, job))

    def read(item):
        r, job = item
        try:
            log = get(f"repos/{repo}/actions/jobs/{job['id']}/logs", raw=True)
            return signal_lines(log, pre_step=before_cli(job))
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            return [f"(log not read: {e})"]
    for (r, _), sig in zip(to_read, pool.map(read, to_read), strict=True):
        r["signals"] = sig

    issues = listing("the open agent-tooling issues", f"repos/{repo}/issues?state=open&labels=agentic-workflows&per_page=100") or []
    issues = [i for i in issues if not i.get("pull_request")]
    comments = pool.map(lambda i: listing(f"the comments of #{i['number']}", f"repos/{repo}/issues/{i['number']}/comments?per_page=100")
                        if i.get("comments") else [], issues)
    out = [{"number": i["number"], "title": i["title"], "updated_at": i.get("updated_at"),
            "labels": [l["name"] for l in i.get("labels") or []],
            "doctor_commented": any(DOCTOR.search(c.get("body") or "") for c in cs)}
           for i, cs in zip(issues, comments, strict=True) if cs is not None]    # an issue whose comments were not read is left out
    pool.shutdown()
    return workflows, out, sorted(notes)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "casper-assistant-ai/alerty-pl"))
    p.add_argument("--patterns", default="process/failure-patterns.md")
    p.add_argument("--out")
    p.add_argument("--md")
    a = p.parse_args(argv)
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    pat = Path(a.patterns)
    workflows, issues, not_read = fetch(a.repo, a.days, now)
    rep = summarize(workflows, issues, known_patterns(pat.read_text() if pat.exists() else ""), now, a.days, not_read)
    if a.out:
        Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    md = markdown(rep)
    if a.md:
        Path(a.md).write_text(md)
    else:
        sys.stdout.write(md)


if __name__ == "__main__":
    main()
