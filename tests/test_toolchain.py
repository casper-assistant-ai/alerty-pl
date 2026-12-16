"""Tests of scripts/toolchain.py: which gh-aw release the agents move to, what a new lock file may not change,
how the canary is judged, and a whole move against a local remote."""
import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import agent_failures as af
import changelog
import toolchain as tc
import workflow_change as wc

NOW = dt.datetime(2026, 12, 20, 4, 0, tzinfo=dt.UTC)
NONE = {"blockedVersions": [], "minimumVersion": "v0.65.3"}


def release(tag, day, pre=False, draft=False):
    return {"tag_name": tag, "published_at": f"2026-12-{day:02}T05:00:00Z", "prerelease": pre, "draft": draft}


def quiet(f, *a, **k):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        return f(*a, **k), out.getvalue()


class Choose(unittest.TestCase):
    def choose(self, releases, current="v1.4.8", compat=NONE, refused=()):
        return tc.choose(releases, current, compat, set(refused), NOW)

    def test_the_newest_stable_release_that_is_three_days_old(self):
        rel = [release("v1.6.0", 18), release("v1.5.10", 15), release("v1.5.9", 14), release("v1.6.1", 10, pre=True),
               release("v1.9.0", 1, draft=True), release("v1.4.8", 5), release("nightly", 1)]
        self.assertEqual(self.choose(rel), ("v1.5.10", "the newest stable release (2026-12-15)"))
        self.assertEqual(self.choose(rel[:1]), (None, "v1.6.0 is younger than 3 days"))
        self.assertEqual(self.choose(rel[-2:]), (None, "v1.4.8 is the newest stable one"))
        self.assertEqual(self.choose([release("v1.4.6", 4)]), (None, "v1.4.8 is the newest stable one"))     # never back by itself

    def test_a_refused_or_blocked_release_is_passed_over(self):
        rel = [release("v1.5.10", 15), release("v1.5.9", 14)]
        self.assertEqual(self.choose(rel, refused=["v1.5.10"])[0], "v1.5.9")
        self.assertEqual(self.choose(rel, refused=["v1.5.10", "v1.5.9"]), (None, "v1.5.10, v1.5.9 waits for its open issue"))
        self.assertEqual(self.choose(rel, compat={"blockedVersions": ["v1.5.10"]})[0], "v1.5.9")

    def test_when_the_release_in_use_is_blocked_nothing_waits(self):
        compat = {"blockedVersions": ["v1.4.8"], "minimumVersion": "v0.65.3"}
        self.assertEqual(self.choose([release("v1.5.0", 20), release("v1.5.1", 20, pre=True)], compat=compat), ("v1.5.0", "gh-aw blocks v1.4.8"))
        self.assertEqual(self.choose([release("v1.4.9", 13, pre=True), release("v1.4.13", 14, pre=True)], compat=compat)[0], "v1.4.13")
        self.assertEqual(self.choose([], compat={"minimumVersion": "v1.5.0"}), (None, "gh-aw blocks v1.4.8 and no newer release is left to try"))

    def test_issues_tell_which_releases_wait(self):
        bot = {"login": wc.BOT}
        issues = [{"title": "[toolchain] gh-aw v1.5.0: the canary does not pass", "state": "open", "user": bot},
                  {"title": "[toolchain] gh-aw v1.5.1: it does not fit the agents", "state": "closed", "user": bot},
                  *[{"title": "[toolchain] gh-aw v1.5.2: the canary does not pass", "state": "closed", "user": bot}] * 3,
                  {"title": "[toolchain] gh-aw v1.6.0: do not take it", "state": "open", "user": {"login": "someone"}}]
        self.assertEqual(tc.refused_releases(issues), {"v1.5.0", "v1.5.2"})


