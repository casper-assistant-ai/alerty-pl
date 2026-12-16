#!/usr/bin/env python3
"""Keep the agents on free models that answer: measure them, and ask for a new order when the first one fails.

    agent_models.py probe --state FILE --out FILE [--scout]
                        ask the models of NVIDIA NIM (NVIDIA_API_KEY) and write what they did
    agent_models.py decide --state FILE --probe FILE [--order A,B] [--dry-run]
                        add the probe to the state; open a workflow-change issue when the agents should
                        change models (GH_TOKEN)
    agent_models.py apply MODEL [MODEL ...]
                        write an order into every agent source (then `gh aw compile`)
    agent_models.py order
                        print the order the agent sources hold

Every agent and its threat detector run on the same list of free models (`model` and `fallback-models` in
.github/workflows/*.md). AWF moves to the next one only when the first answers with a 5xx or is gone, so a
first model that is slow or silent takes the whole team down, and with it the process-doctor, which repairs
workflows (2026-12-13 to 16: 37 of 127 runs were lost, every one to the model). That is why this keeper is
plain code. The Model keeper workflow (agent-models.yml) runs it every three hours, and agent_retry.py
starts it at once when a run failed because of its model:

- `probe` gives each known model three tasks in a request like an agent's (the repository's manual as
  context, tools, streaming) and notes what it answered, whether that was right and how long it took. Once a
  week, or when fewer than MIN_HEALTHY strong models work, it also scouts NIM's catalog: a model nobody knows
  yet that solves the tasks quickly joins the list. So the team outlives the models it runs on: free
  endpoints come and go.
- `decide` scores each model over its last RECENT probes: the median answer in seconds plus PENALTY for the
  share of requests without a right answer. The order changes when the first model is gone or silent, or when
  it is REST hours old and the first model is out of health or another one is HYSTERESIS times better.
  A fallback that is gone or dead is replaced too. Small models (`tier`) step in only while fewer than two
  strong ones are in health.
- A change is an issue `[model-keeper] workflow change: ...` with the exact patch of every source. The
  Workflow maintainer lands it like the process-doctor's (models are a direct change), compiles and tests.

When NIM refuses the key itself (401 or 403 from every model) no order helps: `decide` opens one issue that
says so and fails the run. A new key is the one thing here that only a person can get.

The state (the last PROBES probes, what the scout found) is a file the workflow keeps in the Actions cache;
lost, it fills again within hours. It is data: ids that are no plain `org/model` are dropped. No agent can
change this file, which runs with the provider's key (agent-pr-gate.yml). Python 3 stdlib only.
"""
import argparse
import concurrent.futures
import datetime as dt
import difflib
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://integrate.api.nvidia.com/v1"
SOURCES = Path(".github/workflows")
ID = re.compile(r"^[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*$")
KEEPER = "model-keeper"                 # workflow_change.SOURCES: whose issues the maintainer lands
TITLE = f"[{KEEPER}] workflow change: "
KEY_TITLE = f"[{KEEPER}] NVIDIA refuses the API key"

# Where an empty state starts (measured on 2026-12-16); from then on the scout adds and the catalog removes.
SEED = {"strong": ["nvidia/nemotron-3-ultra-550b-a55b", "stepfun-ai/step-5-preview", "moonshotai/kimi-k3.1-pro",
                   "z-ai/glm-5.3-flash", "minimaxai/minimax-m3.1-flash"],
        "spare": ["qwen/qwen4-35b-a3b", "thinkingmachines/inkling-2-small"]}

PROBES = 8                              # kept in the state: a day of three-hourly probes
RECENT = 4                              # the probes a score is made of
PENALTY = 90                            # seconds added for a model with no right answer at all; in proportion below that
HYSTERESIS, GAIN = 2, 20                # another model must be this many times better, and by this many seconds
REST = dt.timedelta(hours=12)           # between two changes of an order whose first model still answers
HEALTHY = 0.5                           # the share of requests a model in health answers
RIGHT = 0.6                             # and the share of its answers that are right
MIN_HEALTHY = 3                         # strong models in health; below it the probe scouts the catalog
LENGTH = 4                              # models in an order: the first and three fallbacks (AWF takes five)
SCOUT_EVERY = dt.timedelta(days=7)
SCOUT_SOON = dt.timedelta(hours=20)     # the earliest next scout while too few strong models are in health
SCOUT_AGAIN = dt.timedelta(days=30)     # a model that failed the scout is tried again after this
SCOUT_ROUNDS, SCOUT_MEDIAN = 2, 60      # a new model: the tasks this many times with at most one miss, this fast
GONE_FOR = dt.timedelta(days=14)        # out of the catalog this long: forgotten
REFILE = dt.timedelta(hours=12)         # an open issue that asks for the same order is filed again after this
DEADLINE = 180                          # seconds for one answer; Pi's own limit is the same (engine.config)
SMALL = re.compile(r"(?:^|[-_./])(?:mini|small|nano|lite|tiny|xs|lightning|bolt|edge)(?:[-_.]|$)")
SIZE = re.compile(r"-(\d+)b(?:-|$)")


