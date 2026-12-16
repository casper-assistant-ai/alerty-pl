import contextlib
import http.client
import io
import json
import os
import ssl
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import retro

SINCE = "2026-11-14T00:00:00Z"


class Api(unittest.TestCase):
    """api() against a GitHub that refuses. A rate limit (403 or 429) gets one more try after the
    wait GitHub names; a 5xx, a timeout or a lost connection is asked again three times (a read: a write
    may have been done when its answer was lost); what is still refused ends in one clear line (ApiError),
    which main() prints. Before, the queue of the
    issue-worker, the retro's numbers and the daily status died on a traceback
    (`HTTPError: HTTP Error 403: rate limit exceeded`) in their first step; and a 5xx, a timeout or a lost
    connection ended the step on its first answer (the issue-worker's run 47656656621, 2026-12-06, whose report
    keeps the exit line alone: its job log is refused, so the refused call is not named)."""

    PATH = "/repos/o/r/issues?per_page=100"
    URL = "https://api.github.com/repos/o/r/issues?per_page=100"
    LIMITED = {"Retry-After": "60"}
    BODY = b'{"message": "API rate limit exceeded for installation ID 1."}'

    def setUp(self):
        for p in (mock.patch.object(retro.time, "sleep"), mock.patch.object(retro.time, "time", return_value=1_700_000_000)):
            p.start()
            self.addCleanup(p.stop)
        log = io.StringIO()
        quiet = contextlib.redirect_stderr(log)  # the warning of the second try must not print in the test log
        self.addCleanup(quiet.__exit__, None, None, None)
        quiet.__enter__()
        self.log = log

    def refused(self, code, reason, headers=None, body=b""):
        """An HTTPError as urlopen raises it: body None is an error with nothing to read."""
        return urllib.error.HTTPError(self.URL, code, reason, headers or {}, None if body is None else io.BytesIO(body))

    class answered:
        def __init__(self, body=b"[]", link=None):
            self.body = body
            self.headers = {"Link": link} if link else {}

        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return self.body

    def test_a_rate_limit_gets_one_more_try_after_the_wait_github_names(self):
        answers = [self.refused(403, "rate limit exceeded", self.LIMITED, self.BODY),
                   self.answered(b'[{"number": 1}]', '<https://api.github.com/next>; rel="next"')]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers) as opened:
            data, nxt = retro.api(self.PATH, "t")
        self.assertEqual(data, [{"number": 1}])
        self.assertEqual(nxt, "https://api.github.com/next")
        self.assertEqual(opened.call_count, 2)
        retro.time.sleep.assert_called_once_with(60)
        self.assertEqual(self.log.getvalue(),
                         f"::warning::GitHub API 403 on GET {self.URL}: trying once more in 60 s\n")

    def test_rate_wait_reads_retry_after_then_the_reset_time(self):
        now = 1_700_000_000
        wait = retro.rate_wait
        self.assertEqual(wait({"Retry-After": "60", "X-RateLimit-Reset": "1"}, now), (60, 60))
        self.assertEqual(wait({"X-RateLimit-Reset": str(now + 30)}, now), (30, 30))
        self.assertEqual(wait({"X-RateLimit-Reset": str(now - 5)}, now), (0, -5))  # it ended already: now
        # a wait over MAX_WAIT (the primary limit of an hour) is not waited out, and a wait not
        # named at all (a 403 that is no rate limit) is the short one before a second try
        self.assertEqual(wait({"X-RateLimit-Reset": str(now + 1500)}, now), (None, 1500))
        self.assertEqual(wait({"Retry-After": "1500"}, now), (None, 1500))
        for unnamed in ({}, None, {"Retry-After": "soon"}):
            self.assertEqual(wait(unnamed, now), (retro.DEFAULT_WAIT, None))

    def test_a_429_and_the_reset_time_read_the_same_way(self):
        answers = [self.refused(429, "Too Many Requests", {"X-RateLimit-Reset": str(1_700_000_000 + 45)}),
                   self.answered()]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers):
            self.assertEqual(retro.api(self.PATH, "t"), ([], None))
        retro.time.sleep.assert_called_once_with(45)

    def test_still_refused_after_the_second_try_is_one_line(self):
        # two answers, each with its own body: the first is read and closed before the second try
        twice = mock.Mock(side_effect=[self.refused(403, "rate limit exceeded", self.LIMITED, self.BODY) for _ in (1, 2)])
        with mock.patch.object(retro.urllib.request, "urlopen", twice):
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(twice.call_count, 2)
        self.assertEqual(str(c.exception),
                         "GitHub API 403 (API rate limit exceeded for installation ID 1.) "
                         f"on GET {self.URL}; the second try, after 60 s, was refused as well; GitHub asks to wait 60 s more")

    def test_a_long_message_is_cut_so_the_line_stays_readable(self):
        # a 5xx is asked again (sleep is a mock here): four answers, each with its own body, and the line tells it
        long = b'{"message": "' + b"x" * 300 + b'"}'
        four = mock.Mock(side_effect=[self.refused(500, "x", {}, long) for _ in range(4)])
        with mock.patch.object(retro.urllib.request, "urlopen", four):
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(str(c.exception), f"GitHub API 500 ({'x' * 120}) on GET {self.URL}; "
                                           "asked again after 5, 15 and 30 s, and refused each time")
        self.assertEqual(four.call_count, 4)

    def test_a_wait_over_a_minute_is_not_waited_out(self):
        once = mock.Mock(side_effect=self.refused(429, "Too Many Requests", {"Retry-After": "1500"}, b'{"message": "slow down"}'))
        with mock.patch.object(retro.urllib.request, "urlopen", once):
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(str(c.exception), f"GitHub API 429 (slow down) on GET {self.URL}; GitHub asks to wait 1500 s more")
        self.assertEqual(once.call_count, 1)
        retro.time.sleep.assert_not_called()

    def test_a_403_that_is_no_rate_limit_gets_a_second_try_as_well(self):
        forbidden = b'{"message": "Resource not accessible by integration"}'
        twice = mock.Mock(side_effect=[self.refused(403, "Forbidden", {}, forbidden) for _ in (1, 2)])
        with mock.patch.object(retro.urllib.request, "urlopen", twice):
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(str(c.exception), f"GitHub API 403 (Resource not accessible by integration) on GET {self.URL}; "
                         f"the second try, after {retro.DEFAULT_WAIT} s, was refused as well")
        self.assertEqual(twice.call_count, 2)
        retro.time.sleep.assert_called_once_with(retro.DEFAULT_WAIT)

    def test_another_status_is_not_tried_again_and_reads_the_same(self):
        # the message of the JSON body, else the reason phrase: a body that is not JSON, or none to read
        for code, reason, body in [(404, "Not Found", b'{"message": "Not Found"}'), (405, "Method Not Allowed", b"<html>oops</html>"),
                                   (422, "Unprocessable Entity", None)]:
            once = mock.Mock(side_effect=self.refused(code, reason, {}, body))
            with mock.patch.object(retro.urllib.request, "urlopen", once):
                with self.assertRaises(retro.ApiError) as c:
                    retro.api(self.PATH, "t")
            self.assertEqual(str(c.exception), f"GitHub API {code} ({reason}) on GET {self.URL}")
            self.assertEqual(once.call_count, 1, reason)
        retro.time.sleep.assert_not_called()

    def test_a_5xx_is_asked_again_until_the_third_try_answers(self):
        # a 502 on the first answer used to end the step (`retro.py queue`, the first step of the issue-worker:
        # run 47656656621, 2026-12-06); the third answer here is the data
        refused = [self.refused(502, "Bad Gateway", {}, b'{"message": "Bad gateway"}') for _ in (1, 2)]
        answers = refused + [self.answered(b'[{"number": 7}]', '<https://api.github.com/next>; rel="next"')]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers) as opened:
            self.assertEqual(retro.api(self.PATH, "t"), ([{"number": 7}], "https://api.github.com/next"))
        self.assertEqual(opened.call_count, 3)
        self.assertEqual([c.args[0] for c in retro.time.sleep.call_args_list], [5, 15])  # the RETRIES of agent_failures.py
        self.assertEqual(self.log.getvalue(),
                         f"::warning::GitHub API 502 on GET {self.URL}: trying again in 5 s (1 of 3)\n"
                         f"::warning::GitHub API 502 on GET {self.URL}: trying again in 15 s (2 of 3)\n")
        self.assertEqual([retro.waits(n) for n in (1, 2, 3)], ["5", "5 and 15", "5, 15 and 30"])

    def test_a_5xx_refused_four_times_is_one_line_that_names_the_status(self):
        # each answer is read before the next try (a body can be read once): the line says what the last one
        # said, else the reason phrase (a body that is not JSON, none to read, or empty)
        def unavailable(body):
            return self.refused(503, "Service Unavailable", {}, body)
        answers = [unavailable(b"<html>oops</html>"), unavailable(b'{"message": "slow down"}'), unavailable(None), unavailable(b"")]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers) as four:
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(str(c.exception), f"GitHub API 503 (Service Unavailable) on GET {self.URL}; "
                                           "asked again after 5, 15 and 30 s, and refused each time")
        self.assertEqual(four.call_count, 4)
        self.assertEqual([c.args[0] for c in retro.time.sleep.call_args_list], [5, 15, 30])
        # the same 503 with the message of its body on the last answer
        with mock.patch.object(retro.urllib.request, "urlopen",
                               side_effect=[unavailable(b'{"message": "slow down"}') for _ in range(4)]):
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(str(c.exception), f"GitHub API 503 (slow down) on GET {self.URL}; "
                                           "asked again after 5, 15 and 30 s, and refused each time")

    def test_a_5xx_and_a_rate_limit_each_get_their_tries(self):
        answers = [self.refused(502, "Bad Gateway", {}, b""), self.refused(429, "Too Many Requests", {"Retry-After": "1"}),
                   self.answered(b"[]")]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers) as opened:
            self.assertEqual(retro.api(self.PATH, "t"), ([], None))
        self.assertEqual(opened.call_count, 3)
        self.assertEqual([c.args[0] for c in retro.time.sleep.call_args_list], [5, 1])
        # refused to the end, the line tells both (a 403 or 429 keeps its one extra try)
        def one_of_each():
            return [self.refused(502, "Bad Gateway", {}, b""), self.refused(403, "rate limit exceeded", self.LIMITED, self.BODY)]
        with mock.patch.object(retro.urllib.request, "urlopen", mock.Mock(side_effect=one_of_each() + one_of_each())) as four:
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(four.call_count, 4)
        self.assertEqual(str(c.exception), f"GitHub API 403 (API rate limit exceeded for installation ID 1.) on GET {self.URL}; "
                                           "the second try, after 60 s, was refused as well; asked again after 5 and 15 s, and refused each time; "
                                           "GitHub asks to wait 60 s more")

    def test_a_timeout_or_a_lost_connection_is_asked_again(self):
        # no status to read: urlopen wraps a connect timeout in a URLError, a read timeout and a connection the
        # server closed (http.client.RemoteDisconnected is a ConnectionResetError) come up as they are
        lost = urllib.error.URLError(TimeoutError("timed out"))
        answers = [lost, ConnectionResetError(104, "Connection reset by peer"), self.answered(b"[]")]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers) as opened:
            self.assertEqual(retro.api(self.PATH, "t"), ([], None))
        self.assertEqual(opened.call_count, 3)
        self.assertEqual([c.args[0] for c in retro.time.sleep.call_args_list], [5, 15])
        self.assertEqual(self.log.getvalue(),
                         f"::warning::GitHub API GET {self.URL}: timed out, trying again in 5 s (1 of 3)\n"
                         f"::warning::GitHub API GET {self.URL}: [Errno 104] Connection reset by peer, trying again in 15 s (2 of 3)\n")

    def test_a_service_that_never_answers_is_one_line_that_names_the_error(self):
        lost = urllib.error.URLError(TimeoutError("timed out"))
        with mock.patch.object(retro.urllib.request, "urlopen", mock.Mock(side_effect=[lost] * 4)) as four:
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(str(c.exception), f"GitHub API GET {self.URL} failed (timed out); asked again after 5, 15 and 30 s, "
                                           "and it failed each time")
        self.assertEqual(four.call_count, 4)
        self.assertEqual([c.args[0] for c in retro.time.sleep.call_args_list], [5, 15, 30])
        # a 5xx, then the connection broke each time: the line names the error of the last try
        cut = http.client.RemoteDisconnected("Remote end closed connection without response")
        answers = [self.refused(502, "Bad Gateway", {}, b"")] + [urllib.error.URLError(cut)] * 3
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers):
            with self.assertRaises(retro.ApiError) as c:
                retro.api(self.PATH, "t")
        self.assertEqual(str(c.exception), f"GitHub API GET {self.URL} failed (Remote end closed connection without response); "
                                           "asked again after 5, 15 and 30 s, and it failed each time")

    def test_another_network_error_is_not_asked_again(self):
        # a certificate that does not verify is an answer, not a moment: it raises as before
        cert = urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed"))
        with mock.patch.object(retro.urllib.request, "urlopen", mock.Mock(side_effect=cert)) as once:
            with self.assertRaises(urllib.error.URLError):
                retro.api(self.PATH, "t")
        self.assertEqual(once.call_count, 1)
        retro.time.sleep.assert_not_called()

    def test_a_write_is_not_asked_again(self):
        # a POST dispatches a workflow: GitHub may have done it when its answer was lost, and a second dispatch
        # would start the agent twice. A 5xx or a lost connection ends in one line that says so, after one call;
        # a rate limit refused the write, so it keeps its one try
        dispatch = "/repos/o/r/actions/workflows/issue-worker.lock.yml/dispatches"
        url = "https://api.github.com" + dispatch
        refused = [self.refused(502, "Bad Gateway", {}, b'{"message": "Bad gateway"}'), self.answered()]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=refused) as twice:
            with self.assertRaises(retro.ApiError) as c:
                retro.api(dispatch, "t", method="POST", body={"ref": "main"})
        self.assertEqual(str(c.exception), f"GitHub API 502 (Bad gateway) on POST {url}; not asked again: GitHub may have done it")
        self.assertEqual(twice.call_count, 1)
        lost = [urllib.error.URLError(TimeoutError("timed out")), self.answered()]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=lost) as twice:
            with self.assertRaises(retro.ApiError) as c:
                retro.api(dispatch, "t", method="POST", body={"ref": "main"})
        self.assertEqual(str(c.exception), f"GitHub API POST {url} failed (timed out); not asked again: GitHub may have done it")
        self.assertEqual(twice.call_count, 1)
        retro.time.sleep.assert_not_called()
        self.assertEqual(self.log.getvalue(), "")  # no try was announced
        # a dispatch answers 204 with no body (the empty body reads as None)
        limited = [self.refused(429, "Too Many Requests", {"Retry-After": "7"}), self.answered(b"")]
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=limited) as twice:
            self.assertEqual(retro.api(dispatch, "t", method="POST", body={"ref": "main"}), (None, None))
        self.assertEqual(twice.call_count, 2)
        retro.time.sleep.assert_called_once_with(7)

    def test_a_dispatch_refused_with_429_is_sent_once_more_body_and_all(self):
        answers = [self.refused(429, "Too Many Requests", {"Retry-After": "1"}), self.answered(b"")]
        path = "/repos/o/r/actions/workflows/x.lock.yml/dispatches"
        with mock.patch.object(retro.urllib.request, "urlopen", side_effect=answers) as opened:
            self.assertEqual(retro.api(path, "t", method="POST", body={"ref": "main"}), (None, None))
        self.assertEqual([json.loads(c.args[0].data) for c in opened.call_args_list], [{"ref": "main"}] * 2)
        self.assertEqual([c.args[0].get_method() for c in opened.call_args_list], ["POST", "POST"])

    def test_main_exits_with_that_line_not_a_traceback(self):
        line = f"GitHub API 403 (rate limit exceeded) on GET {self.URL}; GitHub asks to wait 1500 s more"
        with mock.patch.dict(os.environ, {"GH_TOKEN": "t"}), \
                mock.patch.object(retro, "fetch", side_effect=retro.ApiError(line)):
            with self.assertRaises(SystemExit) as c:
                retro.main(["metrics", "--days", "7"])
        self.assertEqual(c.exception.code, "retro: " + line)