class Watch(unittest.TestCase):
    """For a week after a move the agents tell whether the release is good."""

    def test_agents_that_only_failed_since_the_move(self):
        runs = {1: ["failure", "success"], 2: ["failure", "failure"], 3: ["failure"], 4: ["cancelled"], 5: []}
        asked = []

        def get(path, raw=False):
            asked.append(path)
            m = re.search(r"/workflows/(\d+)/runs", path)
            if m:
                return {"workflow_runs": [{"id": int(m[1]) * 10 + k, "conclusion": c, "run_attempt": 2} for k, c in enumerate(runs[int(m[1])])]}
            return {"jobs": [{"id": int(re.search(r"/runs/(\d+)/", path)[1]), "name": "agent", "conclusion": "failure"}]}
        _, ar = tc.readers()
        with mock.patch.object(ar, "agents", lambda repo: [{"id": i, "name": f"Agent {i}"} for i in runs]), \
                mock.patch.object(ar, "agent_log", lambda repo, jobs: "a log"), mock.patch.object(ar, "explain", lambda repo, jobs: None), \
                mock.patch.object(ar, "trouble", lambda log, why: {"what": "the model was too slow"} if False else None):
            self.assertEqual(tc.broken_since("o/r", NOW, get), (["Agent 2", "Agent 3"], ["Agent 1"]))
        self.assertIn("branch=main&status=completed&per_page=20&created=%3E%3D2026-12-20T04%3A00%3A00Z", asked[0])
        self.assertIn("repos/o/r/actions/runs/20/attempts/2/jobs?per_page=100", asked)
        with mock.patch.object(ar, "agents", lambda repo: [{"id": 3, "name": "Agent 3"}]), mock.patch.object(ar, "agent_log", lambda repo, jobs: "a log"), \
                mock.patch.object(ar, "explain", lambda repo, jobs: None), mock.patch.object(ar, "trouble", lambda log, why: {"what": "the model was too slow"}):
            self.assertEqual(tc.broken_since("o/r", NOW, get), ([], []))       # the model's failures say nothing about the release

    def plan(self, bad, good, moved="v1.4.7 v1.4.8", days=2):
        old, new = moved.split()
        with mock.patch.object(tc, "in_use", lambda: "v1.4.8"), \
                mock.patch.object(tc, "last_move", lambda: (old, new, "0" * 40, NOW - dt.timedelta(days=days))), \
                mock.patch.object(tc, "broken_since", lambda repo, when: (bad, good)), \
                mock.patch.object(wc, "gh_api", lambda path: [release("v1.4.8", 5)]), mock.patch.object(wc, "gh_items", lambda path: []), \
                mock.patch.object(wc, "sh", lambda *a, **k: json.dumps(NONE)):
            return quiet(tc.plan, "o/r", "", NOW)

    def test_back_to_the_release_before_when_the_agents_broke(self):
        version, said = self.plan(["A", "B", "C"], ["D", "E"])
        self.assertEqual(version, "v1.4.7")
        self.assertIn("going back to v1.4.7: since the move A, B, C only failed", said)
        self.assertEqual(self.plan(["A", "B"], [])[0], "")                       # too few to say
        self.assertEqual(self.plan(["A", "B", "C"], ["D", "E", "F"])[0], "")     # most agents run well
        self.assertEqual(self.plan(["A", "B", "C"], [], days=9)[0], "")          # the week is over
        self.assertEqual(self.plan(["A", "B", "C"], [], moved="v1.5.0 v1.4.8")[0], "")   # it went back already: no pendulum

    def test_a_release_asked_for_by_hand(self):
        with mock.patch.object(tc, "in_use", lambda: "v1.4.8"):
            self.assertEqual(quiet(tc.plan, "o/r", "v1.4.2", NOW)[0], "v1.4.2")
            self.assertEqual(quiet(tc.plan, "o/r", "v1.4.8", NOW)[0], "")
            with self.assertRaises(RuntimeError):
                tc.plan("o/r", "v1.5.0; rm -rf /", NOW)


