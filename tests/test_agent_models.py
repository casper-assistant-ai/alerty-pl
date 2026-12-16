"""scripts/agent_models.py: the order of the agents' models, what a probe measures, when the order changes."""
import datetime as dt
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import agent_models as am
import workflow_change as wc

NOW = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.UTC)
FAST, GOOD, FAIR, SLOW, SMALL = "nv/ultra", "st/step", "mo/kimi", "z/glm", "qw/mini"
ALL = [FAST, GOOD, FAIR, SLOW, SMALL]


def hours(n):
    return NOW + dt.timedelta(hours=n)


def answers(s=10, ok=3, right=None):
    """One probe of a model: `ok` of three requests answered in `s` seconds, `right` of them right (all by default)."""
    right = ok if right is None else right
    return [{"task": "t", "s": s, "right": i < right} if i < ok else {"task": "t", "s": 15, "error": "HTTP 503"} for i in range(3)]


def state(*probes, order=(FAST, GOOD, FAIR, SLOW), changed=-48, catalog=ALL, **more):
    """A state whose probes, three hours apart, are the given {model: answers}."""
    ps = [{"at": am._iso(hours(3 * (i - len(probes)))), "models": p} for i, p in enumerate(probes)]
    if ps:
        ps[-1]["catalog"] = list(catalog)
    return {"order": list(order), "changed_at": am._iso(hours(changed)), "strong": [FAST, GOOD, FAIR, SLOW], "spare": [SMALL],
            "tried": {}, "missing": {}, "scouted_at": am._iso(hours(-24)), "probes": ps, **more}


USUAL = {FAST: answers(10), GOOD: answers(37), FAIR: answers(46), SLOW: answers(110), SMALL: answers(2)}


class Sources(unittest.TestCase):
    def test_every_agent_holds_one_order_and_its_detector_the_same(self):
        """The Model keeper changes all sources together; a patch that changes one alone does not pass the maintainer's tests."""
        sources = am.agent_sources(ROOT)
        self.assertGreater(len(sources), 10)
        order = am.current_order(sources)
        self.assertTrue(am.valid_order(order), order)
        for path, text in sources.items():
            with self.subTest(path):
                self.assertEqual(am.order_of(text), order)
                self.assertEqual(am.order_of(text, detector=True), order)
                self.assertEqual(am.with_order(text, order), text)

    def test_every_agent_of_the_team_runs_on_the_list(self):
        names = {p.name for p in (ROOT / ".github/workflows").glob("*.md")}
        self.assertEqual(names - {Path(p).name for p in am.agent_sources(ROOT)}, set())

    def test_a_new_order_goes_into_four_lines(self):
        text = next(iter(am.agent_sources(ROOT).values()))
        new = am.with_order(text, [GOOD, FAST])
        self.assertEqual(am.order_of(new), [GOOD, FAST])
        self.assertEqual(am.order_of(new, detector=True), [GOOD, FAST])
        changed = [(a, b) for a, b in zip(text.split("\n"), new.split("\n"), strict=True) if a != b]
        self.assertEqual(len(changed), 4)

    def test_a_source_of_another_shape(self):
        self.assertIsNone(am.order_of("engine:\n  id: pi\n"))
        self.assertRaises(ValueError, am.with_order, "engine:\n  model: openai/a/b\n", [FAST])
        same = "  model: openai/a/b\n  fallback-models: [openai/c/d]\n"
        self.assertEqual(am.current_order({"1": same, "2": same, "3": "  model: openai/x/y\n  fallback-models: []\n", "4": "  model: openai/x/y\n"}), ["a/b", "c/d"])
        self.assertEqual(am.current_order({}), [])