class Kind(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(retro.kind("feat(map): slider"), "dev")
        self.assertEqual(retro.kind("[site-fixer] fix(site): null label"), "dev")
        self.assertEqual(retro.kind("docs: readme"), "book")
        self.assertEqual(retro.kind("chore(data): 2 active, 47 alerts"), "data")
        self.assertEqual(retro.kind("data: 2 active"), "data")
        self.assertEqual(retro.kind("chore(process): retro week 47"), "process")
        self.assertEqual(retro.kind("Add something"), "other")

    def test_gate_type_for_plain_titles(self):
        self.assertEqual(retro.kind("[site-designer] Honest status signals", "site-designer"), "dev")
        self.assertEqual(retro.kind("[docs-keeper] Refresh README", "docs-keeper"), "book")


class Summarize(unittest.TestCase):
    def test_week(self):
        role = {"site-designer": "builder", "test-improver": "builder", "daily-status": "reporter"}
        prs = [
            {"number": 5, "title": "[site-designer] feat(site): dark mode", "body": "Refs #3",
             "created_at": "2026-11-20T10:00:00Z", "merged_at": "2026-11-20T11:00:00Z", "state": "closed", "labels": ["agent"]},
            {"number": 6, "title": "[test-improver] test: more", "body": "",
             "created_at": "2026-11-20T10:00:00Z", "merged_at": None, "state": "closed", "labels": ["agent"]},
        ]
        issues = [
            {"number": 2, "title": "[daily-status] 2026-11-21", "state": "open", "created_at": "2026-11-21T00:00:00Z", "labels": ["report"]},
            {"number": 3, "title": "Map bug", "state": "open", "created_at": "2026-11-19T00:00:00Z", "labels": []},
            {"number": 4, "title": "Old bug", "state": "open", "created_at": "2026-10-01T00:00:00Z", "labels": []},
            {"number": 8, "title": "[aw] No-Op Runs", "state": "open", "created_at": "2026-11-21T00:00:00Z", "labels": ["agentic-workflows"]},
        ]
        runs = [{"path": ".github/workflows/site-designer.lock.yml", "conclusion": "success"},
                {"path": ".github/workflows/test-improver.lock.yml", "conclusion": "success"},
                {"path": ".github/workflows/test-improver.lock.yml", "conclusion": "success"},
                {"path": ".github/workflows/daily-status.lock.yml", "conclusion": "skipped"},
                {"path": ".github/workflows/daily-status.lock.yml", "conclusion": "success"}]
        commits = [{"subject": "feat(map): x"}, {"subject": "chore(data): y"}]
        m = retro.summarize(commits, prs, issues, runs, role, SINCE)
        self.assertEqual(m["agent_output"]["dev"], 1)
        self.assertEqual(m["agent_output"]["book"], 1)
        self.assertEqual(m["dev_share"], 0.5)
        self.assertEqual(m["issues_without_pr"], [4])
        self.assertEqual(m["tooling_notices"], 1)
        self.assertEqual(m["builders_without_merge"], ["test-improver"])
        self.assertEqual(m["reporters_only"], ["daily-status"])
        self.assertEqual(m["agents"]["test-improver"]["rejected"], 1)
        self.assertEqual(m["agents"]["test-improver"]["idle"], 1)
        self.assertEqual(m["agents"]["daily-status"]["runs"], 1)
        self.assertEqual(m["main_commits"]["data"], 1)
        self.assertIn("development share **50%**", retro.markdown(m))


class Roles(unittest.TestCase):
    def test_roles_from_sources(self):
        r = retro.roles()
        self.assertEqual(r["process-retro"], "process")
        self.assertEqual(r["agent-coach"], "process")
        self.assertEqual(r["site-designer"], "builder")
        self.assertEqual(r["daily-status"], "reporter")


class Schedule(unittest.TestCase):
    def test_caps_and_unknown(self):
        import json
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"max_extra_runs_per_week": 9, "extra_runs": {
                "site-designer": ["mon", "tue", "wed", "thu", "mon"], "evil": ["mon"],
                "process-retro": ["mon"], "test-improver": ["xyz", "fri"]}}, f)
        plan = retro.load_schedule(f.name, {"site-designer", "test-improver", "process-retro"})
        self.assertEqual(plan, {"site-designer": ["mon", "tue", "wed"], "test-improver": ["fri"]})

    def test_repo_schedule_is_valid(self):
        plan = retro.load_schedule(retro.ROOT / "process" / "schedule.json", {"site-designer"})
        self.assertIsInstance(plan, dict)