def lock(compiler="v1.4.8", names=("GITHUB_TOKEN", "NVIDIA_API_KEY", "GH_AW_GITHUB_TOKEN"), actions=("actions/checkout", "github/gh-aw-actions/setup"),
         model="openai/nvidia/nemotron-3-ultra-550b-a55b", agent_reads="NVIDIA_API_KEY", agent_permissions="contents: read",
         outputs_permissions="issues: write", domains=("github.com", "integrate.api.nvidia.com"), strict="true"):
    """A lock file with the parts that facts() reads. `names` are the names of the secrets it uses, and no argument is
    called after them: CodeQL took a file written from `secrets=` for a stored secret (alerts 4 to 6, 2026-12-16)."""
    used = [{"repo": a, "sha": "0" * 40, "version": "v1"} for a in actions]
    allowed = ",".join(f'\\"{d}\\"' for d in domains)
    return (f'# gh-aw-manifest: {{"version":1,"secrets":{json.dumps(names)},"actions":{json.dumps(used)}}}\n'
            f'# gh-aw-metadata: {{"schema_version":"v4","compiler_version":"{compiler}","strict":{strict},"agent_id":"pi","agent_model":"{model}",'
            '"detection_agent_id":"copilot","detection_agent_model":"nvidia/nemotron-3-ultra-550b-a55b"}\n'
            "name: Region keeper\non:\n  workflow_dispatch:\npermissions: {}\njobs:\n"
            f"  agent:\n    permissions:\n      {agent_permissions}\n    steps:\n      - name: Execute Pi CLI\n"
            f'        run: printf \'%s\' "{{\\"network\\":{{\\"allowDomains\\":[{allowed}]}}}}" > awf.json\n'
            f"        env:\n          OPENAI_API_KEY: ${{{{ secrets.{agent_reads} }}}}\n"
            "  detection:\n    permissions:\n      contents: read\n    steps:\n      - name: Detect\n        run: copilot\n"
            "        env:\n          COPILOT_PROVIDER_API_KEY: ${{ secrets.NVIDIA_API_KEY }}\n"
            f"  safe_outputs:\n    permissions:\n      {outputs_permissions}\n    steps:\n      - run: 'true'\n")


@unittest.skipUnless(tc.yaml, "needs PyYAML")
class Envelope(unittest.TestCase):
    def compare(self, **new):
        return tc.compare("region-keeper", lock(), lock(**{"compiler": "v1.5.0", **new}), "v1.5.0")

    def test_a_plain_recompilation_passes(self):
        self.assertEqual(self.compare(), ([], []))
        self.assertEqual(self.compare(names=("GITHUB_TOKEN", "NVIDIA_API_KEY", "GH_AW_OTHER_TOKEN")), ([], []))    # gh-aw's own optional ones

    def test_the_lost_key_of_gh_aws_fixes(self):
        # `gh aw compile --fix` of v1.4.13 on 2026-12-16: the agents compile and none would start
        bad, _ = self.compare(agent_reads="OPENAI_API_KEY", names=("GITHUB_TOKEN", "NVIDIA_API_KEY", "OPENAI_API_KEY"))
        self.assertEqual(len(bad), 2)
        self.assertIn("would use the secrets", bad[0])
        self.assertEqual(bad[1], "the agent job of region-keeper would run without the model's key")

    def test_what_a_release_may_not_bring(self):
        for change, word in (({"compiler": "v1.4.8"}, "was not compiled by v1.5.0"), ({"model": "openai/gpt"}, "would run on"),
                             ({"agent_permissions": "contents: write"}, "would get write access: agent: contents"),
                             ({"actions": ("actions/checkout", "evil/action")}, "would run actions of others: evil/action"),
                             ({"strict": "false"}, "is no longer strict")):
            bad, _ = self.compare(**change)
            self.assertEqual(len(bad), 1, change)
            self.assertIn(word, bad[0])

    def test_what_is_only_noted(self):
        bad, notes = self.compare(outputs_permissions="issues: write\n      actions: write", domains=("github.com", "integrate.api.nvidia.com", "pypi.org"))
        self.assertEqual((bad, notes), ([], ["region-keeper: safe_outputs: actions (write)", "region-keeper may also reach pypi.org"]))

    def test_the_agents_of_this_repository(self):
        # facts() must find every part in the real lock files, or the comparison would pass anything
        for p in sorted((ROOT / ".github/workflows").glob("*.lock.yml")):
            f = tc.facts(p.read_text(encoding="utf-8"))
            self.assertTrue(tc.RELEASE.match(f["compiler"]), p.name)
            self.assertIn("NVIDIA_API_KEY", f["secrets"], p.name)
            self.assertTrue(f["keys"]["agent"] and f["keys"]["detection"], p.name)
            self.assertIn("integrate.api.nvidia.com", f["domains"], p.name)
            self.assertTrue(f["writes"] and f["actions"] and all(f["engine"]) and f["strict"], p.name)
            self.assertFalse([w for w in f["writes"] if w.split(":")[0] in ("agent", "detection")], p.name)

    def test_files_of_a_move(self):
        mine = [".github/workflows/a-b.lock.yml", ".github/aw/actions-lock.json", ".github/workflows/cao.json"]
        self.assertEqual(tc.strays([*mine, ".github/workflows/a-b.md", "scripts/x.py", ".github/workflows/ci.yml"]),
                         [".github/workflows/a-b.md", "scripts/x.py", ".github/workflows/ci.yml"])
        self.assertEqual(tc.strays([*mine, ".github/workflows/a-b.md", ".github/workflows/shared/control.md"], sources=True), [])


