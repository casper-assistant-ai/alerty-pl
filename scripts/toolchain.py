#!/usr/bin/env python3
"""The Toolchain keeper: moves the agents to a new gh-aw release with no human in the loop.

gh-aw compiles every agent (.github/workflows/<agent>.md) into a lock file that pins the runtime, the firewall
and the agent's CLI. It refuses to start the workflows of a release it has blocked or no longer supports, and
its own weekly «Agentic Auto-Upgrade» only opened an issue for a human, whom this team does not have. The
workflow toolchain.yml runs this script once a day; on most days there is nothing to do.

  plan [--version V]   which release to move to: the newest stable one that is three days old. When gh-aw
                       blocks the release in use: the newest one it does not block, at once. When the agents
                       broke after the last move: back to the release before it. `version=` is empty when
                       there is nothing to do.
  build --version V --out DIR
                       compile every agent with the gh-aw that is installed, move the version in the plain
                       files and compare the result with main (envelope()).
  push --dir DIR       push the result to the branch toolchain/V.
  try --dir DIR        run the canary on that branch (agent-canary.md, a small agent whose outputs are staged)
                       and read its log with our own scripts. A canary that fails there is tried on main, then
                       on the branch again: so a bad hour of the model is told from a bad release. A release
                       that does not pass gets one issue, and waits while that issue is open.
  land --dir DIR       rebase the result onto main, compare it again and push it.

Never `gh aw upgrade`, whose fixes take the model's key out of every agent: gh-aw v1.4.13 calls
`OPENAI_API_KEY: <the secret NVIDIA_API_KEY>` unsafe and removes it, the agents still compile, and none starts
(tried on 2026-12-16). So the sources stay as they are while they compile, and when only gh-aw's fixes make
them compile, envelope() still refuses a result that lost the key.

Only `push` and `land` get the deploy key. They run this file and workflow_change.py alone, which no agent can
change (agent-pr-gate.yml) and which toolchain.yml pins by their SHA-256. Everything that agents may change
(the tests, agent_failures.py, agent_retry.py) runs in the jobs without the key.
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
import workflow_change as wc

try:
    import yaml
except ImportError:      # envelope() cannot compare anything without it
    yaml = None

WF = Path(".github/workflows")
RELEASE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
COMPAT = "repos/github/gh-aw-actions/contents/.github/aw/compat.json"     # gh-aw's own list, read at every activation
SOAK = dt.timedelta(days=3)             # a new stable release waits: its first bugs are found by then
WATCH = dt.timedelta(days=7)            # after a move the agents are watched this long
BROKEN = 3                              # agents that fail since the move, the model not the cause: go back
TRIES = 3                               # issues about one release; then it is left alone
CANARY = "agent-canary.lock.yml"
CANARY_JOBS = ("activation", "agent", "detection", "safe_outputs", "conclusion")
CANARY_WAIT = dt.timedelta(minutes=50)
VERDICT = re.compile(r"prompt_injection\"?:\s*(true|false)")
TITLE = "[toolchain] gh-aw {}: "
TRAILER = "Toolchain"
MOVE = re.compile(rf"^{TRAILER}: (v[\d.]+) -> (v[\d.]+)$", re.M)
# files besides the lock files that a move may change: gh-aw's own, and the plain ones that name its version
PLAIN = (".github/aw/actions-lock.json", ".github/workflows/agentics-maintenance.yml", ".github/workflows/cao.json",
         ".github/workflows/copilot-setup-steps.yml", ".github/actions/setup-gh-aw/action.yml")
PIN = re.compile(r"(github/gh-aw-actions/(setup(?:-cli)?)@)[0-9a-f]{40}( # )v[\d.]+")


def readers():
    """agent_failures and agent_retry. Agents may change them, so they are imported here, in the jobs without
    the deploy key, and not at the top."""
    import agent_failures
    import agent_retry
    return agent_failures, agent_retry


def key(version):
    m = RELEASE.match(version or "")
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


# ---------------------------------------------------------------- which release

def in_use(root="."):
    """The release that compiled the lock files; they must all name the same one."""
    found = {wc.lock_version(p.read_text(encoding="utf-8")) for p in sorted(Path(root, WF).glob("*.lock.yml"))}
    if len(found) != 1 or not RELEASE.match(next(iter(found)) or ""):
        raise RuntimeError(f"the lock files name {', '.join(sorted(str(v) for v in found)) or 'no release'}")
    return found.pop()


def blocked(version, compat):
    """Whether gh-aw refuses to start workflows of this release."""
    return version in (compat.get("blockedVersions") or []) or key(version) < key(compat.get("minimumVersion"))


def choose(releases, current, compat, refused, now):
    """(release or None, why)."""
    newer = [r for r in releases if not r.get("draft") and key(r["tag_name"]) > key(current)
             and not blocked(r["tag_name"], compat) and r["tag_name"] not in refused]
    stable = [r for r in newer if not r.get("prerelease")]
    if blocked(current, compat):
        pick = max(stable or newer, key=lambda r: key(r["tag_name"]), default=None)
        return (pick["tag_name"] if pick else None,
                f"gh-aw blocks {current}" + ("" if pick else " and no newer release is left to try"))
    old = [r for r in stable if now - _time(r["published_at"]) >= SOAK]
    pick = max(old, key=lambda r: key(r["tag_name"]), default=None)
    if pick:
        return pick["tag_name"], f"the newest stable release ({pick['published_at'][:10]})"
    held = [r["tag_name"] for r in releases if r["tag_name"] in refused and key(r["tag_name"]) > key(current)]
    why = f"{', '.join(held)} waits for its open issue" if held else \
        f"{max((r['tag_name'] for r in stable), key=key)} is younger than {SOAK.days} days" if stable else f"{current} is the newest stable one"
    return None, why


def refused_releases(issues):
    """Releases that did not pass: the ones with an open issue of this script, or with TRIES of them."""
    seen = {}
    for i in issues:
        m = re.match(r"^\[toolchain\] gh-aw (v[\d.]+): ", i.get("title") or "")
        if m and (i.get("user") or {}).get("login") == wc.BOT and not i.get("pull_request"):
            seen.setdefault(m[1], []).append(i.get("state"))
    return {v for v, states in seen.items() if "open" in states or len(states) >= TRIES}


def last_move():
    """(from, to, commit, when) of the last move on main, or None."""
    out = wc.git("log", "-1", f"--grep=^{TRAILER}: v", "--format=%H %cI%n%B", "origin/main").strip()
    m = MOVE.search(out)
    if not m:
        return None
    sha, when = out.splitlines()[0].split()
    return m[1], m[2], sha, _time(when)


def broken_since(repo, when, get=None):
    """(agents that only failed since `when` and not because of their model, agents with a good run since)."""
    af, ar = readers()
    get = get or ar.gh
    bad, good = [], []
    since = when.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ").replace(":", "%3A")
    for w in ar.agents(repo):
        runs = [r for r in get(f"repos/{repo}/actions/workflows/{w['id']}/runs?branch=main&status=completed&per_page=20"
                               f"&created=%3E%3D{since}")["workflow_runs"] if r.get("conclusion") not in af.NEUTRAL]
        if any(r.get("conclusion") == "success" for r in runs):
            good.append(w["name"])
        elif runs:
            jobs = get(f"repos/{repo}/actions/runs/{runs[0]['id']}/attempts/{runs[0].get('run_attempt') or 1}/jobs?per_page=100")["jobs"]
            ar.explain(repo, jobs)
            if ar.trouble(ar.agent_log(repo, jobs), af.unfinished(jobs)) is None:
                bad.append(w["name"])
    return bad, good


def plan(repo, wanted, now, out=print):
    """The release to move to ('' when none); prints why."""
    current = in_use()
    if wanted:
        if not RELEASE.match(wanted):
            raise RuntimeError(f"{wanted!r} is no release of gh-aw (vMAJOR.MINOR.PATCH)")
        out(f"gh-aw {current} -> {wanted}: asked for")
        return wanted if wanted != current else ""
    move = last_move()
    if move and move[1] == current and key(move[1]) > key(move[0]) and now - move[3] <= WATCH:
        bad, good = broken_since(repo, move[3])
        out(f"since the move to {current} on {move[3]:%Y-%m-%d}: {len(good)} agents ran well, {len(bad)} only failed, the model not the cause")
        if len(bad) >= BROKEN and len(bad) > len(good):
            out(f"going back to {move[0]}: since the move {', '.join(bad)} only failed")
            return move[0]
    releases = wc.gh_api("repos/github/gh-aw/releases?per_page=50") or []
    compat = json.loads(wc.sh("gh", "api", "-H", "Accept: application/vnd.github.raw+json", COMPAT, tries=4, only=wc.MOMENT))
    issues = wc.gh_items(f"repos/{repo}/issues?labels=agentic-workflows&state=all&per_page=100&since={(now - dt.timedelta(days=90)):%Y-%m-%d}T00:00:00Z")
    version, why = choose(releases, current, compat, refused_releases(issues), now)
    out(f"gh-aw {current}" + (f" -> {version}" if version else " stays") + f": {why}")
    if not version and blocked(current, compat):
        raise RuntimeError(f"gh-aw blocks {current}, so no agent starts, and no release is left to try")
    return version or ""


# ---------------------------------------------------------------- the new lock files

def move_plain(old, new, root="."):
    """The version in the plain files; the commit of gh-aw's actions comes from the pins gh-aw just wrote."""
    pins = json.loads(Path(root, ".github/aw/actions-lock.json").read_text(encoding="utf-8"))["entries"]
    sha = {name: pins[f"github/gh-aw-actions/{name}@{new}"]["sha"] for name in ("setup", "setup-cli")
           if f"github/gh-aw-actions/{name}@{new}" in pins}
    for name in PLAIN[2:]:
        p = Path(root, name)
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8")
        text = PIN.sub(lambda m: f"{m[1]}{sha[m[2]]}{m[3]}{new}" if m[2] in sha else m[0], text)
        text = re.sub(rf'(?m)^(\s*version: |\s*"gh-aw-version": "){re.escape(old)}\b', lambda m: m[1] + new, text)
        p.write_text(text, encoding="utf-8")