class Tasks(unittest.TestCase):
    def test_the_fixture_gives_the_expected_answers(self):
        """The right answers are what the fixture's own code says."""
        space = {}
        exec(am.FIXTURE.split("```python\n")[1].split("```")[0], space)
        at = lambda s: dt.datetime.fromisoformat(s)
        self.assertEqual(space["next_start"](at("2026-12-31T23:45"), 2), at("2027-01-01T00:05"))
        self.assertEqual(space["next_start"](at("2026-03-01T01:50"), 2), at("2026-03-01T04:00"))
        space["QUIET_HOURS"] = (23, 5)
        self.assertEqual(space["next_start"](at("2026-05-10T23:30"), 1), at("2026-05-10T23:40"))

    def test_right_answers(self):
        read, edit, reason = (am.TASKS[k][1] for k in ("read", "edit", "reason"))
        self.assertTrue(read("", [("read", {"path": "./scripts/pause_test.py"})]))
        self.assertTrue(read("", [("bash", {"command": "cat scripts/pause_test.py"})]))
        self.assertFalse(read("It does.", []))
        self.assertTrue(edit("", [("edit", {"path": "scripts/pause.py", "old": "minutes=10", "new": "minutes=15"})]))
        self.assertTrue(edit("", [("edit", {"path": "scripts/pause.py", "old": "DELAY = timedelta(minutes=10)", "new": "DELAY = timedelta(minutes=15)"})]))
        self.assertFalse(edit("", [("edit", {"path": "scripts/pause.py", "old": "timedelta(minutes = 10)", "new": "timedelta(minutes=15)"})]))
        self.assertFalse(edit("", [("edit", {"path": "scripts/pause.py", "old": "timedelta", "new": "timedelta"})]))
        self.assertFalse(edit("", [("read", {"path": "scripts/pause.py"})]))
        self.assertTrue(reason('```json\n{"start": "2027-01-01T00:05"}\n```', []))
        self.assertTrue(reason('{"start": "2027-01-01T00:05:00Z"}', []))
        self.assertFalse(reason('{"start": "2026-12-31T23:55"}', []))
        self.assertFalse(reason("At five past midnight.", []))


def stream(*deltas, finish="stop"):
    lines = [b"data: " + json.dumps({"choices": [{"delta": d}]}).encode() + b"\n" for d in deltas]
    if finish:
        lines.append(b"data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": finish}]}).encode() + b"\n")
    return io.BytesIO(b"\n".join([*lines, b"data: [DONE]\n"]))


def call(name, args, index=0):
    return {"tool_calls": [{"index": index, "function": {"name": name, "arguments": args}}]}