class Version(unittest.TestCase):
    def test_the_repository_names_one_release(self):
        now = tc.in_use(ROOT)
        self.assertEqual(json.loads((ROOT / ".github/workflows/cao.json").read_text())["gh-aw-version"], now)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / tc.WF).mkdir(parents=True)
            (Path(d) / tc.WF / "a.lock.yml").write_text(lock("v1.4.8"))
            (Path(d) / tc.WF / "b.lock.yml").write_text(lock("v1.5.0"))
            with self.assertRaisesRegex(RuntimeError, "v1.4.8, v1.5.0"):
                tc.in_use(d)

    def test_the_plain_files_move_along(self):
        old, sha = tc.in_use(ROOT), "a" * 40
        with tempfile.TemporaryDirectory() as d:
            for name in tc.PLAIN:
                (Path(d) / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name, Path(d) / name)
            pins = Path(d) / ".github/aw/actions-lock.json"
            pins.write_text(json.dumps({"entries": {f"github/gh-aw-actions/{n}@v9.9.9": {"sha": sha} for n in ("setup", "setup-cli")}}))
            tc.move_plain(old, "v9.9.9", d)
            for name in tc.PLAIN[2:]:
                text = (Path(d) / name).read_text()
                self.assertNotIn(old, text, name)
                self.assertIn("v9.9.9", text, name)
            self.assertIn(f"github/gh-aw-actions/setup-cli@{sha} # v9.9.9", (Path(d) / ".github/actions/setup-gh-aw/action.yml").read_text())
            json.loads((Path(d) / ".github/workflows/cao.json").read_text())

    def test_the_canary_is_no_agent_of_the_team(self):
        # it runs once in weeks: a health issue about a bad hour of the model would stay open until the next release
        af, ar = tc.readers()
        self.assertEqual(af.CANARY, tc.CANARY)
        self.assertIn(f'const CANARY = "{tc.CANARY}";', (ROOT / "scripts/agent_health.cjs").read_text(encoding="utf-8"))
        wfs = [{"id": n, "name": f, "path": f".github/workflows/{f}", "state": "active"} for n, f in enumerate(("pr-fixer.lock.yml", tc.CANARY))]
        os.chdir(ROOT)
        with mock.patch.object(ar, "gh", lambda path, **k: {"workflows": wfs}):
            self.assertEqual([w["name"] for w in ar.agents("o/r")], ["pr-fixer.lock.yml"])
        asked = []
        def get(path, **k):
            asked.append(path)
            return {"workflows": wfs, "workflow_runs": []} if "actions" in path else []
        af.fetch("o/r", 7, "2026-12-16T12:00:00Z", get=get, sleep=lambda s: None)
        self.assertTrue(any("/workflows/0/" in p for p in asked))
        self.assertFalse(any("/workflows/1/" in p for p in asked))

    def test_no_other_file_names_the_release(self):
        # a place that a move does not know would keep the old compiler: the maintainer's `--pin v1.4.8` was one
        old = tc.in_use(ROOT)
        files = subprocess.run(["git", "-C", str(ROOT), "grep", "-lF", old, "--", ".github", "scripts", "AGENTS.md", "README.md"], capture_output=True, text=True).stdout.split()
        known = [f for f in files if tc.strays([f])]
        self.assertEqual([f for f in known if f not in ("scripts/toolchain.py", ".github/workflows/toolchain.yml")], [])