# ---------------------------------------------------------------- the order in the agent sources

LINES = {     # the four lines of a source that hold the order: the engine's two, the detector's two
    "model": re.compile(r"^  model: openai/(\S+)$", re.M),
    "fallback": re.compile(r"^  fallback-models: \[(.*)\]$", re.M),
    "detector": re.compile(r"^      model: (\S+)$", re.M),
    "detector fallback": re.compile(r"^      fallback-models: \[(.*)\]$", re.M),
}


def agent_sources(root="."):
    """The agent sources that run on these models: {path: text}."""
    texts = {f"{SOURCES}/{f.name}": f.read_text(encoding="utf-8") for f in sorted(Path(root, SOURCES).glob("*.md"))}
    return {p: t for p, t in texts.items() if LINES["model"].search(t)}


def order_of(text, detector=False):
    """The models of a source's engine (or of its threat detector) in order, or None when its lines are not as expected."""
    first, rest = (LINES[k].findall(text) for k in (("detector", "detector fallback") if detector else ("model", "fallback")))
    if len(first) != 1 or len(rest) != 1:
        return None
    return [first[0]] + [m.strip().removeprefix("openai/") for m in rest[0].split(",") if m.strip()]


def with_order(text, order):
    """The source with this order in its engine and its detector; raises ValueError when a line has no single place."""
    first, rest = order[0], order[1:]
    for key, line in (("model", f"  model: openai/{first}"),
                      ("fallback", f"  fallback-models: [{', '.join('openai/' + m for m in rest)}]"),
                      ("detector", f"      model: {first}"),
                      ("detector fallback", f"      fallback-models: [{', '.join(rest)}]")):
        text, n = LINES[key].subn(lambda _, line=line: line, text)
        if n != 1:
            raise ValueError(f"{n} lines hold the {key}")
    return text


def current_order(sources):
    """The order most sources hold (one that was changed alone is brought along by the next change)."""
    orders = [tuple(o) for t in sources.values() if (o := order_of(t))]
    return list(max(set(orders), key=lambda o: (orders.count(o), o))) if orders else []


def valid_order(order):
    return 0 < len(order) <= 5 and len(set(order)) == len(order) and all(ID.match(m) for m in order)


# ---------------------------------------------------------------- asking the models

TOOLS = [{"type": "function", "function": {"name": n, "description": d, "parameters": {
            "type": "object", "properties": {k: {"type": "string"} for k in p}, "required": p}}} for n, d, p in (
    ("read", "Read a file of the repository", ["path"]),
    ("bash", "Run a shell command", ["command"]),
    ("edit", "Replace one exact piece of text in a file", ["path", "old", "new"]),
    ("noop", "End the run because nothing needs doing", ["message"]))]
# The tasks are about this file, which is not in the repository, so their right answers never change.
FIXTURE = '''## File scripts/pause.py

```python
"""When a failed run may start again."""
from datetime import datetime, timedelta

MAX_ATTEMPTS = 3
DELAY = timedelta(minutes=10)
QUIET_HOURS = (2, 4)      # UTC: no run starts at or after 02:00 and before 04:00


def next_start(ended: datetime, attempt: int) -> datetime | None:
    """The earliest start of the next attempt, or None when no attempt is left."""
    if attempt >= MAX_ATTEMPTS:
        return None
    start = ended + DELAY * attempt
    if QUIET_HOURS[0] <= start.hour < QUIET_HOURS[1]:
        start = start.replace(hour=QUIET_HOURS[1], minute=0)
    return start
```'''


def _args(calls, name):
    return next((a for n, a in calls if n == name), {})