class Queue(unittest.TestCase):
    def issues(self):
        return [
            {"number": 2, "title": "[daily-status] 2026-11-21", "state": "open",
             "created_at": "2026-11-21T14:00:00Z", "labels": ["agent", "report"]},
            {"number": 6, "title": "[aw] Security auditor: hit engine rate limit (HTTP 429)",
             "state": "open", "created_at": "2026-11-21T15:00:00Z", "labels": ["agentic-workflows"]},
            {"number": 8, "title": "[aw] No-Op Runs", "state": "open",
             "created_at": "2026-11-21T19:00:00Z", "labels": ["agentic-workflows"]},
            {"number": 9, "title": "[dev-task] Cover rcb.status()", "state": "open",
             "created_at": "2026-11-21T22:00:00Z", "labels": ["tests", "dev-task"]},
            {"number": 11, "title": "[ci-doctor] Update data failed", "state": "open",
             "created_at": "2026-11-22T01:00:00Z", "labels": ["agent", "ci"]},
            {"number": 1, "title": "old", "state": "closed", "created_at": "2026-11-20T00:00:00Z",
             "labels": []},
        ]

    def test_order_kinds_and_links(self):
        prs = [{"number": 20, "title": "[test-improver] test: status", "body": "Closes #9",
                "state": "open", "created_at": "2026-11-22T02:00:00Z", "labels": ["agent"]},
               {"number": 21, "title": "[site-designer] feat: x", "body": "Closes #2",
                "state": "closed", "created_at": "2026-11-22T02:00:00Z", "labels": ["agent"]}]
        q = retro.queue(self.issues(), prs, "2026-11-22")
        self.assertEqual([x["kind"] for x in q["issues"]],
                         ["ci", "aw-notice", "dev-task", "report", "managed"])
        self.assertEqual(q["actionable"], [11, 6, 2])
        self.assertFalse(q["improvement_due"])
        self.assertIn("| #9 | dev-task | #20 |", retro.queue_md(q))

    def test_detection_tracker_is_not_work(self):
        # gh-aw's "[aw] Detection Runs" is a log it keeps itself: not listed, not actionable
        tracker = {"number": 82, "title": "[aw] Detection Runs", "state": "open",
                   "created_at": "2026-11-24T01:46:45Z", "labels": ["agentic-workflows"]}
        q = retro.queue(self.issues() + [tracker], [], "2026-11-24")
        self.assertEqual([x["number"] for x in q["issues"]], [11, 6, 9, 2, 8])
        self.assertEqual(q["actionable"], [11, 6, 9, 2])
        # only that title: a failure notice that starts with the same words is still work
        self.assertEqual(retro.issue_kind(tracker["title"], tracker["labels"]), "aw-notice")
        notice = dict(tracker, number=83, title="[aw] Detection Runs: engine driver crashed")
        self.assertIn(83, retro.queue(self.issues() + [notice], [], "2026-11-24")["actionable"])

    def test_process_doctor_issues_are_not_work(self):
        # agent-health's failure issues and the doctor's workflow-change issues belong to the process-doctor
        health = {"number": 96, "title": "[aw] CI doctor: 4 failed runs in a row", "state": "open",
                  "created_at": "2026-11-24T11:24:21Z", "labels": ["agentic-workflows", "agent-health"]}
        patch = {"number": 98, "title": "[process-doctor] workflow change: issue-worker timeout", "state": "open",
                 "created_at": "2026-11-24T12:00:00Z", "labels": ["agentic-workflows", "workflow-change"]}
        self.assertEqual(retro.issue_kind(health["title"], health["labels"]), "managed")
        self.assertEqual(retro.issue_kind(patch["title"], patch["labels"]), "managed")
        q = retro.queue(self.issues() + [health, patch], [], "2026-11-24")
        self.assertNotIn(96, q["actionable"])
        self.assertNotIn(98, q["actionable"])

    def test_kick_only_for_new_work_or_a_run_that_made_progress(self):
        q = {"actionable": [150, 151], "issues": [
            {"number": 150, "created_at": "2026-11-25T19:30:00Z"}, {"number": 151, "created_at": "2026-11-25T15:00:00Z"}]}
        done = [{"status": "completed", "created_at": "2026-11-25T19:21:11Z"}]
        # #150 was opened (by an agent: no event) after the last run started
        self.assertIn("#150", retro.should_kick(q, [], done))
        # nothing waits, or a run is already queued
        self.assertIsNone(retro.should_kick({"actionable": [], "issues": []}, [], done))
        self.assertIsNone(retro.should_kick(q, [], done + [{"status": "queued", "created_at": "2026-11-25T20:00:00Z"}]))
        # only old issues: start again only when the last run moved (opened a PR), not for one it leaves open
        later = [{"status": "completed", "created_at": "2026-11-25T19:40:00Z"}]
        self.assertIsNone(retro.should_kick(q, [], later))
        pr = {"number": 160, "title": "[issue-worker] fix(notify): refuse non-https links", "created_at": "2026-11-25T19:55:00Z"}
        self.assertIn("PR #160", retro.should_kick(q, [pr], later))
        other = {"number": 161, "title": "[site-designer] feat: x", "created_at": "2026-11-25T19:55:00Z"}
        self.assertIsNone(retro.should_kick(q, [other], later))
        # the improvement PR of a run is on no issue and moves through no list (run 48223681058 was
        # started for #404 and had nothing to do): the issues that wait after it are the ones that run
        # left open on purpose, as with no PR at all
        improvement = dict(pr, body=" Improvement:  `docs/common.js`: a node test for the date helpers  ")
        self.assertIsNone(retro.should_kick(q, [improvement], later))
        # a fix PR for one of the waiting issues counts whatever its body says later: only its start
        # makes an improvement
        fix = dict(pr, body="Closes #151.\n\nAn improvement of the parser too.")
        self.assertIn("PR #160", retro.should_kick(q, [fix], later))
        # an issue opened after the last run still starts the next run, improvement PR or not
        self.assertEqual(retro.should_kick(q, [improvement], done), "new since the last run: #150")

    def test_issue_worker_dev_task_of_a_report_point(self):
        # the issue-worker splits a report's points into dev-tasks (#146); the title names it even without the label
        t = "[issue-worker] dev-task: docs/notify.js: refuse a non-https link URL"
        self.assertEqual(retro.issue_kind(t, ["dev-task"]), "dev-task")
        self.assertEqual(retro.issue_kind(t, []), "dev-task")

    def test_the_file_a_dev_task_title_names(self):
        # `dev-task: <file>: <change>`: to the next colon, when it is a path; the retro's own
        # `[dev-task] <area>: <change> (the files)` and a title that goes straight to its words name none
        file = retro.dev_task_file
        self.assertEqual(file("[issue-worker] dev-task: process/failure-patterns.md: the ledger of 12-07"),
                         "process/failure-patterns.md")
        self.assertEqual(file("dev-task: docs/*.html: Content-Security-Policy on every page"), "docs/*.html")
        self.assertEqual(file("[issue-worker] dev-task: scripts/rcb.py"), "scripts/rcb.py")
        self.assertIsNone(file("[dev-task] analytics: an alert that overlaps the period (docs/analytics.js)"))
        self.assertIsNone(file("[issue-worker] dev-task: tests: more cases"))
        self.assertIsNone(file("dev-task: scripts/rcb.py and tests/test_rcb.py: fix"))
        self.assertIsNone(file("Map bug"))

    def test_a_dev_task_no_pr_of_the_worker_can_carry_is_not_its_work(self):
        # run 47697748075: #373, a row of the ledger, was taken for 21 minutes and its PR refused by the
        # safe output (process/failure-patterns.md was outside allowed-files until 2026-12-13); #332, on a PROTECTED
        # script, was left open in one comment by eight runs in two days. Neither is the worker's work.
        ledger = "[issue-worker] dev-task: process/retro-log.md: the numbers of 12-07 (PR #379 was shut)"
        gate = "[issue-worker] dev-task: scripts/workflow_change.py: tests before the compile and the lock compared"
        for t in (ledger, gate, "dev-task: AGENTS.md: reword a rule",
                  "dev-task: .github/workflows/workflow-maintainer.yaml: not a workflow source"):
            self.assertEqual(retro.issue_kind(t, ["dev-task"]), "managed", t)
        # a file its PR may change, and a title that names no file: the worker's, as before
        # since 2026-12-13 a workflow goes as a workflow-change issue, and the ledger is in its allowed-files
        for t in ("dev-task: tests/test_gate_rules.py: pin",
                  "dev-task: .github/workflows/update.yml: a staging line",
                  "[issue-worker] dev-task: process/failure-patterns.md: the ledger of 12-07",
                  "[issue-worker] dev-task: docs/notify.js: refuse a non-https link URL",
                  "dev-task: process/improvements.md: an item",
                  "[dev-task] analytics: an alert that overlaps the period (docs/analytics.js)",
                  "[issue-worker] dev-task: tests: more cases", "[dev-task] Cover rcb.status()"):
            self.assertEqual(retro.issue_kind(t, ["dev-task"]), "dev-task", t)
        made = lambda n, t, at: {"number": n, "title": t, "state": "open", "created_at": at, "labels": ["dev-task"]}
        pin = "dev-task: tests/test_gate_rules.py: pin"
        issues = [made(384, ledger, "2026-12-08T00:40:00Z"), made(332, gate, "2026-12-08T00:20:00Z"),
                  made(386, pin, "2026-12-08T00:10:00Z")]
        q = retro.queue(issues, [], "2026-12-08")
        self.assertEqual(q["actionable"], [386])
        self.assertEqual([x["kind"] for x in q["issues"]], ["dev-task", "managed", "managed"])
        self.assertIn("| #332 | managed (not the issue-worker's: scripts/workflow_change.py is one of the gate's PROTECTED scripts)"
                      " | none | none |", retro.queue_md(q))
        self.assertIn("| #384 | managed (not the issue-worker's: process/retro-log.md is outside its allowed-files)"
                      " | none | none |", retro.queue_md(q))
        self.assertIn("| #386 | dev-task | none | none |", retro.queue_md(q))
        # opened after the last run, it starts nothing; only work the worker can do is new work
        last = [{"status": "completed", "created_at": "2026-12-08T00:30:00Z"}]
        self.assertIsNone(retro.should_kick(retro.queue(issues[:1], [], "2026-12-08"), [], last))
        new = retro.queue(issues[:1] + [made(390, pin, "2026-12-08T00:50:00Z")], [], "2026-12-08")
        self.assertEqual(new["actionable"], [390])
        self.assertIn("new since the last run: #390", retro.should_kick(new, [], last))

    # the report of the Site check of 03:39 UTC on 2026-12-11 on #271, its two problem lines verbatim: the live
    # notification service alone
    SERVICE = ("- **live**: no answer before the page gave up on the service: net::ERR_ABORTED "
               "https://alerty-pl-cao.polandcentral.cloudapp.azure.com/alerty/alerts on 56 of 56 page views; no "
               "answer before the page gave up on the service: net::ERR_ABORTED "
               "https://alerty-pl-cao.polandcentral.cloudapp.azure.com/alerty/config on 6 of 56 page views; the "
               "pages fall back to the Pages copy of the data until it answers (server/, outside this repository)\n"
               "- **live**: the runner asked the service itself, with longer waits: no TCP connection to "
               "alerty-pl-cao.polandcentral.cloudapp.azure.com:443 within 5 s (ETIMEDOUT): the machine is off or "
               "unreachable, or a firewall drops the packets (server/, outside this repository)\n")
    OPEN = ("Site check of https://casper-assistant-ai.github.io/alerty-pl/ at 2026-12-11T03:39:23.906Z: "
            "1 page views with problems.\n\n### Live notification service (-)\n"
            "https://alerty-pl-cao.polandcentral.cloudapp.azure.com/alerty/\n\n")

    def site_error(self, report):
        return {"number": 271, "title": "Site check: problems on the live site", "state": "open",
                "created_at": "2026-11-27T13:46:22Z", "labels": ["site-error"], "report": report}

    def test_a_site_error_issue_that_is_the_live_service_alone_is_left_to_the_site_check(self):
        # with the service down from 11-30 on, 22 issue-worker runs left a comment on #271 from 12-07 to 12-11:
        # `server/` is outside what a PR may touch, and an issue closed for it comes back with the next report;
        # the Site check ends it with its first clean run
        report = self.OPEN + self.SERVICE + "\n<!-- site-check:725ac9af62a9 -->\n"
        q = retro.queue([self.site_error(report)], [], "2026-12-11")
        self.assertEqual(q["actionable"], [])
        self.assertEqual(q["issues"][0]["kind"], "managed")
        self.assertEqual(q["issues"][0]["left"], "its newest report holds the live notification service alone "
                         "(server/, outside this repository)")
        self.assertIn("| #271 | managed (not the issue-worker's: its newest report holds the live notification "
                      "service alone (server/, outside this repository)) | none | none |", retro.queue_md(q))
        # so no work waits and the day's improvement PR is due again; the issue starts no run
        self.assertTrue(q["improvement_due"])
        self.assertIsNone(retro.should_kick(q, [], []))
        # any other problem in the report is work: the body of #271, its first report (2026-11-27), holds a
        # 503 of the site's own file beside the service
        first = (self.OPEN + "### Historia (desktop)\nhttps://casper-assistant-ai.github.io/alerty-pl/historia.html"
                 "\n\n- **http**: 503 https://alerty.klioba.com/history.js\n- **content**: status strip: Ładowanie…\n"
                 + self.SERVICE)
        self.assertEqual(retro.queue([self.site_error(first)], [], "2026-12-11")["actionable"], [271])
        # the service answers the runner and the pages stay silent: the front end may be the cause
        answers = (self.OPEN + "- **live**: the runner asked the service itself, with longer waits: GET "
                   "https://alerty-pl-cao.polandcentral.cloudapp.azure.com/alerty/health answers HTTP 200 (ok: true): "
                   "the service answers the runner, so the pages' silence lies elsewhere (server/, outside this "
                   "repository)\n")
        self.assertEqual(retro.queue([self.site_error(answers)], [], "2026-12-11")["actionable"], [271])
        # a line that is not read here, and no report at all (not read, or a new issue): work, as before
        for unread in (self.SERVICE + "- tidy up the report\n", self.SERVICE + "- **live**\n", "", None):
            unread_q = retro.queue([self.site_error(unread)], [], "2026-12-11")
            self.assertEqual(unread_q["actionable"], [271], repr(unread))
            self.assertFalse(unread_q["improvement_due"])
        # a report on an issue of another kind changes nothing
        other = dict(self.site_error(report), labels=[], title="Map bug")
        self.assertEqual(retro.queue([other], [], "2026-12-11")["issues"][0]["kind"], "request")

    def test_the_newest_report_of_the_site_check_is_read_from_the_issue(self):
        # comments come oldest first: the last one that opens like a report is the newest, after any number of
        # the site-fixer's and the issue-worker's; when a page has none we walk back toward page 1 and fall
        # back to the issue's body when no comment holds one
        older, newer = self.OPEN.replace("03:39", "03:28") + self.SERVICE, self.OPEN + self.SERVICE
        fixer = {"body": "**Site fixer, run 48706627219:** no PR from this run.", "user": {"login": "github-actions[bot]"}}
        comments = [{"body": older}, fixer, {"body": newer}, fixer]
        calls = []

        def api(path, tok):
            calls.append(path)
            return ({"body": older, "comments": 276}, None) if path.endswith("/issues/271") else (comments, None)

        with mock.patch.object(retro, "api", side_effect=api):
            self.assertEqual(retro.site_report("o/r", "t", 271), newer)
        self.assertEqual(calls, ["/repos/o/r/issues/271", "/repos/o/r/issues/271/comments?per_page=100&page=3"])
        # page boundary: newest page(s) hold only site-fixer comments, so walk back toward page 1 and stop
        # once a report is found (page 1 is not fetched when page 2 already holds it)
        boundary_calls = []
        pages = {
            "/repos/o/r/issues/271": {"body": older, "comments": 301},
            "/repos/o/r/issues/271/comments?per_page=100&page=4": [fixer],
            "/repos/o/r/issues/271/comments?per_page=100&page=3": [fixer, fixer],
            "/repos/o/r/issues/271/comments?per_page=100&page=2": [{"body": older}, fixer, {"body": newer}, fixer],
        }

        def boundary_api(path, tok):
            boundary_calls.append(path)
            return pages[path], None

        with mock.patch.object(retro, "api", side_effect=boundary_api):
            self.assertEqual(retro.site_report("o/r", "t", 271), newer)
        self.assertEqual(boundary_calls, [
            "/repos/o/r/issues/271",
            "/repos/o/r/issues/271/comments?per_page=100&page=4",
            "/repos/o/r/issues/271/comments?per_page=100&page=3",
            "/repos/o/r/issues/271/comments?per_page=100&page=2",
        ])
        # fresh issue whose body holds the report while comments hold only site-fixer replies (site-check.yml
        # skips posting a duplicate report comment when the problem hash is unchanged): falls back to body
        body_calls = []

        def body_api(path, tok):
            body_calls.append(path)
            return ({"body": older, "comments": 2}, None) if path.endswith("/issues/271") else ([fixer, fixer], None)

        with mock.patch.object(retro, "api", side_effect=body_api):
            self.assertEqual(retro.site_report("o/r", "t", 271), older)
        self.assertEqual(body_calls, ["/repos/o/r/issues/271", "/repos/o/r/issues/271/comments?per_page=100&page=1"])
        # across a page boundary with no report comment on any page, also falls back to the issue's body
        with mock.patch.object(retro, "api", side_effect=[({"body": older, "comments": 101}, None),
                                                          ([fixer], None), ([fixer], None)]) as walked:
            self.assertEqual(retro.site_report("o/r", "t", 271), older)
        self.assertEqual([c.args[0] for c in walked.call_args_list], [
            "/repos/o/r/issues/271",
            "/repos/o/r/issues/271/comments?per_page=100&page=2",
            "/repos/o/r/issues/271/comments?per_page=100&page=1",
        ])
        # no comment: the body, when it is a report, without asking for comments
        with mock.patch.object(retro, "api", return_value=({"body": older, "comments": 0}, None)) as zero:
            self.assertEqual(retro.site_report("o/r", "t", 271), older)
        self.assertEqual(zero.call_count, 1)
        # None, which is work as before, for: a body that is no report (with or without non-report comments),
        # or a refused call on the issue or a comment page (must not fall back to a possibly stale body, and
        # must not end the first step)
        with mock.patch.object(retro, "api", return_value=({"body": "The map is blank.", "comments": 0}, None)):
            self.assertIsNone(retro.site_report("o/r", "t", 271))
        with mock.patch.object(retro, "api", side_effect=[({"body": "The map is blank.", "comments": 2}, None),
                                                          ([fixer], None)]):
            self.assertIsNone(retro.site_report("o/r", "t", 271))
        with mock.patch.object(retro, "api", side_effect=retro.ApiError("GitHub API 503 (x) on GET y")):
            self.assertIsNone(retro.site_report("o/r", "t", 271))
        with mock.patch.object(retro, "api", side_effect=[({"body": older, "comments": 2}, None),
                                                          retro.ApiError("GitHub API 503 (x) on GET y")]):
            self.assertIsNone(retro.site_report("o/r", "t", 271))
        # each open site-error issue gets its report; a closed one and one of another kind are not asked for
        live = {"number": 271, "title": "Site check: problems on the live site", "state": "open", "labels": ["site-error"]}
        done, request = dict(live, number=250, state="closed"), dict(live, number=300, labels=[], title="Map bug")
        with mock.patch.object(retro, "api", return_value=({"body": older, "comments": 0}, None)) as asked:
            out = retro.with_site_reports("o/r", "t", [live, done, request])
        self.assertEqual(out[0]["report"], older)
        self.assertNotIn("report", out[1])
        self.assertNotIn("report", out[2])
        self.assertEqual(asked.call_count, 1)

    def test_the_queue_command_reads_the_report_before_it_lists_the_issue(self):
        # the first step of the issue-worker: `retro.py queue` gives out #271 no more once its newest report
        # holds the service alone
        issue = {"number": 271, "title": "Site check: problems on the live site", "state": "open",
                 "created_at": "2026-11-27T13:46:22Z", "labels": ["site-error"]}
        report = {"body": self.OPEN + self.SERVICE, "comments": 0}
        with (mock.patch.object(retro, "token", return_value="t"),
              mock.patch.object(retro, "fetch", return_value=([], [], [issue], [])),
              mock.patch.object(retro, "api", return_value=(report, None)),
              contextlib.redirect_stdout(io.StringIO()) as out):
            retro.main(["queue"])
        self.assertIn("| #271 | managed (not the issue-worker's: its newest report holds the live notification "
                      "service alone (server/, outside this repository)) | none | none |", out.getvalue())

    def test_the_paths_are_read_from_the_workflow_sources(self):
        # allowed-files of issue-worker.md and PROTECTED of the gate, each read where it is kept: a copy in
        # retro.py would drift from a change the Workflow maintainer lands
        allowed, protected = retro.worker_paths()
        self.assertIn("scripts/**", allowed)
        self.assertIn("process/improvements.md", allowed)
        self.assertNotIn("process/**", allowed)
        self.assertTrue(protected.fullmatch("scripts/workflow_change.py"))
        self.assertTrue(protected.fullmatch("scripts/pr_rules.py"))
        self.assertFalse(protected.fullmatch("scripts/retro.py"))
        self.assertEqual(retro.dev_task_left("dev-task: server/app.py: a handler"),
                         "server/app.py is outside its allowed-files")
        self.assertIsNone(retro.dev_task_left("dev-task: codeql/javascript/queries/X.ql: a query"))
        self.assertIsNone(retro.dev_task_left("dev-task: scripts/rcb.py: a case"))
        # a source that gives no list holds no task back: one hidden that the worker could carry costs more
        with mock.patch.object(retro, "worker_paths", return_value=(None, None)):
            self.assertEqual(retro.issue_kind("[issue-worker] dev-task: AGENTS.md: reword", ["dev-task"]), "dev-task")
            self.assertEqual(retro.issue_kind("dev-task: scripts/workflow_change.py: x", ["dev-task"]), "dev-task")

    def test_improvement_due_once_a_day(self):
        q = retro.queue([], [], "2026-11-22")
        self.assertTrue(q["improvement_due"])
        done = [{"number": 30, "title": "[issue-worker] test: more cases",
                 "body": "Improvement PR (queue empty): changelog tests", "state": "open",
                 "created_at": "2026-11-22T08:00:00Z", "labels": ["agent"]}]
        self.assertFalse(retro.queue([], done, "2026-11-22")["improvement_due"])
        self.assertTrue(retro.queue([], done, "2026-11-23")["improvement_due"])
        fix = [dict(done[0], body="Fixes the parser. An improvement too.")]
        self.assertTrue(retro.queue([], fix, "2026-11-22")["improvement_due"])

    def test_rejected_prs_and_give_up(self):
        issues = [{"number": 40, "title": "Map bug", "state": "open", "labels": [],
                   "created_at": "2026-11-21T00:00:00Z"},
                  {"number": 41, "title": "Tooltip bug", "state": "open", "labels": [],
                   "created_at": "2026-11-21T01:00:00Z"}]
        closed = lambda n, ref: {"number": n, "title": "[issue-worker] fix: y", "body": f"Closes #{ref}",
                                 "state": "closed", "merged_at": None, "labels": ["agent"],
                                 "created_at": "2026-11-21T08:00:00Z"}
        merged = dict(closed(52, 41), merged_at="2026-11-21T09:00:00Z")
        q = retro.queue(issues, [closed(50, 40), closed(51, 40), closed(53, 41), merged], "2026-11-22")
        by = {x["number"]: x for x in q["issues"]}
        self.assertEqual(by[40]["rejected_prs"], [50, 51])
        self.assertEqual(by[41]["rejected_prs"], [53])
        self.assertEqual(q["give_up"], [40])
        self.assertFalse(q["improvement_due"])
        self.assertIn("| #40 | request | none | #50, #51 (give up: close the issue with the label agent-gave-up) |", retro.queue_md(q))

    def test_a_pr_that_only_mentions_an_issue_is_not_on_it(self):
        # run 45747367985: the process-doctor's open PR #197 only cited #163 in its body, so the queue
        # read the issue as «in work», neither actionable nor give-up, an hour after the gate had
        # handed it back; its closed #180, on another subject, was a rejected attempt on it. Only the
        # links GitHub makes count: a closing keyword before the number, or the number in the title.
        issues = [{"number": 163, "title": "dev-task: docs/*.html: Content-Security-Policy on every page",
                   "state": "open", "labels": ["dev-task"], "created_at": "2026-11-25T20:25:44Z"},
                  {"number": 146, "title": "[security-auditor] audit of 2026-11-25", "state": "open",
                   "labels": ["report"], "created_at": "2026-11-25T19:00:00Z"}]

        def pr(n, title, body, state, **extra):
            return {"number": n, "title": title, "body": body, "state": state,
                    "created_at": "2026-11-26T01:24:35Z", "labels": ["agent"], **extra}

        citing = "[process-doctor] chore(process): ledger of 11-26: quota, stale base, fan-out"
        body = ("Started for #190 (PR reviewer). #163 and #164-#166 opened at once at 20:25 UTC; the worker's PR "
                "for #163 was closed. Hardening point of security audit #146.")
        for prs in ([pr(197, citing, body, "open")], [pr(180, citing, body, "closed", merged_at=None)],
                    [pr(197, citing, body, "open"), pr(180, citing, body, "closed", merged_at=None)]):
            q = retro.queue(issues, prs, "2026-11-26")
            by = {x["number"]: x for x in q["issues"]}
            for n in (163, 146):
                self.assertEqual(by[n]["open_prs"], [], [p["number"] for p in prs])
                self.assertEqual(by[n]["rejected_prs"], [], [p["number"] for p in prs])
            self.assertEqual(q["actionable"], [163, 146])
            self.assertEqual(q["give_up"], [])
        self.assertIn("| #163 | dev-task | none | none |", retro.queue_md(q))
        # the links GitHub makes still count, for an open PR and for a rejected one alike
        csp = "[issue-worker] fix(site): Content-Security-Policy on every page"
        on_it = [(csp, "Closes #163. From #146 (security audit, «Hardening», point 2).", {163}),  # PR #202
                 (csp, "Closes #163 (from the security audit #146, «Hardening»: no page had a CSP).", {163}),  # #172
                 (csp, "FIXED casper-assistant-ai/alerty-pl#163; resolves "
                       "https://github.com/casper-assistant-ai/alerty-pl/issues/146", {163, 146}),
                 ("[issue-worker] fix(map): take the FIRMS fires from GIBS WMS again; WMTS served no FIRMS tile (#163)",
                  "The map page of #146.", {163})]
        for title, text, numbers in on_it:
            for state, key in (("open", "open_prs"), ("closed", "rejected_prs")):
                q = retro.queue(issues, [pr(202, title, text, state, merged_at=None)], "2026-11-26")
                by = {x["number"]: x for x in q["issues"]}
                for n in (163, 146):
                    self.assertEqual(by[n][key], [202] if n in numbers else [], (title, text, state, n))
        # a PR that only cites the issue, closed, is not a second rejected attempt on it
        q = retro.queue(issues, [pr(180, citing, body, "closed", merged_at=None),
                                 pr(172, csp, on_it[1][1], "closed", merged_at=None)], "2026-11-26")
        by = {x["number"]: x for x in q["issues"]}
        self.assertEqual(by[163]["rejected_prs"], [172])
        self.assertEqual(q["give_up"], [])

    def test_only_a_closing_keyword_before_the_number_links_a_pr(self):
        on = lambda title, body="": retro.works_on({"title": title, "body": body})
        for text in ("Closes #12", "closed #12.", "FIXED #12", "Resolve #12", "resolves: #12",
                     "fixed o/r#12", "closes https://github.com/o/r/issues/12",
                     "The worker closed #12."):  # prose counts, as it links on GitHub
            self.assertEqual(on("", text), {12}, text)
        self.assertEqual(on("", "Fix #12, fixes #13"), {12, 13})
        for text in ("From #12", "Refs #12", "PR #12", "Started for #12", "the audit #12", "#12 was closed",
                     "closed by #12", "closes PR #12", "prefix #12", "Fixed in #12",
                     "closed 22:55 UTC with no linked issue", "fixed 2 of them"):  # a number is not a reference
            self.assertEqual(on("", text), set(), text)
        self.assertEqual(on("[issue-worker] fix(map): fires again (#12)", "From #34"), {12})  # the title names it
        # a part of a big issue (issue-worker.md): in work while its PR is open, and no link that would close the issue
        self.assertEqual(on("[issue-worker] refactor(site): common.js reads the Pages copy alone (part of #12)", "What is left: app.js."), {12})
        self.assertEqual(on("[issue-worker] fix(site): CSP", "Closes #12\n#34 stays open"), {12})
        # the keyword ends the title and the number opens the body: two fields, so no link
        self.assertEqual(on("The gate closed", "#12"), set())