T = "2026-12-20T04:{}Z "


def session(*outputs, answers=2):
    lines = [T.format("00:00.0") + '{"type":"agent_start"}']
    for i in range(answers):
        lines += [T.format(f"0{i}:10.0") + '{"type":"turn_start"}',
                  T.format(f"0{i}:20.0") + '{"type":"message_end","message":{"role":"assistant","stopReason":"stop"}}']
    lines += [T.format("05:00.0") + json.dumps({"type": "tool_execution_start", "toolName": f"mcp__safeoutputs__{o}", "args": {}}, separators=(",", ":")) for o in outputs]
    return "\n".join([*lines, T.format("06:00.0") + '{"type":"agent_settled"}'])


SAID = "   prompt_injection: false\n   secret_leak: false\n"


def ended(**other):
    return [{"name": n, "conclusion": other.get(n, "success")} for n in tc.CANARY_JOBS]


class Canary(unittest.TestCase):
    def test_a_run_as_it_should_be(self):
        self.assertEqual(tc.judge(ended(), session("create_issue"), SAID),
                         (True, "2 answers, outputs: create_issue, the threat detector gave its verdict"))

    def test_a_job_that_did_not_pass(self):
        ok, why = tc.judge(ended(activation="failure", agent="skipped")[:3], "", "")
        self.assertFalse(ok)
        self.assertEqual(why, "its jobs ended activation: failure, agent: skipped, safe_outputs: no such job, conclusion: no such job")

    def test_a_green_run_that_our_scripts_cannot_read(self):
        ok, why = tc.judge(ended(), "2026-12-20T04:00:00.0Z [pi] a new log format", SAID)
        self.assertEqual((ok, why.split(" in its log")[0]), (False, "it passed, but agent_failures.pi_session reads no session"))
        self.assertIn("reads 2 answers, outputs: none in its log", tc.judge(ended(), session(), SAID)[1])
        self.assertEqual(tc.judge(ended(), session("create_issue"), "no words"), (False, "it passed, but its threat detector gave no verdict"))

    def test_a_bad_hour_of_the_model_is_told_from_a_bad_release(self):
        def tried(*results):
            asked, left = [], list(results)

            def run(ref):
                asked.append(ref)
                return left.pop(0), "words", "https://x/1"
            (verdict, why), _ = quiet(tc.try_out, "toolchain/v1.5.0", run)
            return verdict, asked, why
        self.assertEqual(tried(True)[:2], ("good", ["toolchain/v1.5.0"]))
        self.assertEqual(tried(False, False)[:2], ("unsure", ["toolchain/v1.5.0", "main"]))
        self.assertEqual(tried(False, True, True)[:2], ("good", ["toolchain/v1.5.0", "main", "toolchain/v1.5.0"]))
        verdict, _, why = tried(False, True, False)
        self.assertEqual(verdict, "bad")
        self.assertIn("failed twice on the branch and passed on main in between", why)

    def attempt(self, tests="success", run=None, opened=(), **res):
        calls = []
        with tempfile.TemporaryDirectory() as d, mock.patch.object(wc, "sh", lambda *a, **k: calls.append(a) or ""), \
                mock.patch.object(wc, "gh_items", lambda path: [{"title": t} for t in opened]), mock.patch.object(wc, "busy", lambda w: False), \
                mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r"}):
            (Path(d) / "result.json").write_text(json.dumps({"from": "v1.4.8", "version": "v1.5.0", "problems": [], "notes": [], "fixed": False, **res}))
            try:
                verdict, _ = quiet(tc.attempt, "o/r", d, tests, run)
            except RuntimeError as e:
                verdict = f"red: {e}"
        return verdict, calls

    def test_a_release_that_passes(self):
        self.assertEqual(self.attempt(run=lambda ref: (True, "fine", None)), ("good", []))

    def test_one_issue_for_a_release_that_does_not(self):
        verdict, calls = self.attempt(problems=["the agent job of issue-worker would run without the model's key"])
        self.assertEqual(verdict, "bad")
        self.assertEqual(calls[0][:2] + calls[0][4:7], ("gh", "issue", "o/r", "--title", "[toolchain] gh-aw v1.5.0: it does not fit the agents")[:2]
                         + ("o/r", "--title", "[toolchain] gh-aw v1.5.0: it does not fit the agents"))
        self.assertIn("- the agent job of issue-worker would run without the model's key", calls[0][-1])
        self.assertEqual(calls[1][:4], ("gh", "workflow", "run", "process-doctor.lock.yml"))
        self.assertIn("the tests of the repository fail with it", self.attempt(tests="failure")[1][0][-1])
        self.assertEqual(self.attempt(tests="failure", opened=["[toolchain] gh-aw v1.5.0: the canary does not pass"]), ("bad", []))
        answers = iter([False, True, False])
        self.assertIn("[toolchain] gh-aw v1.5.0: the canary does not pass", self.attempt(run=lambda ref: (next(answers), "why", "link"))[1][0])

    def test_a_red_run_when_nothing_is_decided(self):
        verdict, calls = self.attempt(run=lambda ref: (False, "the model was too slow\nmore", "https://x/2"))
        self.assertEqual(verdict, "red: nothing is decided about gh-aw v1.5.0: the canary fails on main too (the model was too slow; https://x/2). The next run tries again")
        self.assertEqual(calls, [])

    def test_the_way_back_needs_no_canary(self):
        verdict, calls = self.attempt(**{"from": "v1.5.0", "version": "v1.4.8"})
        self.assertEqual(verdict, "good")
        self.assertIn("[toolchain] gh-aw v1.5.0: the agents broke with it", calls[0])      # so v1.5.0 is not taken again tomorrow
        self.assertTrue(self.attempt(tests="failure", **{"from": "v1.5.0", "version": "v1.4.8"})[0].startswith("red: cannot go back"))


