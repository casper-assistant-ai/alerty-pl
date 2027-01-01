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
CLI step, the error lines its steps printed). A run whose agent job passed but whose session ended
without finishing its task (`unfinished`: gh-aw says so in the conclusion job) is a failed run too: Pi
exits 0 after the model refused it for good or cut its answer, so from 2026-12-13 to 16 fifteen such
runs passed for good ones. A request GitHub refused for a moment (an HTTP 5xx, a
secondary rate limit, a timeout) is asked again; a listing that is still refused is left out and named
under the report's title, so one refusal never ends the report. Each failed run gets one
signature (slow model, provider overload, timeout, turn limit, network, permission, cut answer,
unfinished, safe outputs, auth, engine crash, unknown).
A signature that failed at least RECUR_RUNS runs on RECUR_DAYS days is recurring: the doctor
turns it into a rule. The model's own (MODEL) never are: the Model keeper and Agent retry deal with them, and
«needs a rule» beside them made the doctor raise time limits for a slow model (#471, #480). The report also lists
the open agent-tooling issues (label `agentic-workflows`)
and whether the doctor already commented on them, and each workflow's timeout against its
longest agent job that the model did not end. The plain workflows (no agent: Update shelters, Site check, the maintainer and the
like) whose runs on main failed are listed apart, with what their failed job printed last: «Update
shelters» failed every day from 2026-11-29 to 12-13 and no report showed it.

The pure functions (classify, signal_lines, summarize, markdown, ...) are tested in
tests/test_agent_failures.py; only fetch() talks to GitHub. Python 3 stdlib only.
"""
import argparse
import datetime as dt
import hashlib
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
# the agent job's step that carries the workflow's timeout-minutes: gh-aw names it after the engine
# («Execute Claude Code CLI» until 2026-12-13, «Execute Pi CLI» since)
CLI_STEP = re.compile(r"^Execute .+ CLI$")
HANDLER_STEP = "Handle agent failure"     # the conclusion job's copy of the agent job's result
STEP_LIMIT = 0.95                         # of timeout-minutes: a failed CLI step that ran this long stopped at its limit
NEUTRAL = {"cancelled", "skipped", "action_required", "neutral", "stale"}
BAD = {"failure", "timed_out", "cancelled"}
RECUR_RUNS, RECUR_DAYS = 3, 2
MODEL = ("slow-model", "provider-overload", "cut-answer")     # signatures of the model, not of an agent
LOG_RUNS = 6        # failed runs per workflow whose log is read; older ones are `unread`
LOG_LINES = 20      # error lines kept per run
PRE_LINES = 5       # error lines of the steps before the CLI, kept per run that died there
PLAIN_RUNS = 2      # failed runs of a plain workflow whose log is read
TAIL_LINES = 12     # the last lines its failed job printed
DOCTOR = re.compile(r"process[ -]doctor", re.I)
ROW_LIMIT = 700     # characters of a ledger row; the process-doctor's prompt says 600
# The workflow maintainer ends a workflow-change patch with a hidden comment on its issue
# (<!-- workflow-maintainer: issue=N body=<digest of the body> result=applied|refused|review -->,
# `handled()` of scripts/workflow_change.py): result other than `review` means the patch is ended
# and the issue's line in this report reads "not applied by the maintainer".
MAINTAINER = "github-actions[bot]"
MARK = "<!-- workflow-maintainer:"
# The canary of the Toolchain keeper is no agent of the team: it runs once in weeks, and toolchain.py reads its runs. An issue
# about a bad hour of the model on main would stay open until the next release of gh-aw.
CANARY = "agent-canary.lock.yml"

# Order matters: the first match names the run. They are matched against signal_lines() only:
# a whole gh-aw job log names every error type in its own config ("rate_limit_error" and so on).
SIGNATURES = [
    # the step ended at its limit while the session waited for the model (pi_lines): a bigger limit is no cure
    ("slow-model", r"pi: slow model"),
    ("timeout", r"timed out after|has exceeded the maximum execution time|\(timed_out\)|\(timeout\)|\(cancelled\)"),
    # The quota does not put its code after the colon: «API Error: Request rejected (429) · [1308][Usage limit
    # reached for 5 hour. Your limit will reset at …]» (and [1302] «Rate limit reached for requests») read
    # `engine-crash` in 20 runs of the seven days to 2026-11-27. A 429, a 529 or a 5xx among the first 40
    # characters of the API line ([^[]{0,40}: anything but the bracket of a code or a request id) names it.
    ("provider-overload", r"API Error: [^[]{0,40}\b(429|529|5\d\d)\b|overloaded|\[1305\]|(usage|rate) limit reached|too many requests"
                          r"|pi: ended on the error «[^»]{0,40}(\b5\d\d\b|timed out|aborted|connection error|fetch failed|terminated)"),
    ("turn-limit", r"error_max_turns|max(imum)?[ _-]turns"),
    ("network", r"firewall|blocked (by|domain)|ENOTFOUND|ECONNREFUSED|ECONNRESET|ETIMEDOUT|EAI_AGAIN|socket hang up"),
    ("auth", r"API Error: 401|invalid[ _]api[ _]key|authentication_error|bad credentials"),
    ("permission", r"resource not accessible by integration|refusing to allow|permission denied|API Error: 403"),
    ("cut-answer", r"pi: the last answer was cut"),
    ("unfinished", r"report_incomplete|missing_terminal_safe_output"),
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
# Pi's words for a request that got no answer (an answer with a status starts with it: `429 {"status":429,…}`)
NO_ANSWER = re.compile(r"timed? ?out|aborted|connection error|fetch failed|ECONN|ENOTFOUND|EAI_AGAIN|socket hang up|terminated", re.I)
# The records of a Pi session in the agent job's log (`pi --mode json`); gh-aw prints other JSON lines too.
PI_RECORD = re.compile(r'\{"type":"(?:agent_start|turn_start|message_end|tool_execution_start|tool_execution_end|auto_retry_start|agent_settled)"')
# A safe output Pi sent: its own tool, a call inside a codemode script, or the `safeoutputs` command of bash.
SAFE_CALL = re.compile(r"mcp__safeoutputs__(\w+)")
SAFE_COMMAND = re.compile(r"(?:^|[\s;&|(])safeoutputs\s+(?!--)([a-z_]+)")
# A session that ran out of its time waited for the model this share of it, with this median answer (seconds)
# or this share lost on refused requests: the model is slow, not the task too big.
SLOW_SHARE, SLOW_MEDIAN, SLOW_LOST = 0.7, 40, 0.2


def _char(match):
    """The character of a JSON line's \\uXXXX escape, for the API Error search only. A control character and
    the half of a surrogate pair (an emoji is written as two) stay escapes: the API_ERROR match stops before
    them as before any backslash, and nothing that UTF-8 cannot hold reaches the report."""
    code = int(match.group(1), 16)
    if code < 0x20 or 0x7F <= code <= 0x9F or 0xD800 <= code <= 0xDFFF:
        return match.group(0)
    return chr(code)


def is_cli(step):
    """Whether a step of the agent job is the one that runs the agent."""
    return bool(CLI_STEP.match(step.get("name") or ""))


def pi_session(log_text):
    """How the Pi session in an agent job's log went, or None when the log holds none:

    {"answers": the model's good answers, "seconds": [how long each took], "errors": {text: count} of the
    refused requests, "lost": the seconds they and an answer that never came took, "stop"/"error": of the last
    answer (Pi's stopReason and errorMessage), "settled": Pi ended the session itself (else the step was
    killed), "span": seconds from the first record to the end of the step, "outputs": the safe outputs it
    called, "said": the reason of its report_incomplete}.

    An answer takes from its turn's start (or the last retry) to its end. The session also quotes logs
    that hold such records, as strings inside a record: only a line that starts with one counts."""
    s = {"answers": 0, "seconds": [], "errors": {}, "lost": 0.0, "stop": None, "error": None, "settled": False,
         "span": 0.0, "outputs": [], "said": None}
    first = last = asked = None      # `asked`: when the request under way was sent
    over = False
    for raw in (log_text or "").splitlines():
        m = STAMP.match(raw)
        line = ANSI.sub("", raw[m.end():] if m else raw)
        now = _time(m.group(0).strip()) if m else None
        if not PI_RECORD.match(line):
            if first and not over and line.startswith("##[error]"):     # the runner's word that the step was killed
                last, over = now or last, True
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        kind = rec["type"]
        first, last = first or now, now or last
        if kind == "agent_settled":
            s["settled"], asked = True, None
        elif kind in ("agent_start", "turn_start", "auto_retry_start"):
            s["settled"], asked = False, now
        elif kind == "message_end":
            msg = rec.get("message") or {}
            if msg.get("role") != "assistant":
                continue
            took = (now - asked).total_seconds() if asked and now else 0.0
            s["stop"], s["error"], asked = msg.get("stopReason"), None, None
            if s["stop"] == "error":
                s["error"] = " ".join(str(msg.get("errorMessage") or "no error text").split())[:160]
                s["errors"][s["error"]] = s["errors"].get(s["error"], 0) + 1
                s["lost"] += took
            else:
                s["answers"] += 1
                s["seconds"].append(took)
        elif kind == "tool_execution_start":
            args = rec.get("args") if isinstance(rec.get("args"), dict) else {}
            name, code = str(rec.get("toolName") or ""), str(args.get("code") or args.get("command") or "")
            called = SAFE_CALL.findall(name) or SAFE_CALL.findall(code) + SAFE_COMMAND.findall(code)
            s["outputs"] += [c for c in dict.fromkeys(called) if c not in s["outputs"]]
            if "report_incomplete" in called and args.get("reason"):
                s["said"] = " ".join(str(args["reason"]).split())[:200]
    if not first:
        return None
    if asked and last:
        s["lost"] += (last - asked).total_seconds()
    s["span"] = (last - first).total_seconds()
    return s


def model_error(s):
    """The refusal that ended a Pi session for good (a 429, a 5xx, a timeout, a lost connection), as
    {"status": 429 or None, "text": …}; None when it ended another way or on another error (401, 404)."""
    if not s or s["stop"] != "error" or not s["settled"]:
        return None
    m = re.match(r"\D{0,12}\b([45]\d\d)\b", s["error"] or "")
    status = int(m.group(1)) if m else None
    if status == 429 or (status or 0) >= 500 or (status is None and NO_ANSWER.search(s["error"] or "")):
        return {"status": status, "text": s["error"]}
    return None


def out_of_time(s):
    """Whether a Pi session that ran out of its time (killed at the limit, or it said so in a report_incomplete)
    spent it waiting for the model: then a bigger limit or a smaller task is no cure."""
    if not s or not s["span"] or (s["settled"] and not s["said"]):
        return False
    waited = sum(s["seconds"]) + s["lost"]
    median = statistics.median(s["seconds"]) if s["seconds"] else 0
    return waited >= SLOW_SHARE * s["span"] and (median >= SLOW_MEDIAN or s["lost"] >= SLOW_LOST * s["span"])


def pi_lines(s):
    """What a Pi session says about a failed run, for the report (the signatures are matched against it)."""
    out, median = [], statistics.median(s["seconds"]) if s["seconds"] else 0
    if s["stop"] == "error" and s["settled"]:
        out.append(f"pi: ended on the error «{s['error']}»")
    if s["stop"] == "length":
        out.append("pi: the last answer was cut at the output limit (stopReason length)")
    if out_of_time(s):
        out.append("pi: slow model: the session ran out of its time waiting for the model's answers")
    refused = {}
    for text, n in s["errors"].items():
        m = re.search(r"\b[45]\d\d\b", text)
        short = m.group(0) if m else "no answer in time" if NO_ANSWER.search(text) else text[:40]
        refused[short] = refused.get(short, 0) + n
    out.append(f"pi: {s['answers']} answers in {sum(s['seconds']) / 60:.0f} min (median {median:.0f} s) of a session of "
               f"{s['span'] / 60:.0f} min" + (f", {s['lost'] / 60:.0f} min lost on "
               + ", ".join(f"{n} x {what}" for what, n in refused.items()) if refused else ""))
    if s["said"]:
        out.append(f"report_incomplete: {s['said']}")
    return out


def classify(steps, signals=()):
    """One signature for a failed run from its failed steps and its signal lines.

    Step-specific signatures (safe-outputs) are checked first: a run whose only failed step
    is `safe_outputs` is `safe-outputs` whatever its log quotes (the agent may have quoted
    an API error from AGENTS.md). Other signatures use the combined search to preserve
    priority (e.g. slow-model before timeout)."""
    steps_text = "\n".join(list(steps))
    # Check step-specific signatures first: safe-outputs is unambiguous from the step name
    for name, rx in SIGNATURES:
        if name == "safe-outputs" and re.search(rx, steps_text, re.I):
            return name
    # Combined search for all other signatures (preserves original priority order)
    text = "\n".join(list(steps) + list(signals))
    for name, rx in SIGNATURES:
        if name == "safe-outputs":
            continue
        if re.search(rx, text, re.I):
            return name
    return "unknown"


def signal_lines(log_text, limit=LOG_LINES, pre_step=False):
    """What a failed job log says about the failure: the runner's ##[error] lines (the parser crash
    left out), the model API errors (request ids folded, so repeats count once), Claude's final
    result record and what a Pi session says of itself (pi_lines). Everything else in a gh-aw log is
    configuration and tool chatter.

    A job that died before its CLI step (`pre_step`, see before_cli) has no API error and no result
    record: its log ended in «Process completed with exit code 1» and nothing else named the cause
    (pr-fixer 46264925418 and pr-reviewer 46266031199 on 2026-11-29: the `gh` call of their first step
    was refused with an HTTP 5xx). So the last PRE_LINES lines its steps printed that name an error
    (PRE_STEP) are kept before that exit line."""
    out, pre, session = [], [], pi_session(log_text)
    def add(line, to=out):
        line = line.strip()[:300]
        if line and line not in to:
            to.append(line)
    for raw in (log_text or "").splitlines():
        line = ANSI.sub("", STAMP.sub("", raw))
        if session and not line.startswith("##[error]"):
            continue      # the log also shows what the agent read and wrote; pi_lines says how the session went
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
    for line in pi_lines(session) if session else ():
        add(line)
    if pre:
        exit_line = next((i for i, l in enumerate(out) if l.startswith("Process completed with exit code")), len(out))
        out[exit_line:exit_line] = pre[-PRE_LINES:]
    return out[-limit:]


def tail_lines(log_text, limit=TAIL_LINES):
    """What a plain workflow's job printed last before the runner said that it failed, then the runner's words."""
    lines = [ANSI.sub("", STAMP.sub("", raw)).strip()[:300] for raw in (log_text or "").splitlines()]
    end = next((i for i, l in enumerate(lines) if l.startswith("##[error]")), len(lines))
    said = [l for l in lines[:end] if l and not l.startswith(("##[", "[command]"))]
    errors = dict.fromkeys(l.removeprefix("##[error]") for l in lines[end:] if l.startswith("##[error]"))
    return [*said[-limit:], *list(errors)[:5]]


def before_cli(job):
    """Whether a failed job died before its CLI step ran: none of its failed steps is that step (a
    step ahead of it failed, or the job failed with no failed step), so the agent left nothing in the
    log and the lines of the steps before it are the only evidence."""
    return not any(is_cli(s) for s in job.get("steps") or [] if s.get("conclusion") in BAD)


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


def unfinished(jobs):
    """gh-aw's words for a session that ended without finishing its task, when the agent job itself passed
    (`unfinished` of its conclusion job, see note_unfinished); None for any other run."""
    if agent_failed(jobs):
        return None
    return next((j["unfinished"] for j in jobs or [] if j.get("unfinished")), None)


def handler_alone(jobs):
    """The conclusion job whose «Handle agent failure» failed although the agent job passed, or None."""
    if not any(j.get("name") == "agent" and j.get("conclusion") == "success" for j in jobs or []):
        return None
    return next((j for j in jobs if any(s.get("name") == HANDLER_STEP and s.get("conclusion") in BAD
                                        for s in j.get("steps") or [])), None)


def note_unfinished(jobs, annotations):
    """Put gh-aw's reason on the conclusion job that failed alone (handler_alone), from the job's annotations
    (`GET check-runs/<job id>/annotations`): «… report_incomplete …» is a session that ended with no final
    safe output (the model refused or cut it for good) or that said itself that it could not finish. Any
    other text is not the agent's failure (pr-fixer 45835195530 on 2026-11-26 had sent its `no fix`)."""
    job = handler_alone(jobs)
    if job:
        text = next((a.get("message") or "" for a in annotations or [] if "report_incomplete" in (a.get("message") or "")), "")
        if text:
            job["unfinished"] = ("no final safe output (missing_terminal_safe_output)" if "missing_terminal_safe_output" in text
                                 else "the agent reported it could not finish (report_incomplete)")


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
    agent job failed only in the ignored parser step, and when the agent job passed and gh-aw did not say
    that the session was unfinished. A failed CLI step that ran to the step limit is named a timeout."""
    jobs = jobs or []
    real = agent_failed(jobs) or unfinished(jobs)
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
            if timeout and s["conclusion"] == "failure" and is_cli(s) and at_step_limit(s, timeout):
                tail = " (timeout)"
            out.append(f"{job['name']} / {s['name']}{tail}")
    return out


def on_main(run):
    """Whether a run is one of main's: a try of a changed workflow on a branch (toolchain.yml) says nothing
    about the agents."""
    return run.get("head_branch") in (None, "main")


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


def long_rows(text):
    """The first cell of each ledger row that outgrew ROW_LIMIT, for a line of the report: the process-doctor
    shortens them. On 2026-12-16 the ledger held 94 KB, and reading it filled the doctor's context three times
    in one run."""
    return [line.strip("| ").split(" | ")[0][:80] for line in (text or "").splitlines() if line.startswith("| ") and len(line) > ROW_LIMIT]


def maintainer_ended(issue, comments):
    """Whether the maintainer already ended this issue's patch: a comment from the bot with this
    issue's body digest and a result other than `review` (applied or refused). Mirrors
    `handled()` of scripts/workflow_change.py, which the maintainer writes the marker with."""
    h = hashlib.sha256((issue.get("body") or "").encode()).hexdigest()[:12]
    return any((c.get("user") or {}).get("login") == MAINTAINER and MARK in (c.get("body") or "")
               and f" body={h} " in c.get("body") and " result=review " not in c.get("body")
               for c in comments or [])


def summarize(workflows, issues, patterns, now, days, not_read=()):
    """Pure: the report from workflows [{name, file, timeout, runs:[{..., jobs, steps, log}]}] and issues;
    `not_read` are the notes of the listings GitHub did not answer («the runs of Site fixer, HTTP 504»)."""
    agents, failures, sigs, plain = [], [], {}, []
    for wf in workflows:
        if wf.get("plain"):
            runs = [(r, failed_steps(r.get("jobs"))) for r in wf["runs"]]
            plain.append({"workflow": wf["name"], "file": wf["file"], "failed": len(runs), "last": wf.get("last")})
            failures += [{"workflow": wf["name"], "file": wf["file"], "run": r["id"], "url": r.get("html_url"),
                          "created_at": r.get("created_at"), "event": r.get("event"), "agent_minutes": None, "steps": steps,
                          "signature": classify(steps, r["signals"]), "errors": r["signals"], "rerun": False, "plain": True}
                         for r, steps in runs if r.get("signals") is not None]
            continue
        ok = bad = 0
        ends = []               # when each run started and whether it was good
        mins, own = [], []      # the agent job's minutes; `own` without the runs that the model ended
        for r in wf["runs"]:
            if r.get("status") != "completed" or r.get("conclusion") in NEUTRAL:
                continue
            agent = next((j for j in r.get("jobs") or [] if j.get("name") == "agent"), None)
            m = minutes(agent.get("started_at"), agent.get("completed_at")) if agent else None
            if m is not None:
                mins.append(m)
            steps = failed_steps(r.get("jobs"), wf["timeout"]) if r.get("conclusion") != "success" else []
            ends.append((r.get("created_at") or "", "failed" if steps else "good"))
            if not steps:
                ok += 1
                own += [m] if m is not None else []
                continue
            bad += 1
            signals = r.get("signals")
            sig = classify(steps, signals or [])
            if sig == "unknown" and signals is None:
                sig = "unread"
            if m is not None and sig not in MODEL:
                own.append(m)
            day = (r.get("created_at") or "")[:10]
            failures.append({"workflow": wf["name"], "file": wf["file"], "run": r["id"], "url": r.get("html_url"),
                             "created_at": r.get("created_at"), "event": r.get("event"), "agent_minutes": m,
                             "steps": steps, "signature": sig, "errors": signals or [],
                             "rerun": bool(r.get("rerun"))})
            s = sigs.setdefault(sig, {"signature": sig, "runs": 0, "days": set(), "workflows": set()})
            s["runs"] += 1
            s["days"].add(day)
            s["workflows"].add(wf["name"])
        longest = max(own) if own else None
        agents.append({"workflow": wf["name"], "file": wf["file"], "ok": ok, "failed": bad,
                       "fail_rate": round(bad / (ok + bad), 2) if ok + bad else 0.0,
                       "median_minutes": statistics.median(mins) if mins else None,
                       "longest_minutes": longest, "timeout_minutes": wf["timeout"], "last": max(ends, default=None),
                       "near_timeout": longest is not None and longest >= 0.85 * wf["timeout"]})
    signatures = []
    for s in sorted(sigs.values(), key=lambda x: -x["runs"]):
        signatures.append({"signature": s["signature"], "runs": s["runs"], "days": len(s["days"]),
                           "workflows": sorted(s["workflows"]), "known": s["signature"] in patterns,
                           "model": s["signature"] in MODEL,
                           "recurring": s["signature"] not in ("unread", *MODEL) and s["runs"] >= RECUR_RUNS and len(s["days"]) >= RECUR_DAYS})
    failures.sort(key=lambda f: f["created_at"] or "", reverse=True)
    open_issues = [{"number": i["number"], "title": i["title"], "labels": i.get("labels") or [],
                    "updated_at": i.get("updated_at"), "doctor_commented": bool(i.get("doctor_commented")),
                    "not_applied": bool(i.get("not_applied"))}
                   for i in issues]
    return {"generated_at": now, "days": days, "agents": agents, "plain": plain, "signatures": signatures,
            "failures": failures, "open_issues": open_issues, "not_read": list(not_read)}


def markdown(rep):
    L = [f"# Agent failures, last {rep['days']} days (to {rep['generated_at'][:16].replace('T', ' ')} UTC)", ""]
    L += [f"(not read: {note})" for note in rep.get("not_read") or []]
    if rep.get("long_rows"):
        L += [f"(rows of process/failure-patterns.md over {ROW_LIMIT} characters, shorten them in this run's PR: {'; '.join(rep['long_rows'])})"]
    L += ["## Agents", "",
         "| Agent | OK | Failed | Last run | Fail rate | Median agent min | Longest | Timeout | Near timeout |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for a in sorted(rep["agents"], key=lambda a: (-a["failed"], a["workflow"])):
        last = f"{a['last'][1]}, {a['last'][0][5:16].replace('T', ' ')}" if a.get("last") else "-"
        L.append(f"| {a['workflow']} | {a['ok']} | {a['failed']} | {last} | {int(a['fail_rate'] * 100)}% | "
                 f"{a['median_minutes'] if a['median_minutes'] is not None else '-'} | "
                 f"{a['longest_minutes'] if a['longest_minutes'] is not None else '-'} | {a['timeout_minutes']} | "
                 f"{'**yes**' if a['near_timeout'] else 'no'} |")
    if rep.get("plain"):
        L += ["", "## Plain workflows with failed runs on main", "", "| Workflow | File | Failed | Its last run |", "| --- | --- | --- | --- |"]
        L += [f"| {w['workflow']} | {w['file']} | {w['failed']} | {w['last'] or 'not read'} |" for w in sorted(rep["plain"], key=lambda w: -w["failed"])]
    L += ["", "## Signatures", ""]
    if not rep["signatures"]:
        L.append("No failed runs.")
    else:
        L += ["| Signature | Failed runs | Days | Agents | In failure-patterns.md | Recurring |",
              "| --- | --- | --- | --- | --- | --- |"]
        for s in rep["signatures"]:
            L.append(f"| {s['signature']} | {s['runs']} | {s['days']} | {', '.join(s['workflows'])} | "
                     f"{'yes' if s['known'] else 'no'} | "
                     f"{'the model, not an agent: no rule' if s['model'] else '**yes: needs a rule**' if s['recurring'] else 'no'} |")
    L += ["", "## Open agent-tooling issues", ""]
    L += [f"- #{i['number']} {i['title']} (labels: {', '.join(i['labels'])}; "
          f"process-doctor commented: {'yes' if i['doctor_commented'] else 'no'}"
          f"{'; not applied by the maintainer' if i.get('not_applied') else ''})"
          for i in rep["open_issues"]] or ["None."]
    well = {w["workflow"] for w in rep.get("plain") or [] if w["last"] == "success"} | {a["workflow"] for a in rep["agents"] if a.get("last") and a["last"][1] == "good"}
    L += ["", "## Failed runs, newest first", ""]
    for f in rep["failures"][:40]:
        L.append(f"### {f['workflow']}: run {f['run']}, {(f['created_at'] or '')[:16].replace('T', ' ')} UTC, {f['event']}, "
                 + ("plain workflow" if f.get("plain") else f"agent {f['agent_minutes'] if f['agent_minutes'] is not None else '?'} min")
                 + f", `{f['signature']}`"
                 f"{', the first attempt of a re-run that was under way' if f.get('rerun') else ''}"
                 f"{', a good run came after it' if f['workflow'] in well else ''}")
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

    workflows, plain = [], []
    for w in get(f"repos/{repo}/actions/workflows?per_page=100")["workflows"]:
        src = Path(w["path"].replace(".lock.yml", ".md"))
        if w["path"].endswith(f"/{CANARY}"):
            continue
        if w["path"].endswith(".lock.yml") and src.exists():
            workflows.append({"id": w["id"], "name": w["name"], "file": src.name, "timeout": timeout_of(src.read_text())})
        elif src.suffix == ".yml" and src.exists() and w.get("state") == "active":
            plain.append({"id": w["id"], "name": w["name"], "file": src.name, "plain": True})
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
        w["runs"] = [r for r in done["workflow_runs"] if on_main(r) and r.get("conclusion") not in NEUTRAL]
        kept.append(w)
        again += [(w, r) for runs in going if runs for r in runs["workflow_runs"] if on_main(r) and (r.get("run_attempt") or 1) > 1]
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
    alone = [(r, handler_alone(r["jobs"])) for w in workflows for r in w["runs"] if r.get("conclusion") != "success"]
    alone = [(r, j) for r, j in alone if j]
    said = pool.map(lambda rj: listing(f"why run {rj[0]['id']} ended unfinished",
                                       f"repos/{repo}/check-runs/{rj[1]['id']}/annotations"), alone)
    for (r, _), notes_ in zip(alone, said, strict=True):
        note_unfinished(r["jobs"], notes_)
    to_read = []
    for w in workflows:
        failed = [r for r in w["runs"] if r.get("conclusion") != "success" and failed_steps(r["jobs"], w["timeout"])]
        for r in failed[:LOG_RUNS]:
            # an unfinished run's agent job passed, and its log says how the session ended
            job = next((j for j in r["jobs"] if j["name"] == "agent" and (j.get("conclusion") in BAD or unfinished(r["jobs"]))), None) \
                or next((j for j in r["jobs"] if j.get("conclusion") in BAD), None)
            if job:
                to_read.append((r, job))

    def read(item):
        r, job = item
        try:
            log = get(f"repos/{repo}/actions/jobs/{job['id']}/logs", raw=True)
            why = unfinished(r["jobs"])
            return ([f"gh-aw: {why}"] if why else []) + signal_lines(log, pre_step=not why and before_cli(job))
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            return [f"(log not read: {e})"]
    for (r, _), sig in zip(to_read, pool.map(read, to_read), strict=True):
        r["signals"] = sig

    def plain_failures(w):
        """Its failed runs on main, the newest PLAIN_RUNS with what the failed job printed, and how its last run ended."""
        runs = f"repos/{repo}/actions/workflows/{w['id']}/runs?branch=main&status="
        failed = listing(f"the failed runs of {w['name']}", f"{runs}failure&per_page=30&created=%3E%3D{since}")
        if not failed or not failed["workflow_runs"]:
            return None
        last = listing(f"the last run of {w['name']}", f"{runs}completed&per_page=1")
        w["last"] = last["workflow_runs"][0]["conclusion"] if last and last["workflow_runs"] else None
        w["runs"] = failed["workflow_runs"]
        for r in w["runs"][:PLAIN_RUNS]:
            jobs = listing(f"the jobs of run {r['id']}", f"repos/{repo}/actions/runs/{r['id']}/attempts/{r.get('run_attempt') or 1}/jobs?per_page=100")
            r["jobs"] = jobs["jobs"] if jobs else []
            job = next((j for j in r["jobs"] if j.get("conclusion") in BAD), None)
            try:
                r["signals"] = tail_lines(get(f"repos/{repo}/actions/jobs/{job['id']}/logs", raw=True)) if job else []
            except (RuntimeError, subprocess.TimeoutExpired) as e:
                r["signals"] = [f"(log not read: {e})"]
        return w
    workflows += [w for w in pool.map(plain_failures, plain) if w]

    issues = {}
    for label in ("agentic-workflows", "workflow-change"):
        listed = listing(f"the open agent-tooling issues labelled {label}",
                         f"repos/{repo}/issues?state=open&labels={label}&per_page=100") or []
        for i in listed:
            if not i.get("pull_request"):
                issues[i["number"]] = i      # each once, even when an issue carries both labels
    issues = list(issues.values())
    comments = pool.map(lambda i: listing(f"the comments of #{i['number']}", f"repos/{repo}/issues/{i['number']}/comments?per_page=100")
                        if i.get("comments") else [], issues)
    out = [{"number": i["number"], "title": i["title"], "updated_at": i.get("updated_at"),
            "labels": [l["name"] for l in i.get("labels") or []],
            "doctor_commented": any(DOCTOR.search(c.get("body") or "") for c in cs),
            "not_applied": maintainer_ended(i, cs)}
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
    ledger = pat.read_text() if pat.exists() else ""
    rep = summarize(workflows, issues, known_patterns(ledger), now, a.days, not_read)
    rep["long_rows"] = long_rows(ledger)
    if a.out:
        Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    md = markdown(rep)
    if a.md:
        Path(a.md).write_text(md)
    else:
        sys.stdout.write(md)


if __name__ == "__main__":
    main()