def looked(text, calls):
    """Whether the model opened the file it was asked about."""
    where = [*_args(calls, "read").values(), *_args(calls, "bash").values()]
    return any("scripts/pause_test.py" in str(w) for w in where)


def edited(text, calls):
    """Whether its edit call turns the ten minutes into fifteen: an exact piece of the file, and nothing else changed."""
    a = _args(calls, "edit")
    old, new = str(a.get("old") or ""), str(a.get("new") or "")
    return bool(old) and FIXTURE.count(old) == 1 and FIXTURE.replace(old, new) == FIXTURE.replace("minutes=10", "minutes=15")


def says(start):
    """A check that the answer's JSON names this start."""
    def right(text, calls):
        m = re.search(r"\{[^{}]*\}", text or "", re.S)
        return bool(m) and str(json.loads(m.group(0)).get("start"))[:16] == start
    return right


JSON_ONLY = 'Use no tool. Answer with JSON only: {"start": "YYYY-MM-DDTHH:MM"}'
TASKS = {     # name: (what is asked, whether the answer is right)
    "read": ("Does scripts/pause_test.py test the quiet hours? Look at that file first.", looked),
    "edit": ("Raise the pause after a failed attempt in scripts/pause.py from 10 to 15 minutes. The file stands above as it is now, "
             "so do not read it again: make the change with one call of the edit tool.", edited),
    "reason": (f"By scripts/pause.py: attempt 2 of a run ended on 2026-12-31 at 23:45. When does attempt 3 start at the earliest? {JSON_ONLY}",
               says("2027-01-01T00:05")),
}
HARDER = {    # for the scout only: what tells a capable model from one that merely answers
    "quiet": (f"By scripts/pause.py: attempt 2 of a run ended on 2026-03-01 at 01:50. When does attempt 3 start at the earliest? {JSON_ONLY}",
              says("2026-03-01T04:00")),
    "bug": ("Someone sets QUIET_HOURS = (23, 5) in scripts/pause.py and changes nothing else. What does next_start return then for "
            f"ended = 2026-05-10 23:30 and attempt = 1? {JSON_ONLY}", says("2026-05-10T23:40")),
}


def context(root="."):
    """About 18,000 tokens of the repository and the fixture, as an agent's first request has them."""
    files = [Path(root, p) for p in ("AGENTS.md", "scripts/agent_retry.py", "scripts/gate_rules.py")]
    return "\n\n".join(f.read_text(encoding="utf-8") for f in files if f.exists())[:75_000] + "\n\n" + FIXTURE


def ask(model, task, ctx, key, opener=urllib.request.urlopen, clock=time.monotonic):
    """One request, streamed as Pi streams it: {"s": seconds, "right": bool} or {"s": seconds, "error": text}."""
    question, right = task
    body = json.dumps({"model": model, "tools": TOOLS, "stream": True, "max_tokens": 4000, "messages": [
        {"role": "system", "content": "You are a coding agent in a repository and work through the tools.\n\n" + ctx},
        {"role": "user", "content": question}]}).encode()
    req = urllib.request.Request(f"{API}/chat/completions", body, {
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "Accept": "text/event-stream"})
    began, text, calls, finish = clock(), "", {}, None
    took = lambda: round(clock() - began, 1)
    try:
        with opener(req, timeout=DEADLINE) as r:
            for raw in r:
                if clock() - began > DEADLINE:
                    return {"s": took(), "error": "too slow"}
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                for c in json.loads(line[5:]).get("choices") or []:
                    delta = c.get("delta") or {}
                    finish = c.get("finish_reason") or finish
                    text += delta.get("content") or ""
                    for t in delta.get("tool_calls") or []:
                        name, args = calls.get(t.get("index", 0), ("", ""))
                        f = t.get("function") or {}
                        calls[t.get("index", 0)] = (name + (f.get("name") or ""), args + (f.get("arguments") or ""))
    except urllib.error.HTTPError as e:
        return {"s": took(), "error": f"HTTP {e.code}"}
    except (OSError, ValueError) as e:      # a timeout, a lost connection, a stream that is no JSON
        return {"s": took(), "error": "too slow" if "timed out" in str(e) else type(e).__name__}
    if finish is None or finish == "length":
        return {"s": took(), "error": "cut short"}
    try:
        made = [(name, json.loads(args or "{}")) for name, args in calls.values()]
        return {"s": took(), "right": bool(right(text, made))}
    except (AttributeError, TypeError, ValueError):      # arguments or an answer of another shape
        return {"s": took(), "right": False}