def facts(text):
    """What an agent's lock file lets it do."""
    def head(name):
        m = re.search(rf"^# gh-aw-{name}: (\{{.*\}})$", text, re.M)
        return json.loads(m[1]) if m else {}
    manifest, meta = head("manifest"), head("metadata")
    jobs = (yaml.load(text, Loader=yaml.BaseLoader) or {}).get("jobs") or {}
    writes = {f"{name}: {scope}" for name, job in jobs.items() for scope, v in
              (job["permissions"].items() if isinstance(job.get("permissions"), dict) else [(job.get("permissions"), "write")])
              if v == "write" and scope}
    domains = re.search(r'allowDomains\\*"\s*:\s*\[([^\]]*)\]', text)
    return {"compiler": meta.get("compiler_version"), "strict": meta.get("strict"),
            "engine": [meta.get(k) for k in ("agent_id", "agent_model", "detection_agent_id", "detection_agent_model")],
            "secrets": {s for s in manifest.get("secrets") or [] if not s.startswith("GH_AW_")},     # GH_AW_*: gh-aw's optional ones
            "actions": {a["repo"] for a in manifest.get("actions") or []}, "writes": writes,
            "keys": {name: len(re.findall(r"secrets\.NVIDIA_API_KEY\b", json.dumps(job))) for name, job in jobs.items()},
            "domains": set(re.findall(r"[\w*.-]+\.[a-z]{2,}", domains[1])) if domains else set()}