class Asking(unittest.TestCase):
    def ask(self, reply, task="edit", clock=None):
        def opener(req, timeout):
            self.request = req
            if isinstance(reply, Exception):
                raise reply
            return reply
        ticks = iter(clock or range(1000))
        return am.ask(FAST, am.TASKS[task], "CONTEXT", "KEY", opener, lambda: next(ticks))

    def test_a_streamed_tool_call(self):
        got = self.ask(stream({"content": "I will."}, call("edit", '{"path": "scripts/pause.py", "old": "minu'), call("", 'tes=10", "new": "minutes=15"}')))
        self.assertIs(got["right"], True)
        self.assertNotIn("error", got)
        self.assertEqual(self.request.get_header("Authorization"), "Bearer KEY")
        self.assertTrue(json.loads(self.request.data)["stream"])

    def test_what_is_no_answer(self):
        self.assertEqual(self.ask(urllib.error.HTTPError(am.API, 503, "", {}, None))["error"], "HTTP 503")
        self.assertEqual(self.ask(TimeoutError("The read operation timed out"))["error"], "too slow")
        self.assertEqual(self.ask(ConnectionResetError("reset"))["error"], "ConnectionResetError")
        self.assertEqual(self.ask(stream({"content": "…"}, finish="length"))["error"], "cut short")
        self.assertEqual(self.ask(stream({"content": "…"}, finish=None))["error"], "cut short")
        self.assertEqual(self.ask(io.BytesIO(b"data: <html>\n"))["error"], "JSONDecodeError")
        self.assertEqual(self.ask(stream({"content": "a"}, {"content": "b"}), clock=[0, 5, 181, 181])["error"], "too slow")

    def test_an_answer_of_another_shape_is_wrong_not_an_error(self):
        self.assertEqual(self.ask(stream(call("edit", "[1]")))["right"], False)
        self.assertEqual(self.ask(stream(call("edit", "{")))["right"], False)
        self.assertEqual(self.ask(stream({"content": "{start}"}), task="reason")["right"], False)

    def test_the_catalog(self):
        page = lambda: io.BytesIO(json.dumps({"data": [{"id": "b/two"}, {"id": "a/one"}, {"id": "no slash"}, {}]}).encode())
        replies = iter([urllib.error.URLError("down"), page()])

        def opener(url, timeout):
            r = next(replies)
            if isinstance(r, Exception):
                raise r
            return r
        self.assertEqual(am.catalog(opener, wait=0), ["a/one", "b/two"])
        self.assertRaises(OSError, am.catalog, mock.Mock(side_effect=urllib.error.URLError("down")), 2, 0)

    def test_tiers(self):
        for m in ("nvidia/nemotron-3-ultra-550b-a55b", "nvidia/nemotron-3.5-super-vl-120b-a12b", "z-ai/glm-5.3-flash", "moonshotai/kimi-k3.1-pro"):
            self.assertEqual(am.tier(m), "strong", m)
        for m in ("qwen/qwen4-35b-a3b", "nvidia/nemotron-3.5-lightning-30b-a3b", "thinkingmachines/inkling-2-small", "poolside/laguna-xs-2.1", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"):
            self.assertEqual(am.tier(m), "spare", m)

    def test_measuring_stops_after_the_misses(self):
        asked = []

        def asker(model, task, ctx, key):
            asked.append(model)
            return {"s": 1, "right": model == FAST}
        got = am.measure([FAST, SLOW], {"a": 1, "b": 2}, 2, "", "", asker, misses=1, pause=0)
        self.assertEqual([x["task"] for x in got[FAST]], ["a", "b", "a", "b"])
        self.assertEqual(len(got[SLOW]), 2)
        self.assertEqual(len(am.measure([SLOW], {"a": 1, "b": 2}, 2, "", "", asker, pause=0)[SLOW]), 4)

    def test_the_scout_tries_only_unknown_models(self):
        st = state(USUAL, tried={"x/old": {"at": am._iso(hours(-24 * 10)), "passed": False}, "x/again": {"at": am._iso(hours(-24 * 31)), "passed": False}})
        count = {}

        def asker(model, task, ctx, key):
            n = count[model] = count.get(model, 0) + 1
            if model == "x/embed":
                return {"s": 0.2, "error": "HTTP 404"}
            if model == "x/again":
                return {"s": 90, "right": True}
            return {"s": 5, "right": not (model == "x/weak" and n in (3, 4)) and not (model == "x/new" and n == 4)}
        got = am.scout(st, [*ALL, "x/again", "x/embed", "x/new", "x/old", "x/weak"], "CTX", "KEY", NOW, asker, pause=0)
        self.assertEqual(set(got), {"x/again", "x/embed", "x/new", "x/weak"})
        self.assertEqual({m for m, r in got.items() if r["passed"]}, {"x/new"})     # one miss is forgiven, slowness is not
        self.assertEqual(got["x/new"], {"passed": True, "right": "9 of 10", "median": 5})
        self.assertEqual(count["x/embed"], 1)
        self.assertEqual(got["x/weak"]["right"], "1 of 3")


class Deciding(unittest.TestCase):
    def want(self, st, order=None):
        return am.wanted_order(st, list(order or st["order"]), NOW)

    def test_a_good_first_model_stays(self):
        new, why = self.want(state(USUAL, USUAL))
        self.assertIsNone(new)
        self.assertIn("ultra stays first", why)

    def test_a_silent_first_model_is_replaced_at_once(self):
        down = {**USUAL, FAST: answers(ok=0)}
        self.assertIsNone(self.want(state(USUAL, USUAL, down, changed=-1))[0])      # one bad probe is a blip
        new, why = self.want(state(USUAL, down, down, changed=-1))
        self.assertEqual(new, [GOOD, FAIR, SLOW, FAST])
        self.assertIn("answered nothing", why)

    def test_a_model_gone_from_the_catalog(self):
        new, why = self.want(state(USUAL, changed=-1, catalog=[GOOD, FAIR, SLOW, SMALL]))
        self.assertEqual(new, [GOOD, FAIR, SLOW])
        self.assertIn("gone from NIM", why)

    def test_an_unhealthy_first_model_waits_for_the_rest(self):
        weak = {**USUAL, FAST: answers(ok=1)}
        self.assertIsNone(self.want(state(*[weak] * 4, changed=-5))[0])
        self.assertEqual(self.want(state(*[weak] * 4, changed=-13))[0][0], GOOD)
        wrong = {**USUAL, FAST: answers(ok=3, right=1)}
        self.assertIn("33% of them right", self.want(state(*[wrong] * 4))[1])

    def test_a_slow_first_model_is_replaced_by_one_twice_as_good(self):
        slow = lambda s: {**USUAL, FAST: answers(s)}
        self.assertIsNone(self.want(state(*[slow(70)] * 4))[0])
        self.assertEqual(self.want(state(*[slow(80)] * 4))[0][0], GOOD)
        self.assertIsNone(self.want(state(*[slow(80)] * 4, changed=-5))[0])
        quick = {**USUAL, FAST: answers(12), GOOD: answers(5)}
        self.assertIsNone(self.want(state(*[quick] * 4))[0])                         # twice as good, but seconds only

    def test_small_models_help_out_and_go_back(self):
        out = {**USUAL, FAST: answers(ok=0), GOOD: answers(ok=0), FAIR: answers(ok=0)}
        new, _ = self.want(state(out, out))
        self.assertEqual(new[:2], [SLOW, SMALL])
        self.assertEqual(len(new), 4)                                                # the silent ones stay as the last resort
        back = state(*[USUAL] * 4, order=(SMALL, SLOW))
        new, why = self.want(back)
        self.assertEqual(new, [FAST, GOOD, FAIR, SLOW])
        self.assertIn("in health again", why)

    def test_nothing_answers(self):
        none = {m: answers(ok=0) for m in ALL}
        self.assertEqual(self.want(state(none, none)), (None, "no model is in health, so no order is better"))

    def test_a_dead_fallback_is_replaced(self):
        dead = {**USUAL, GOOD: answers(ok=0)}
        self.assertIsNone(self.want(state(USUAL, dead, dead, dead), order=[FAST, GOOD])[0])
        new, why = self.want(state(*[dead] * 4), order=[FAST, GOOD])
        self.assertEqual(new, [FAST, FAIR, SLOW, GOOD][:4])
        self.assertIn("step answers no more", why)
        self.assertIsNone(self.want(state(*[dead] * 4, changed=-2), order=[FAST, GOOD])[0])

    def test_a_dead_fallback_with_nothing_to_replace_it_stays(self):
        dead = {FAST: answers(10), GOOD: answers(ok=0)}
        st = state(*[dead] * 4, order=(FAST, GOOD), catalog=[FAST, GOOD])
        st["strong"], st["spare"] = [FAST, GOOD], []
        self.assertIsNone(self.want(st)[0])

    def test_the_scout_is_weekly_or_when_few_models_work(self):
        self.assertFalse(am.scout_due(state(USUAL, USUAL), NOW))
        self.assertTrue(am.scout_due(state(USUAL, scouted_at=None), NOW))
        self.assertTrue(am.scout_due(state(USUAL, scouted_at=am._iso(hours(-24 * 7))), NOW))
        few = {**USUAL, FAST: answers(ok=0), GOOD: answers(ok=0)}
        self.assertTrue(am.scout_due(state(few, few), NOW))
        self.assertFalse(am.scout_due(state(few, few, scouted_at=am._iso(hours(-5))), NOW))

    def test_the_state_after_a_probe(self):
        st = state(*[USUAL] * 8)
        probe = {"at": am._iso(NOW), "catalog": [*ALL, "x/new-70b", "x/large"], "models": USUAL,
                 "scout": {"x/new-70b": {"passed": True, "right": "10 of 10", "median": 3}, "x/large": {"passed": True, "right": "10 of 10", "median": 9},
                           "x/embed": {"passed": False, "right": "0 of 1", "median": None}}}
        got = am.update(st, probe, [FAST, GOOD, FAIR, SLOW], NOW)
        self.assertEqual(len(got["probes"]), 8)
        self.assertEqual([("catalog" in p) for p in got["probes"]], [False] * 7 + [True])
        self.assertEqual((got["strong"][-1], got["spare"][-1]), ("x/large", "x/new-70b"))
        self.assertEqual(set(got["tried"]), {"x/new-70b", "x/large", "x/embed"})
        self.assertEqual(got["changed_at"], st["changed_at"])
        self.assertEqual(am.update(st, probe, [GOOD, FAST], NOW)["changed_at"], am._iso(NOW))
        self.assertIn("a/b", am.update(st, probe, [FAST, "a/b"], NOW)["strong"])

    def test_a_model_out_of_the_catalog_is_forgotten_after_two_weeks(self):
        probe = {"at": am._iso(NOW), "catalog": [FAST, GOOD, FAIR], "models": USUAL}
        got = am.update(state(USUAL, missing={SMALL: am._iso(hours(-24 * 15))}), probe, [FAST, GOOD], NOW)
        self.assertEqual((got["strong"], got["spare"]), ([FAST, GOOD, FAIR, SLOW], []))
        self.assertEqual(got["missing"], {SLOW: am._iso(NOW)})
        back = am.update(got, {**probe, "catalog": ALL}, [FAST, GOOD], NOW)
        self.assertEqual(back["missing"], {})

    def test_the_state_file_is_data(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "s.json")
            self.assertEqual(am.load_state(f)["strong"], am.SEED["strong"])
            f.write_text(json.dumps({"strong": ["a/b", "a/b", "x; rm -rf", 7, "${{ secrets.X }}"], "tried": {"../x": {}}, "probes": [1] * 20}))
            got = am.load_state(f)
            self.assertEqual((got["strong"], got["tried"], len(got["probes"])), (["a/b"], {}, 8))

    def test_a_dead_key(self):
        no = lambda code: [{"task": "t", "s": 1, "error": f"HTTP {code}"}] * 3
        self.assertTrue(am.key_refused({"models": {FAST: no(401), GOOD: no(403)}}))
        self.assertFalse(am.key_refused({"models": {FAST: no(401), GOOD: no(503)}}))
        self.assertFalse(am.key_refused({"models": {FAST: no(401), GOOD: answers()}}))
        self.assertFalse(am.key_refused({"models": {}}))


class Proposing(unittest.TestCase):
    def test_the_issue_is_one_the_maintainer_takes_and_applies(self):
        sources = am.agent_sources(ROOT)
        order = am.current_order(sources)
        new = [order[1], order[0], *order[2:]]
        title, body = am.proposal(sources, new, "a test", state(USUAL))
        self.assertEqual(wc.source_of({"user": {"login": "github-actions[bot]"}, "title": title, "body": body}), am.KEEPER)
        self.assertLess(len(body), 65000)
        found, _ = wc.blocks(body)
        self.assertEqual({wc.target(before, lines) for before, lang, lines in found if lang == "diff"}, set(sources))
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".github/workflows").mkdir(parents=True)
            for p, t in sources.items():
                Path(d, p).write_text(t)
            res = wc.apply_issue(body, d)
            self.assertEqual((res["errors"], res["named_only"], set(res["files"].values())), ([], [], {"applied"}))
            for p, t in sources.items():
                self.assertEqual(Path(d, p).read_text(), am.with_order(t, new))
        if wc.yaml:
            for p, t in sources.items():
                self.assertEqual(wc.check_md(t, am.with_order(t, new)), ([], False), p)
                self.assertEqual(wc.hard_stops(p, t, am.with_order(t, new)), [], p)
        self.assertIsNone(am.proposal(sources, order, "a test", state(USUAL)))

    def test_an_open_request_is_not_repeated_for_half_a_day(self):
        issue = lambda n, title, age: {"number": n, "title": title, "created_at": am._iso(hours(-age)), "user": {"login": "github-actions[bot]"}}
        calls = []

        def gh(*args, stdin=None, tries=3):
            calls.append(args[:3] if args[0] == "issue" else args[:2])
            return "https://github.com/o/r/issues/9\n"
        with mock.patch.object(am, "gh", gh), mock.patch.dict("os.environ", {"GITHUB_REPOSITORY": "o/r"}):
            self.assertIn("#5 already", am.file_proposal("T", "B", NOW, [issue(5, "T", 3)]))
            self.assertEqual(calls, [])
            self.assertIn("issues/9", am.file_proposal("T", "B", NOW, [issue(4, "other", 1), issue(5, "T", 13)]))
        self.assertEqual(calls, [("issue", "close", "4"), ("issue", "close", "5"), ("issue", "create", "-R"), ("workflow", "run")])

    def test_only_its_own_issues_are_closed(self):
        bot, other = {"login": "github-actions[bot]"}, {"login": "stranger"}
        issues = [{"number": 2, "title": am.KEY_TITLE, "user": bot}, {"number": 1, "title": am.KEY_TITLE, "user": other},
                  {"number": 3, "title": am.TITLE + "x", "user": bot}, {"number": 4, "title": am.KEY_TITLE, "user": bot, "pull_request": {}}]
        self.assertEqual([i["number"] for i in am.mine(issues, am.KEY_TITLE)], [2])

    def test_the_table(self):
        text = am.table(state(USUAL), [FAST, GOOD])
        rows = text.split("\n")
        self.assertEqual(rows[2], "| `nv/ultra` | first | 100% of 3 | 100% | 10 s | 10 |")
        self.assertIn("| `qw/mini` | small, not in use |", rows[4])
        self.assertEqual(len(rows), 7)


if __name__ == "__main__":
    unittest.main()