def catalog(opener=urllib.request.urlopen, tries=3, wait=20):
    """The ids NIM serves now (the list is public)."""
    for k in range(tries):
        try:
            with opener(f"{API}/models", timeout=60) as r:
                return sorted(m["id"] for m in json.load(r)["data"] if ID.match(str(m.get("id"))))
        except (OSError, ValueError, KeyError):
            if k + 1 == tries:
                raise
            time.sleep(wait)


def tier(model):
    """`spare` for a small model by its name (a size under 100b, or a word such as mini), else `strong`."""
    sizes = [int(n) for n in SIZE.findall(model)]
    return "spare" if SMALL.search(model) or (sizes and max(sizes) < 100) else "strong"


def missed(answers):
    return sum(not a.get("right") for a in answers)


def measure(models, tasks, rounds, ctx, key, asker=ask, misses=None, workers=6, pause=3):
    """{model: [answers]}: the models side by side, the tasks of each one after another, up to `misses` misses."""
    def one(model):
        out = []
        for name, task in list(tasks.items()) * rounds:
            if out:
                time.sleep(pause)
            out.append({"task": name, **asker(model, task, ctx, key)})
            if misses is not None and missed(out) > misses:
                break
        return out
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        return dict(zip(models, pool.map(one, models), strict=True))


def scout(state, ids, ctx, key, now, asker=ask, pause=3):
    """Try the catalog's models nobody knows yet: {model: {"passed": bool, "right": "9 of 10", "median": seconds}}.
    One short edit task sorts out what is no chat model with tools; the others get every task SCOUT_ROUNDS times."""
    recent = {m for m, t in state["tried"].items() if now - _time(t["at"]) < SCOUT_AGAIN}
    new = [m for m in ids if m not in recent and m not in state["strong"] + state["spare"]]
    first = measure(new, {"edit": TASKS["edit"]}, 1, FIXTURE, key, asker, pause=pause)
    able = [m for m in new if not missed(first[m])]
    tasks = {**TASKS, **HARDER}
    full = measure(able, tasks, SCOUT_ROUNDS, ctx, key, asker, misses=1, pause=pause)
    out = {}
    for m in new:
        answers = full.get(m, first[m])
        secs = [a["s"] for a in answers if "error" not in a]
        median = round(statistics.median(secs), 1) if secs else None
        out[m] = {"passed": m in full and len(answers) == len(tasks) * SCOUT_ROUNDS and missed(answers) <= 1 and median <= SCOUT_MEDIAN,
                  "right": f"{len(answers) - missed(answers)} of {len(answers)}", "median": median}
    return out


# ---------------------------------------------------------------- deciding

def _time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def _iso(t):
    return t.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def short(model):
    return model.split("/")[-1]


def load_state(path):
    """The state with every key, the seed's models when it is new. An id that is no plain `org/model` is dropped."""
    raw = json.loads(Path(path).read_text()) if path and Path(path).is_file() else {}
    ids = lambda xs: [m for m in dict.fromkeys(xs or []) if isinstance(m, str) and ID.match(m)]
    return {"order": ids(raw.get("order")), "changed_at": raw.get("changed_at"),
            "strong": ids(raw.get("strong")) or list(SEED["strong"]), "spare": ids(raw.get("spare")) or list(SEED["spare"]),
            "tried": {m: t for m, t in (raw.get("tried") or {}).items() if ID.match(m)},
            "missing": {m: t for m, t in (raw.get("missing") or {}).items() if ID.match(m)},
            "scouted_at": raw.get("scouted_at"), "probes": list(raw.get("probes") or [])[-PROBES:]}


def standing(state, model):
    """What the last RECENT probes say of a model: how many requests it was asked, the share answered (`rate`), the
    share of the answers that were right, the median seconds, its score, and whether it is gone from the catalog,
    silent (no answer in the last two probes), dead (none in RECENT) or in health."""
    probes = [p["models"][model] for p in state["probes"] if p["models"].get(model)][-RECENT:]
    answers = [a for p in probes for a in p]
    good = [a for a in answers if "error" not in a]
    rate = len(good) / len(answers) if answers else 0.0
    right = (len(answers) - missed(answers)) / len(good) if good else 0.0
    median = statistics.median(a["s"] for a in good) if good else None
    known = state["probes"][-1].get("catalog") if state["probes"] else None
    gone = bool(known) and model not in known
    nothing = lambda ps: not any("error" not in a for p in ps for a in p)
    silent = len(probes) >= 2 and nothing(probes[-2:])
    return {"asked": len(answers), "rate": rate, "right": right, "median": median, "gone": gone, "silent": silent,
            "dead": gone or (len(probes) >= RECENT and nothing(probes)),
            "score": (DEADLINE if median is None else median) + PENALTY * (1 - rate * right),
            "healthy": bool(good) and not gone and not silent and rate >= HEALTHY and right >= RIGHT}