def compare(name, old, new, version):
    """(reasons not to take the new lock file, other differences) of one agent."""
    a, b = facts(old), facts(new)
    bad, notes = [], []
    if b["compiler"] != version:
        bad.append(f"{name} was not compiled by {version} ({b['compiler']})")
    if not b["strict"] and a["strict"]:
        bad.append(f"{name} is no longer strict")
    if a["engine"] != b["engine"]:
        bad.append(f"{name} would run on {b['engine']} instead of {a['engine']}")
    if a["secrets"] != b["secrets"]:
        bad.append(f"{name} would use the secrets {', '.join(sorted(b['secrets']))} instead of {', '.join(sorted(a['secrets']))}")
    lost = [j for j in ("agent", "detection") if a["keys"].get(j) and not b["keys"].get(j)]
    if lost:
        bad.append(f"the {' and '.join(lost)} job of {name} would run without the model's key")
    more = {w for w in b["writes"] - a["writes"]}
    if any(w.split(":")[0] in ("agent", "detection") for w in more):
        bad.append(f"{name} would get write access: {', '.join(sorted(more))}")
    elif more:
        notes.append(f"{name}: {', '.join(sorted(more))} (write)")
    if strangers := {r for r in b["actions"] - a["actions"] if r.split("/")[0] not in ("actions", "github")}:
        bad.append(f"{name} would run actions of others: {', '.join(sorted(strangers))}")
    if wider := b["domains"] - a["domains"]:
        notes.append(f"{name} may also reach {', '.join(sorted(wider))}")
    return bad, notes