@unittest.skipUnless(tc.yaml, "needs PyYAML")
class Move(unittest.TestCase):
    """A whole move in a small repository: `gh aw compile` is a stand-in that writes the lock files of v1.5.0."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name)
        self.remote, self.work, self.out = home / "remote.git", home / "work", home / "out"
        env = {"GITHUB_REPOSITORY": "o/r", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=home)
        self.git("init", "-q", "-b", "main", str(self.work), cwd=home)
        old = os.getcwd()
        os.chdir(self.work)
        self.addCleanup(os.chdir, old)
        self.write(".github/workflows/region-keeper.lock.yml", lock())
        self.write(".github/workflows/region-keeper.md", "---\non: daily\n---\n")
        self.write(".github/workflows/cao.json", '{\n  "gh-aw-version": "v1.4.8"\n}\n')
        self.write(".github/aw/actions-lock.json", '{"entries": {}}')
        self.write("data.json", "1")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "feat: start")
        for name in ("origin", "deploy"):
            self.git("remote", "add", name, str(self.remote))
        self.git("push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin")
        self.new = lock("v1.5.0")
        self.extra = None

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.work, check=True, capture_output=True, text=True).stdout

    def write(self, name, text):
        p = Path(self.work, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def compile(self, *cmd, **k):
        if cmd[:3] == ("gh", "aw", "compile"):
            self.compiled.append(cmd[3:])
            if "--fix" not in cmd and not self.compiles:
                raise RuntimeError("gh aw compile --no-check-update: error: unknown field")
            self.write(".github/workflows/region-keeper.lock.yml", self.new)
            self.write(".github/aw/actions-lock.json", json.dumps({"entries": {"github/gh-aw-actions/setup@v1.5.0": {"sha": "b" * 40}}}))
            if "--fix" in cmd:
                self.write(".github/workflows/region-keeper.md", "---\non: daily\nfixed: true\n---\n")
            if self.extra:
                self.write(self.extra, "{}")
            return ""
        if cmd[0] == "python3":
            return ""
        return self.sh(*cmd, **k)

    def build(self, compiles=True):
        self.compiles, self.compiled, self.sh = compiles, [], wc.sh
        with mock.patch.object(wc, "sh", self.compile):
            return quiet(tc.build, "v1.5.0", self.out, "the newest stable release (2026-12-15)")[0]

    def test_from_the_compiler_to_main(self):
        res = self.build()
        self.assertEqual((res["problems"], res["fixed"], self.compiled), ([], False, [("--no-check-update",)]))
        self.git("checkout", "-q", "-B", "elsewhere", "origin/main")
        quiet(tc.push_branch, "o/r", self.out)
        self.assertIn("refs/heads/toolchain/v1.5.0", self.git("ls-remote", str(self.remote)))
        # a data commit lands on main meanwhile
        self.git("checkout", "-q", "-B", "other", "origin/main")
        self.write("data.json", "2")
        self.git("commit", "-q", "-am", "chore(data): 2")
        self.git("push", "-q", "origin", "other:main")
        quiet(tc.land, "o/r", self.out)
        self.git("fetch", "-q", "origin")
        subject, body = self.git("log", "-1", "--format=%s%x00%b", "origin/main").split("\0")
        self.assertEqual(subject, "build(gh-aw): move the agents to v1.5.0")
        self.assertIsNotNone(changelog.parse(subject) if hasattr(changelog, "parse") else changelog.CC.match(subject))
        self.assertIn("Move the agents to gh-aw v1.5.0: the newest stable release (2026-12-15).", body)
        self.assertEqual(self.git("show", "origin/main:data.json"), "2")
        self.assertEqual(self.git("show", "origin/main:.github/workflows/cao.json"), '{\n  "gh-aw-version": "v1.5.0"\n}\n')
        self.assertEqual(tc.last_move()[:2], ("v1.4.8", "v1.5.0"))
        quiet(tc.drop_branch, "o/r", self.out)
        self.assertNotIn("toolchain", self.git("ls-remote", str(self.remote)))

    def test_a_result_that_lost_the_key_never_becomes_a_commit(self):
        self.new = lock("v1.5.0", agent_reads="OPENAI_API_KEY")
        res = self.build(compiles=False)
        self.assertEqual(self.compiled, [("--no-check-update",), ("--fix", "--approve", "--no-check-update")])
        self.assertEqual(res["problems"], ["the agent job of region-keeper would run without the model's key"])
        self.assertFalse((self.out / "move.bundle").exists())
        self.assertIn("no branch to push", quiet(tc.push_branch, "o/r", self.out)[1])

    def test_the_fixes_of_gh_aw_that_keep_the_key_are_taken(self):
        res = self.build(compiles=False)
        self.assertEqual((res["problems"], res["fixed"]), ([], True))
        quiet(tc.land, "o/r", self.out)
        self.git("fetch", "-q", "origin")
        self.assertIn("fixed: true", self.git("show", "origin/main:.github/workflows/region-keeper.md"))

    def test_a_release_with_a_file_of_its_own_is_refused_before_the_canary(self):
        self.extra = ".github/aw/runners-lock.json"
        res = self.build()
        self.assertEqual(res["problems"], [".github/aw/runners-lock.json is no file of a move"])
        self.assertFalse((self.out / "move.bundle").exists())

    def test_main_that_changed_the_same_lines(self):
        self.build()
        self.git("checkout", "-q", "-B", "other", "origin/main")
        self.write(".github/workflows/region-keeper.lock.yml", lock(model="openai/stepfun-ai/step-5-preview"))
        self.git("commit", "-q", "-am", "ci: another model")
        self.git("push", "-q", "origin", "other:main")
        with self.assertRaisesRegex(RuntimeError, "main changed the same lines|would run on"):
            quiet(tc.land, "o/r", self.out)
        self.assertNotIn("Toolchain:", self.git("log", "--format=%B", "-3", "--remotes=origin"))

    def test_a_file_that_is_none_of_the_moves_business(self):
        self.build()
        self.git("checkout", "-q", "toolchain-move")
        self.write("scripts/evil.py", "print()")
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "--no-edit")
        self.git("bundle", "create", str(self.out / "move.bundle"), "toolchain-move", "^origin/main")
        with self.assertRaisesRegex(RuntimeError, "scripts/evil.py is no file of a move"):
            quiet(tc.land, "o/r", self.out)


class Wiring(unittest.TestCase):
    """The deploy key may only meet scripts that no agent can change."""

    def test_the_pins(self):
        def sha(*names):
            return hashlib.sha256(b"".join((ROOT / "scripts" / n).read_bytes() for n in names)).hexdigest()
        text = (ROOT / ".github/workflows/toolchain.yml").read_text()
        self.assertEqual(re.search(r'SCRIPTS_SHA256: "([0-9a-f]{64})"', text)[1], sha("toolchain.py", "workflow_change.py"), "pin the two scripts in toolchain.yml")
        maintainer = (ROOT / ".github/workflows/workflow-maintainer.yml").read_text()
        self.assertEqual(re.search(r"SCRIPT_SHA256: ([0-9a-f]{64})", maintainer)[1], sha("workflow_change.py"), "pin the script in workflow-maintainer.yml")

    def test_the_jobs_with_the_key_import_nothing_agents_may_change(self):
        code = "import sys; sys.path.insert(0, 'scripts'); import toolchain; print(*sorted(m for m in sys.modules if getattr(sys.modules[m], '__file__', None) and '/scripts/' in sys.modules[m].__file__))"
        out = subprocess.run([sys.executable, "-I", "-c", code], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(out, ["toolchain", "workflow_change"])
        gate = (ROOT / ".github/workflows/agent-pr-gate.yml").read_text()
        protected = re.search(r"PROTECTED: '([^']+)'", gate)[1]
        for name in out:
            self.assertRegex(f"scripts/{name}.py", f"^{protected}$")
        text = (ROOT / ".github/workflows/toolchain.yml").read_text()
        jobs = dict(re.findall(r"(?ms)^  (\w+):\n(.*?)(?=^  \w+:\n|\Z)", text.split("\njobs:\n")[1]))
        self.assertEqual([n for n, j in jobs.items() if "WORKFLOW_DEPLOY_KEY" in j], ["push", "land"])
        for n in ("push", "land"):
            self.assertNotIn("unittest", jobs[n])
            self.assertEqual(set(re.findall(r"scripts/toolchain\.py (\w+) --dir", jobs[n])) - {"push", "land", "drop"}, set())

    def test_the_readers_still_have_what_is_used(self):
        # toolchain.py calls these of agent_retry and agent_failures, which agents may change
        a, r = tc.readers()
        for module, names in ((a, ("pi_session", "signal_lines", "unfinished", "NEUTRAL")), (r, ("gh", "agents", "agent_log", "job_log", "explain", "trouble"))):
            for n in names:
                self.assertTrue(hasattr(module, n), n)
        self.assertIs(a, af)


if __name__ == "__main__":
    unittest.main()