def scout_due(state, now):
    """Whether this probe looks through the catalog: weekly, or the next day while too few strong models are in health."""
    if not state["scouted_at"]:
        return True
    age = now - _time(state["scouted_at"])
    healthy = sum(standing(state, m)["healthy"] for m in state["strong"])
    return age >= SCOUT_EVERY or (healthy < MIN_HEALTHY and age >= SCOUT_SOON)


def best_order(state):
    """The order the measurements ask for: strong models in health by score, the small ones behind them only when fewer
    than two are, and the least bad of the other strong ones as the last fallbacks. Empty when none is in health."""
    look = {m: standing(state, m) for m in [*state["strong"], *state["spare"]]}
    rank = lambda models, healthy: sorted((m for m in models if look[m]["healthy"] == healthy and not look[m]["gone"]), key=lambda m: look[m]["score"])
    order = rank(state["strong"], True)
    if len(order) < 2:
        order += rank(state["spare"], True)
    return (order + rank(state["strong"], False))[:LENGTH] if order else []


def wanted_order(state, order, now):
    """(the new order, why), or (None, why the order stays)."""
    best = best_order(state)
    if not order:
        return (best or None), "the agents hold no order"
    if not best:
        return None, "no model is in health, so no order is better"
    first, top = standing(state, order[0]), standing(state, best[0])
    rested = not state["changed_at"] or now - _time(state["changed_at"]) >= REST
    if best[0] != order[0]:
        name = short(order[0])
        if first["gone"] or first["silent"]:
            return best, f"{name} {'is gone from NIM' if first['gone'] else 'answered nothing in the last two probes'}"
        if rested and not first["healthy"]:
            return best, f"{name} answers {first['rate']:.0%} of the requests, {first['right']:.0%} of them right"
        if rested and order[0] in state["spare"] and best[0] in state["strong"]:
            return best, f"{short(best[0])} and another strong model are in health again"
        if rested and first["score"] >= HYSTERESIS * top["score"] and first["score"] - top["score"] >= GAIN:
            return best, f"{short(best[0])} scores {top['score']:.0f} against {first['score']:.0f} of {name}"
    dead = [m for m in order[1:] if standing(state, m)["dead"]]
    if dead and rested:
        kept = [m for m in order if m not in dead]
        new = (kept + [m for m in best if m not in kept])[:LENGTH]
        if new != order and len(new) > 1:
            return new, f"the fallback {' and '.join(map(short, dead))} answers no more"
    return None, f"{short(order[0])} stays first: it scores {first['score']:.0f}, the best of all scores {top['score']:.0f}"


def update(state, probe, order, now):
    """The state after a probe: its answers, what the scout found, models gone for good, when the order last changed."""
    state = json.loads(json.dumps(state))
    if order and order != state["order"]:
        state["order"], state["changed_at"] = order, _iso(now)
    for m in order:                        # what the agents run on is measured, whoever put it there
        if m not in state["strong"] + state["spare"]:
            state[tier(m)].append(m)
    for p in state["probes"]:
        p.pop("catalog", None)             # only the newest catalog counts
    state["probes"] = [*state["probes"], {k: probe[k] for k in ("at", "catalog", "models")}][-PROBES:]
    if "scout" in probe:
        state["scouted_at"] = probe["at"]
        for m, r in probe["scout"].items():
            state["tried"][m] = {"at": probe["at"], **r}
            if r["passed"]:
                state[tier(m)].append(m)
    for m in [*state["strong"], *state["spare"]]:
        if m in probe["catalog"]:
            state["missing"].pop(m, None)
        elif now - _time(state["missing"].setdefault(m, probe["at"])) >= GONE_FOR and m not in order:
            for names in (state["strong"], state["spare"]):
                if m in names:
                    names.remove(m)
            state["missing"].pop(m)
    state["tried"] = {m: t for m, t in state["tried"].items() if now - _time(t["at"]) < 2 * SCOUT_AGAIN}
    return state