def envelope(base, version, read=None):
    """Compare the lock files of the working tree with the ones of `base`: (reasons against, notes)."""
    if yaml is None:
        return ["PyYAML is missing, so nothing can be compared"], []
    read = read or (lambda p: wc.git("show", f"{base}:{p}"))
    before = {p for p in wc.git("ls-tree", "-r", "--name-only", base, "--", f"{WF}/").splitlines() if p.endswith(".lock.yml")}
    after = {str(p) for p in WF.glob("*.lock.yml")}
    bad = [f"{Path(p).name} is {'gone' if p in before else 'new'}" for p in sorted(before ^ after)]
    notes = []
    for p in sorted(before & after):
        b, n = compare(Path(p).name.removesuffix(".lock.yml"), read(p), Path(p).read_text(encoding="utf-8"), version)
        bad += b
        notes += n
    return bad, notes


def strays(files, sources=False):
    """Changed files that a move has no business with."""
    return [f for f in files if not (re.match(r"^\.github/workflows/[a-z0-9-]+\.lock\.yml$", f) or f in PLAIN
                                     or (sources and re.match(r"^\.github/workflows/(shared/)?[a-z0-9-]+\.md$", f)))]


def message(old, new, why, notes):
    verb = "move the agents to" if key(new) > key(old) else "go back to"
    body = f"{verb[0].upper()}{verb[1:]} gh-aw {new}: {why}."
    if notes:
        body += "\n\nWhat else the compiler changed:\n" + "\n".join(f"- {n}" for n in notes[:20])
    return f"build(gh-aw): {verb} {new}\n\n{body}\n\n{TRAILER}: {old} -> {new}\n"