class GaveUp(unittest.TestCase):
    """The give-up ladder: the worker labels, the retro reads the label, the daily status lists it."""
    SINCE = "2026-11-22T00:00:00Z"

    def closed(self, n, closed_at, labels=("agent-gave-up",), **extra):
        return dict({"number": n, "title": f"Issue {n}", "state": "closed", "closed_at": closed_at,
                     "html_url": f"https://github.com/o/r/issues/{n}", "labels": list(labels)}, **extra)

    def test_only_closed_labelled_issues_since_the_window_newest_first(self):
        issues = [
            self.closed(1, "2026-11-22T05:00:00Z"),
            self.closed(2, "2026-11-23T05:00:00Z"),
            self.closed(3, "2026-11-21T23:59:59Z"),                      # before the window
            self.closed(4, "2026-11-23T01:00:00Z", labels=("bug",)),     # closed with another reason
            self.closed(5, "2026-11-23T02:00:00Z", pull_request=True),   # a PR carrying the label
            dict(self.closed(6, None), state="open"),                    # reopened by a human
        ]
        got = retro.gave_up(issues, self.SINCE)
        self.assertEqual([x["number"] for x in got], [2, 1])
        self.assertEqual(got[0], {"number": 2, "title": "Issue 2", "closed_at": "2026-11-23T05:00:00Z",
                                  "url": "https://github.com/o/r/issues/2"})

    def test_issues_the_retro_log_names_are_handled_once(self):
        log = ("| 2026-11-22 | 70% | 7 | 3 | block refreshed; Gave up: #1 split into #20 #21, #7 lesson |\n"
               "| 2026-11-23 | 69% | 11 | 5 | no change; PR #2 merged |\n")  # #2 here is not a give-up
        self.assertEqual(retro.handled_numbers(log), {1, 20, 21, 7})
        issues = [self.closed(1, "2026-11-22T05:00:00Z"), self.closed(2, "2026-11-23T05:00:00Z")]
        got = retro.gave_up(issues, self.SINCE, retro.handled_numbers(log))
        self.assertEqual([x["number"] for x in got], [2])
        self.assertEqual(retro.handled_numbers(""), set())

    def test_markdown_lists_each_issue_or_says_none(self):
        items = retro.gave_up([self.closed(2, "2026-11-23T05:00:00Z")], self.SINCE)
        md = retro.gave_up_md(items, self.SINCE)
        self.assertIn("1 issue(s) the issue-worker gave up on", md)
        self.assertIn("- #2 Issue 2 (closed 2026-11-23T05:00:00Z) https://github.com/o/r/issues/2", md)
        self.assertIn("No issue closed with the label agent-gave-up", retro.gave_up_md([], self.SINCE))

    def test_the_queue_marker_names_the_label_the_worker_must_use(self):
        issues = [{"number": 40, "title": "Map bug", "state": "open", "labels": [], "created_at": "2026-11-21T00:00:00Z"}]
        closed = lambda n: {"number": n, "title": "[issue-worker] fix: y", "body": "Closes #40", "state": "closed",
                            "merged_at": None, "labels": ["agent"], "created_at": "2026-11-21T08:00:00Z"}
        q = retro.queue(issues, [closed(50), closed(51)], "2026-11-22")
        self.assertEqual(q["give_up"], [40])
        self.assertIn(f"close the issue with the label {retro.GAVE_UP_LABEL}", retro.queue_md(q))
        self.assertEqual(retro.GAVE_UP_LABEL, "agent-gave-up")

    def test_workflows_use_the_same_label(self):
        wf = Path(__file__).resolve().parent.parent / ".github" / "workflows"
        for name in ("issue-worker.md", "process-retro.md", "daily-status.md"):
            self.assertIn(retro.GAVE_UP_LABEL, (wf / name).read_text(encoding="utf-8"), name)
        self.assertRegex((wf / "issue-worker.md").read_text(encoding="utf-8"),
                         r"add-labels:\s*\n\s*allowed: \[agent-gave-up\]")


if __name__ == "__main__":
    unittest.main()