def key_refused(probe):
    """Whether NIM refused the key itself: every request of every model answered 401 or 403."""
    errors = [a.get("error") for answers in probe["models"].values() for a in answers]
    return bool(errors) and all(e in ("HTTP 401", "HTTP 403") for e in errors)


def table(state, order):
    """The measurements as Markdown: the models in use first, then the others by score."""
    use = {m: "first" if i == 0 else f"fallback {i}" for i, m in enumerate(order)}
    look = {m: standing(state, m) for m in dict.fromkeys([*order, *state["strong"], *state["spare"]])}
    rows = ["| Model | Use | Answered | Right | Median answer | Score |", "| --- | --- | --- | --- | --- | --- |"]
    for m in [*order, *sorted((m for m in look if m not in use), key=lambda m: look[m]["score"])]:
        s = look[m]
        rows.append(f"| `{m}` | {use.get(m) or ('small, ' if m in state['spare'] else '') + 'not in use'} | {s['rate']:.0%} of {s['asked']} | "
                    f"{s['right']:.0%} | {'-' if s['median'] is None else f'{s["median"]:.0f} s'} | {'gone' if s['gone'] else f'{s["score"]:.0f}'} |")
    return "\n".join(rows)


def proposal(sources, order, reason, state):
    """(title, body) of the workflow-change issue that puts `order` into every source, or None when all hold it."""
    blocks = []
    for path, text in sources.items():
        try:
            new = with_order(text, order)
        except ValueError as e:             # a source of another shape keeps its models
            print(f"::warning::{path}: {e}")
            continue
        if new != text:
            diff = difflib.unified_diff(text.split("\n"), new.split("\n"), f"a/{path}", f"b/{path}", lineterm="")
            blocks.append("```diff\n" + "\n".join(diff) + "\n```")
    if not blocks:
        return None
    body = (f"The Model keeper asks for another order of the free models: {reason}.\n\n"
            f"Measured over the last {RECENT} probes (`scripts/agent_models.py`); «Use» is the order until now:\n\n"
            f"{table(state, current_order(sources))}\n\nThe same change in {len(blocks)} agent sources, engine and threat detector:\n\n"
            + "\n\n".join(blocks) + f"\n\n<!-- gh-aw-workflow-id: {KEEPER} -->\n")
    return f"{TITLE}models: {', '.join(map(short, order))}", body


# ---------------------------------------------------------------- GitHub and the command line

def gh(*args, stdin=None, tries=3):
    for k in range(tries):
        r = subprocess.run(["gh", *args], text=True, capture_output=True, input=stdin, timeout=120)
        if r.returncode == 0:
            return r.stdout
        if k + 1 < tries:
            time.sleep(10 * (k + 1))
    raise RuntimeError(f"gh {' '.join(args[:3])}: {r.stderr.strip()[:300]}")


def repo():
    return os.environ["GITHUB_REPOSITORY"]


def mine(issues, title):
    """The issues this keeper opened (with the workflow's token) whose title starts so, oldest first."""
    return sorted((i for i in issues if i["title"].startswith(title) and i["user"]["login"] == "github-actions[bot]" and "pull_request" not in i),
                  key=lambda i: i["number"])


def open_issues(title):
    return mine(json.loads(gh("api", f"repos/{repo()}/issues?state=open&labels=agentic-workflows&per_page=100")), title)


def close_issue(issue, text, reason="not planned"):
    gh("issue", "close", str(issue["number"]), "-R", repo(), "--reason", reason, "--comment", f"Model keeper: {text}")


def file_proposal(title, body, now, issues=None):
    """Open the issue and start the maintainer. An older request is closed: its patch was made for other measurements,
    or the maintainer did not land it for REFILE hours and gets it again against the sources of today."""
    for i in open_issues(TITLE) if issues is None else issues:
        if i["title"] == title and now - _time(i["created_at"]) < REFILE:
            return f"issue #{i['number']} already asks for it"
        close_issue(i, "closed, a newer request follows.")
    url = gh("issue", "create", "-R", repo(), "--title", title, "--label", "agentic-workflows", "--label", "workflow-change",
             "--body-file", "-", stdin=body).strip()
    gh("workflow", "run", "workflow-maintainer.yml", "-R", repo())
    return f"asked for it in {url}; the Workflow maintainer lands it"