def build(version, out, why):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    wc.identity()
    old, base = in_use(), wc.git("rev-parse", "HEAD").strip()
    res = {"version": version, "from": old, "base": base, "why": why, "problems": [], "notes": [], "fixed": False}
    try:
        try:
            wc.sh("gh", "aw", "compile", "--no-check-update", tries=2)
        except RuntimeError as e:
            print(f"the sources do not compile as they are, so with gh-aw's fixes: {str(e)[-600:]}")
            wc.git("checkout", "-q", "--", ".")
            wc.sh("gh", "aw", "compile", "--fix", "--approve", "--no-check-update")
            res["fixed"] = True
        wc.sh("python3", "-I", "scripts/lock_patches.py")
        move_plain(old, version)
        res["problems"], res["notes"] = envelope(base, version)
    except (RuntimeError, KeyError, ValueError) as e:
        res["problems"] = [f"the agents do not compile: {str(e)[-1500:]}"]
    if not res["problems"]:
        wc.git("add", "-A", "--", ".github/")
        # `land` asks the same; asked here, a release with a file of its own gets one issue, not a canary and a red run every day
        res["problems"] = [f"{f} is no file of a move" for f in strays(wc.git("diff", "--cached", "--name-only").split(), res["fixed"])]
    if not res["problems"]:
        wc.git("commit", "-q", "-m", message(old, version, why, res["notes"]))
        wc.git("branch", "-f", "toolchain-move", "HEAD")
        wc.git("bundle", "create", str(out / "move.bundle"), "toolchain-move", f"^{base}")
    (out / "result.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "notes"}, ensure_ascii=False)[:3000])
    return res


# ---------------------------------------------------------------- the canary

def judge(jobs, log, detector_log):
    """(whether the canary's run is what a run of an agent should be, in words)."""
    af, _ = readers()
    ended = {j["name"]: j.get("conclusion") for j in jobs}
    broken = [f"{n}: {ended.get(n) or 'no such job'}" for n in CANARY_JOBS if ended.get(n) != "success"]
    if broken:
        return False, "\n".join([f"its jobs ended {', '.join(broken)}", *af.signal_lines(log)[-8:]])
    s = af.pi_session(log)
    if not s or not s["answers"] or "create_issue" not in s["outputs"]:
        seen = f"{s['answers']} answers, outputs: {', '.join(s['outputs']) or 'none'}" if s else "no session"
        return False, (f"it passed, but agent_failures.pi_session reads {seen} in its log: the retries, the health issues "
                       "and the Model keeper would work blind")
    if not VERDICT.search(detector_log):
        return False, "it passed, but its threat detector gave no verdict"
    return True, f"{s['answers']} answers, outputs: {', '.join(s['outputs'])}, the threat detector gave its verdict"


def canary(repo, ref, sleep=time.sleep):
    """Run the canary on `ref` and wait for its end: (passed, why, link)."""
    _, ar = readers()
    start = dt.datetime.now(dt.UTC)
    wc.sh("gh", "workflow", "run", CANARY, "-R", repo, "--ref", ref, tries=4)
    path = f"repos/{repo}/actions/workflows/{CANARY}/runs?branch={ref.replace('/', '%2F')}&event=workflow_dispatch&per_page=5"
    run = None
    while dt.datetime.now(dt.UTC) - start < CANARY_WAIT and not (run and run["status"] == "completed"):
        sleep(45)
        runs = [r for r in (wc.gh_api(path) or {}).get("workflow_runs", []) if _time(r["created_at"]) >= start - dt.timedelta(minutes=1)]
        run = runs[0] if runs else None
    if not run or run["status"] != "completed":
        return False, f"it did not end in {int(CANARY_WAIT.total_seconds() / 60)} minutes", run and run["html_url"]
    jobs = wc.gh_api(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
    return (*judge(jobs, ar.agent_log(repo, jobs), ar.job_log(repo, jobs, "detection")), run["html_url"])


def try_out(branch, run):
    """(`good`, `bad` or `unsure`, why) of a release, from up to three runs of the canary: `run(ref)`."""
    ok, why, link = run(branch)
    print(f"the canary on {branch}: {'passed' if ok else 'failed'}: {why} {link or ''}")
    if ok:
        return "good", why
    ok, main_why, main_link = run("main")
    print(f"the canary on main: {'passed' if ok else 'failed'}: {main_why} {main_link or ''}")
    if not ok:
        return "unsure", f"the canary fails on main too ({main_why.splitlines()[0]}; {main_link})"
    ok, why, link = run(branch)
    print(f"the canary on {branch} again: {'passed' if ok else 'failed'}: {why} {link or ''}")
    return ("good", why) if ok else ("bad", f"The canary failed twice on the branch and passed on main in between. The second time ({link}):\n\n"
                                            f"```text\n{why[:6000]}\n```")


def file_issue(repo, version, short, text):
    """One issue per release while it is open; it starts the process-doctor."""
    title = TITLE.format(version) + short
    if any((i.get("title") or "").startswith(TITLE.format(version)) for i in
           wc.gh_items(f"repos/{repo}/issues?labels=agentic-workflows&state=open&per_page=100")):
        print(f"{title}: its issue is open already")
        return
    wc.sh("gh", "issue", "create", "-R", repo, "--title", title, "--label", "agentic-workflows", "--body",
          f"{text}\n\nThe Toolchain keeper (`toolchain.yml`) leaves {version} alone while this issue is open. Closed, it tries the release "
          "again the next day (the third issue about one release ends the tries), and a newer stable release comes by itself. So: change "
          "in the repository what the release needs (a `workflow-change` issue for the agents' sources), then close this issue. When "
          f"nothing here can help, leave it open.\n\nRun: {wc.run_url()}", tries=4)
    if not wc.busy("process-doctor.lock.yml"):
        wc.sh("gh", "workflow", "run", "process-doctor.lock.yml", "-R", repo, check=False)
    print(f"::warning::{title}")


def result(folder):
    res = json.loads(Path(folder, "result.json").read_text(encoding="utf-8"))
    if not (RELEASE.match(res["from"]) and RELEASE.match(res["version"])):
        raise RuntimeError("the result names no release")
    return res, key(res["version"]) < key(res["from"])


def attempt(repo, folder, tests, run=None):
    """Whether the move may land: `good`, or `bad`. Raises when nothing could be decided, so that the run is
    red: agent-health opens an issue when that happens twice in a row."""
    res, back = result(folder)
    old, new = res["from"], res["version"]
    problems = res["problems"] + ([] if tests == "success" or res["problems"] else ["the tests of the repository fail with it (the step «Test» of the run below)"])
    if back:
        if problems:
            raise RuntimeError(f"cannot go back to {new}: {'; '.join(problems)[:900]}")
        file_issue(repo, old, "the agents broke with it", f"After the move to {old} at least {BROKEN} agents only failed, with no model to blame, "
                   f"so the Toolchain keeper goes back to {new}. Find the cause in their runs since the move.")
        return "good"                # it ran here for weeks
    if problems:
        file_issue(repo, new, "it does not fit the agents", "The release was compiled against the agents and is not taken:\n\n"
                   + "\n".join(f"- {p}" for p in problems[:20])[:20000])
        return "bad"
    verdict, why = try_out(f"toolchain/{new}", run or (lambda ref: canary(repo, ref)))
    if verdict == "unsure":
        raise RuntimeError(f"nothing is decided about gh-aw {new}: {why}. The next run tries again")
    if verdict == "bad":
        file_issue(repo, new, "the canary does not pass", why)
    return verdict


# ---------------------------------------------------------------- with the deploy key

def deploy(repo, folder):
    """The move as a local ref, the deploy remote ready."""
    wc.identity()
    wc.git("remote", "add", "deploy", f"git@github.com:{repo}.git", check=False)
    wc.git("fetch", "-q", "origin", "main")
    wc.git("fetch", "-q", str(Path(folder, "move.bundle")), "+refs/heads/toolchain-move:refs/remotes/toolchain/move")
    return "refs/remotes/toolchain/move"


def push_branch(repo, folder):
    res, back = result(folder)
    if res["problems"] or back:
        print("no branch to push")
        return
    ok, err = wc.push(deploy(repo, folder), f"toolchain/{res['version']}", force=True)
    if not ok:
        raise RuntimeError(f"the push of the branch failed: {err[-300:]}")


def land(repo, folder):
    """Rebase the move onto the newest main, compare it again and push it."""
    res, _ = result(folder)
    ref, err = deploy(repo, folder), ""
    for _ in range(3):
        wc.git("fetch", "-q", "origin", "main")
        wc.git("checkout", "-q", "-B", "land", ref)
        if subprocess.run(["git", "rebase", "-q", "origin/main"], capture_output=True).returncode:
            wc.git("rebase", "--abort", check=False)
            raise RuntimeError("main changed the same lines meanwhile; the next run tries again")
        problems, _ = envelope("origin/main", res["version"])
        files = wc.git("diff", "--name-only", "origin/main", "HEAD").split()
        problems += [f"{f} is no file of a move" for f in strays(files, res["fixed"])]
        if problems:
            raise RuntimeError(f"after the rebase: {'; '.join(problems)[:900]}")
        ok, err = wc.push("HEAD", "main")
        if ok:
            print(f"the agents run on gh-aw {res['version']}")
            return
    raise RuntimeError(f"the push to main failed: {err[-300:]}")


def drop_branch(repo, folder):
    res, back = result(folder)
    if not back and not res["problems"]:
        deploy(repo, folder)
        wc.git("push", "-q", "deploy", "--delete", f"toolchain/{res['version']}", check=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--version", default="")
    p.add_argument("--output", help="where to write version= and why= (GITHUB_OUTPUT)")
    b = sub.add_parser("build")
    b.add_argument("--version", required=True)
    b.add_argument("--why", default="asked for")
    b.add_argument("--out", required=True)
    for name in ("push", "try", "land", "drop"):
        c = sub.add_parser(name)
        c.add_argument("--dir", required=True)
        if name == "try":
            c.add_argument("--tests", default="success", help="how the step «Test» ended")
            c.add_argument("--output", help="where to write verdict= (GITHUB_OUTPUT)")
    a = ap.parse_args(argv)
    repo = os.environ.get("GITHUB_REPOSITORY", "casper-assistant-ai/alerty-pl")
    said = {}
    if a.cmd == "plan":
        words = []
        said["version"] = plan(repo, a.version.strip(), dt.datetime.now(dt.UTC), lambda s: (words.append(s), print(s)))
        said["why"] = words[-1].split(": ", 1)[-1]
    elif a.cmd == "build":
        build(a.version, a.out, a.why)
    elif a.cmd == "try":
        said["verdict"] = attempt(repo, a.dir, a.tests)
    else:
        {"push": push_branch, "land": land, "drop": drop_branch}[a.cmd](repo, a.dir)
    if said and a.output:
        with open(a.output, "a", encoding="utf-8") as f:
            f.writelines(f"{k}={v}\n" for k, v in said.items())
    return 0


if __name__ == "__main__":
    sys.exit(main())