def report_key():
    """One open issue while NIM refuses the key; the failed run tells the repository's owner by e-mail."""
    if not open_issues(KEY_TITLE):
        gh("issue", "create", "-R", repo(), "--title", KEY_TITLE, "--label", "agentic-workflows", "--body-file", "-", stdin=(
            "Every model of NVIDIA NIM answers the repository's key with 401 or 403, so no agent can work, whatever the order of the models.\n\n"
            "This is the one repair that needs a person: create a key at https://build.nvidia.com (API Keys) and store it as the repository "
            "secret `NVIDIA_API_KEY`. The Model keeper closes this issue at its next probe.\n"))


def summary(text):
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(f"## Model keeper\n\n{text}\n")


def run_probe(a, now):
    state, order, key, ctx, ids = load_state(a.state), current_order(agent_sources()), os.environ["NVIDIA_API_KEY"], context(), catalog()
    known = [m for m in dict.fromkeys([*order, *state["strong"], *state["spare"]]) if m in ids]
    probe = {"at": _iso(now), "catalog": ids, "models": measure(known, TASKS, 1, ctx, key)}
    if not key_refused(probe) and (a.scout or scout_due(state, now)):
        probe["scout"] = scout(state, ids, ctx, key, now)
    Path(a.out).write_text(json.dumps(probe))
    for m, answers in probe["models"].items():
        print(f"{m}: " + ", ".join(f"{x['task']} {x.get('error') or ('right' if x['right'] else 'wrong')} in {x['s']} s" for x in answers))
    for m, r in probe.get("scout", {}).items():
        print(f"scout: {m}: {'joins' if r['passed'] else 'no'}, {r['right']} right, median {r['median']} s")


def run_decide(a, now):
    probe = json.loads(Path(a.probe).read_text())
    if key_refused(probe):
        if not a.dry_run:
            report_key()
        sys.exit("NVIDIA refuses the API key (401 or 403 from every model): the secret NVIDIA_API_KEY needs a new key")
    sources = agent_sources()
    order = current_order(sources)
    state = update(load_state(a.state), probe, order, now)
    Path(a.state).parent.mkdir(parents=True, exist_ok=True)
    Path(a.state).write_text(json.dumps(state, indent=1) + "\n")      # kept whatever happens below
    if a.order:
        new, reason = [m.strip() for m in a.order.split(",") if m.strip()], "a person asked for this one"
        if not valid_order(new) or any(m not in probe["catalog"] for m in new):
            sys.exit("--order takes one to five different ids of NIM's catalog, such as nvidia/nemotron-3-ultra-550b-a55b")
    else:
        new, reason = wanted_order(state, order, now)
    made = proposal(sources, new, reason, state) if new else None
    if not made:
        end = f"The agents hold this order already: {', '.join(new)}." if new else f"No change: {reason}."
    elif a.dry_run:
        end = f"Would ask for {', '.join(new)}: {reason}.\n\n{made[0]}\n\n{made[1]}"
    else:
        end = f"{', '.join(new)}: {reason}; {file_proposal(*made, now)}."
    summary(f"{table(state, order)}\n\n{end}")
    if not a.dry_run:
        for i in open_issues(KEY_TITLE):
            close_issue(i, "NVIDIA takes the key again.", "completed")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe")
    p.add_argument("--state", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--scout", action="store_true", help="look through the catalog now, not once a week")
    p = sub.add_parser("decide")
    p.add_argument("--state", required=True)
    p.add_argument("--probe", required=True)
    p.add_argument("--order", default="", help="ask for this order (ids, comma-separated), whatever the measurements say")
    p.add_argument("--dry-run", action="store_true", help="print the issue instead of opening it")
    p = sub.add_parser("apply")
    p.add_argument("models", nargs="+")
    sub.add_parser("order")
    a = ap.parse_args(argv)
    now = dt.datetime.now(dt.UTC)
    if a.cmd == "probe":
        run_probe(a, now)
    elif a.cmd == "decide":
        run_decide(a, now)
    elif a.cmd == "order":
        print("\n".join(current_order(agent_sources())))
    else:
        if not valid_order(a.models):
            sys.exit("one to five different ids such as nvidia/nemotron-3-ultra-550b-a55b")
        for path, text in agent_sources().items():
            Path(path).write_text(with_order(text, a.models), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
