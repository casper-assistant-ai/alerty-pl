import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import agent_retry as ar

UTC = dt.UTC
# Claude Code's own records from issue-worker run 45684338261 (2026-11-25, the 5-hour quota of z.ai),
# shortened; the API log of a job has the timestamp, `gh run view --log` adds "job<TAB>step<TAB>".
QUOTA_LOG = (
    '2026-11-25T19:24:01.96Z {"type":"user","message":{"content":[{"type":"tool_result","content":"[1308][Usage limit '
    'reached for 5 hour. Your limit will reset at 2026-11-25 10:00:00] quoted from AGENTS.md"}]}}\n'
    'agent\tExecute Claude Code CLI\t2026-11-25T19:27:44.96Z {"type":"assistant","message":{"model":"<synthetic>",'
    '"content":[{"type":"text","text":"API Error: Request rejected (429) \\u00b7 [1308][Usage limit reached for 5 hour. '
    'Your limit will reset at 2026-11-26 04:01:55][20261126032744a932d41421574474]"}]},"error":"rate_limit",'
    '"is_api_error_message":true,"api_error_status":429}\n'
    '2026-11-25T19:29:26.40Z {"type":"result","subtype":"success","is_error":true,"terminal_reason":"api_error",'
    '"api_error_status":429,"result":"API Error: Request rejected (429) \\u00b7 [1308][Usage limit reached for 5 hour. '
    'Your limit will reset at 2026-11-26 04:01:55][202611260329256bddf080d53c40cc]"}\n'
    '2026-11-25T19:30:35.27Z ##[error]Agent execution exited with code 1\n'
)
# An older Claude Code result record (no terminal_reason), from test_agent_failures.py.
OVERLOAD_LOG = (
    '2026-11-24T05:06:51.1Z {"type":"result","subtype":"success","is_error":true,"num_turns":1,"result":"API Error: 529 '
    '[1305][The service may be temporarily overloaded, please try again later][202611241306501fb03f8bfc3c428e]. '
    'This is a server-side issue"}\n'
)
# The session quoted an API error but ended normally (a later turn limit is not a provider limit).
QUOTED_ONLY_LOG = (
    '2026-11-24T05:00:00Z {"type":"user","message":{"content":[{"type":"tool_result","content":"API Error: 529 [1305]"}]}}\n'
    '2026-11-24T05:10:00Z {"type":"result","subtype":"error_max_turns","is_error":true,"result":"max turns"}\n'
)
PR_SENT_LOG = OVERLOAD_LOG + (
    '2026-11-24T05:05:00Z {"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1",'
    '"name":"mcp__safeoutputs__create_pull_request","input":{}}]}}\n'
)
COMMENT_SENT_LOG = OVERLOAD_LOG + (
    '2026-11-24T05:05:00Z {"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1",'
    '"name":"mcp__safeoutputs__add_comment","input":{}}]}}\n'
)

AGENT_FAILED = [{"name": "agent", "conclusion": "failure", "steps": [{"name": "Execute Claude Code CLI", "conclusion": "failure"}]},
                {"name": "conclusion", "conclusion": "failure", "steps": [{"name": "Handle agent failure", "conclusion": "failure"}]}]
PARSER_ONLY = [{"name": "agent", "conclusion": "failure", "steps": [{"name": "Parse agent logs for step summary", "conclusion": "failure"}]}]
# A run the quota gate skipped (scripts/zai_gate.py, since d71a240): the step fails but is continue-on-error,
# so the job passes and the agent job is skipped; the run ends `success` in seconds.
GATE_SKIPPED = [{"name": "pre_activation", "conclusion": "success", "steps": [{"name": "z.ai quota gate", "conclusion": "failure"}]},
                {"name": "agent", "conclusion": "skipped", "steps": []}]
# The pre_activation job's log: the notice of the step «z.ai quota gate», its time in UTC.
GATE_LOG = ('2026-11-27T07:57:10.1234567Z ::notice title=z.ai quota::5-hour quota 93% used, this agent\'s limit '
            'is 60%; resets at 12:08 UTC; run skipped\n')


def run(i, at, conclusion="failure", status="completed", event="schedule", attempt=1, title="Issue worker", ended=None):
    return {"id": i, "created_at": at, "updated_at": ended or at, "status": status, "conclusion": conclusion,
            "event": event, "run_attempt": attempt, "display_title": title, "html_url": f"https://example.test/{i}"}


def skipped(i, at, title="Daily status", event="schedule", attempt=1):
    """A scheduled run the quota gate skipped at `at`: success ten seconds later, at attempt 1."""
    ended = (dt.datetime.fromisoformat(at.replace("Z", "+00:00")) + dt.timedelta(seconds=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return run(i, at, conclusion="success", event=event, attempt=attempt, title=title, ended=ended)


def at(minute):
    return dt.datetime(2026, 11, 27, *map(int, minute.split(":")), tzinfo=UTC)


class ApiError(unittest.TestCase):
    def test_quota_with_reset_in_beijing_time(self):
        e = ar.api_error(QUOTA_LOG)
        self.assertEqual((e["status"], e["code"]), (429, "1308"))
        self.assertEqual(e["reset"].astimezone(UTC), dt.datetime(2026, 11, 25, 20, 1, 55, tzinfo=UTC))

    def test_old_result_record_without_terminal_reason(self):
        e = ar.api_error(OVERLOAD_LOG)
        self.assertEqual((e["status"], e["code"], e["reset"]), (529, "1305", None))

    def test_quoted_errors_do_not_count(self):
        self.assertIsNone(ar.api_error(QUOTED_ONLY_LOG))
        self.assertIsNone(ar.api_error(""))

    def test_session_that_went_on_after_an_error(self):
        ok = '2026-11-24T05:20:00Z {"type":"result","subtype":"success","is_error":false,"result":"done"}\n'
        self.assertIsNone(ar.api_error(OVERLOAD_LOG + ok))

    def test_other_status_is_not_a_limit(self):
        log = '2026-11-24T05:00:00Z {"type":"result","is_error":true,"terminal_reason":"api_error","api_error_status":401,"result":"API Error: 401"}\n'
        self.assertIsNone(ar.api_error(log))


class Outputs(unittest.TestCase):
    def test_sent_and_harmless(self):
        self.assertEqual(ar.sent_outputs(PR_SENT_LOG), ["create_pull_request"])
        self.assertEqual(ar.sent_outputs(COMMENT_SENT_LOG), [])
        self.assertEqual(ar.sent_outputs(QUOTA_LOG), [])


class Decide(unittest.TestCase):
    def setUp(self):
        self.failed = run(1, "2026-11-25T19:21:11Z", ended="2026-11-25T19:33:30Z")

    def test_quota_waits_for_the_reset_then_retries(self):
        v, why, due = ar.decide(self.failed, [self.failed], AGENT_FAILED, QUOTA_LOG, dt.datetime(2026, 11, 25, 19, 40, tzinfo=UTC))
        self.assertEqual((v, due), ("wait", dt.datetime(2026, 11, 25, 20, 2, 55, tzinfo=UTC)))
        self.assertIn("[1308]", why)
        v, _, _ = ar.decide(self.failed, [self.failed], AGENT_FAILED, QUOTA_LOG, dt.datetime(2026, 11, 25, 20, 3, tzinfo=UTC))
        self.assertEqual(v, "retry")

    def test_overload_retries_ten_minutes_after_the_failure(self):
        now = dt.datetime(2026, 11, 25, 19, 40, tzinfo=UTC)
        v, _, due = ar.decide(self.failed, [self.failed], AGENT_FAILED, OVERLOAD_LOG, now)
        self.assertEqual((v, due), ("wait", dt.datetime(2026, 11, 25, 19, 43, 30, tzinfo=UTC)))
        self.assertEqual(ar.decide(self.failed, [self.failed], AGENT_FAILED, OVERLOAD_LOG, now + dt.timedelta(minutes=5))[0], "retry")

    def test_skips(self):
        now = dt.datetime(2026, 11, 25, 21, 0, tzinfo=UTC)
        self.assertEqual(ar.decide(self.failed, [self.failed], PARSER_ONLY, QUOTA_LOG, now)[0], "skip")
        self.assertEqual(ar.decide(self.failed, [self.failed], AGENT_FAILED, QUOTED_ONLY_LOG, now)[0], "skip")
        v, why, _ = ar.decide(self.failed, [self.failed], AGENT_FAILED, PR_SENT_LOG, now)
        self.assertEqual(v, "skip")
        self.assertIn("create_pull_request", why)
        self.assertEqual(ar.decide(self.failed, [self.failed], AGENT_FAILED, COMMENT_SENT_LOG, now)[0], "retry")

    def test_a_newer_run_for_the_same_work_supersedes_it(self):
        now = dt.datetime(2026, 11, 25, 21, 0, tzinfo=UTC)
        manual = run(2, "2026-11-25T19:57:04Z", conclusion=None, status="in_progress", event="workflow_dispatch")
        v, why, _ = ar.decide(self.failed, [manual, self.failed], AGENT_FAILED, QUOTA_LOG, now)
        self.assertEqual((v, why), ("skip", "run 2 came after it"))
        # a newer failed run is the one to re-run: re-running both put two workers on #146 (25.11.2026)
        again = run(4, "2026-11-25T19:55:00Z")
        self.assertEqual(ar.decide(self.failed, [again, self.failed], AGENT_FAILED, QUOTA_LOG, now)[:2],
                         ("skip", "run 4 came after it"))
        self.assertEqual(ar.decide(again, [again, self.failed], AGENT_FAILED, QUOTA_LOG, now)[0], "retry")
        # a run for another issue, or a cancelled one, does not
        other = run(3, "2026-11-25T19:50:00Z", event="issues", title="Fix #150", conclusion="success")
        stopped = run(5, "2026-11-25T19:52:00Z", conclusion="cancelled")
        self.assertEqual(ar.decide(self.failed, [stopped, other, self.failed], AGENT_FAILED, QUOTA_LOG, now)[0], "retry")


class Candidates(unittest.TestCase):
    def test_only_recent_failed_runs_with_attempts_left(self):
        now = dt.datetime(2026, 11, 25, 21, 0, tzinfo=UTC)
        runs = [run(1, "2026-11-25T20:00:00Z"), run(2, "2026-11-25T20:00:00Z", attempt=3),
                run(3, "2026-11-25T20:00:00Z", conclusion="success", ended="2026-11-25T20:04:00Z"),
                run(4, "2026-11-25T05:00:00Z"), run(5, "2026-11-25T20:00:00Z", conclusion="cancelled"),
                run(6, "2026-11-25T20:30:00Z", attempt=2)]
        self.assertEqual([r["id"] for r in ar.candidates(runs, now, 12)], [1, 6])
        self.assertEqual([r["id"] for r in ar.candidates(runs, now, 12, skipped=False)], [1, 6])


class GateSkip(unittest.TestCase):
    """A run the quota gate skipped is re-run once, half an hour after the reset its notice names."""

    def setUp(self):
        self.one = skipped(9, "2026-11-27T10:52:00Z")

    def test_waits_half_an_hour_after_the_reset_then_retries(self):
        v, why, due = ar.decide(self.one, [self.one], GATE_SKIPPED, GATE_LOG, at("12:09"))
        self.assertEqual((v, due), ("wait", at("12:38")))
        self.assertIn("quota gate", why)
        self.assertEqual(ar.decide(self.one, [self.one], GATE_SKIPPED, GATE_LOG, at("12:39"))[0], "retry")

    def test_the_reset_may_be_on_the_next_day(self):
        late = skipped(10, "2026-11-27T22:55:00Z")
        self.assertEqual(ar.gate_reset(GATE_LOG.replace("12:08", "01:05"), late), dt.datetime(2026, 11, 28, 1, 5, tzinfo=UTC))

    def test_no_notice_is_not_the_gate_and_an_unknown_reset_waits_half_an_hour(self):
        self.assertEqual(ar.decide(self.one, [self.one], GATE_SKIPPED, "", at("12:09"))[:2],
                         ("skip", "not the quota gate that skipped it"))
        v, _, due = ar.decide(self.one, [self.one], GATE_SKIPPED, GATE_LOG.replace("12:08", "?"), at("11:00"))
        self.assertEqual((v, due), ("wait", at("11:22") + dt.timedelta(seconds=10)))

    def test_a_newer_run_supersedes_it(self):
        newer = skipped(10, "2026-11-27T12:00:00Z")
        self.assertEqual(ar.decide(self.one, [newer, self.one], GATE_SKIPPED, GATE_LOG, at("12:39"))[:2],
                         ("skip", "run 10 came after it"))
        self.assertEqual(ar.decide(newer, [newer, self.one], GATE_SKIPPED, GATE_LOG, at("12:39"))[0], "retry")

    def test_only_the_short_successes_at_attempt_1(self):
        ran = run(11, "2026-11-27T11:00:00Z", conclusion="success", ended="2026-11-27T11:04:00Z", title="Daily status")
        again = skipped(12, "2026-11-27T11:30:00Z", attempt=2)   # re-run and skipped again: once is enough
        old = skipped(13, "2026-11-26T10:52:00Z")
        self.assertEqual([r["id"] for r in ar.candidates([ran, again, old, self.one], at("12:00"), 12)], [9])
        self.assertEqual(ar.candidates([self.one], at("12:00"), 12, skipped=False), [])
        # a success whose agent job ran is dropped at the decision, with the log of no job
        ran = run(11, "2026-11-27T11:00:00Z", conclusion="success", ended="2026-11-27T11:00:30Z")
        self.assertEqual(ar.decide(ran, [ran], [{"name": "agent", "conclusion": "success"}], "", at("12:00"))[0], "skip")

    def test_scan_reads_the_gate_log_not_the_agent_log_and_leaves_the_pr_gate_pairs_alone(self):
        wfs = [{"id": 1, "name": "Daily status"}, {"id": 2, "name": "PR reviewer"}]
        runs = {1: [self.one], 2: [skipped(21, "2026-11-27T11:30:00Z", title="PR reviewer", event="workflow_dispatch")]}
        asked, started = [], []
        saved = (ar.agents, ar.gh, ar.agent_log, ar.gate_log, ar.rerun)
        try:
            ar.agents = lambda repo: wfs
            ar.gh = lambda path, raw=False: (asked.append(path) or {"jobs": GATE_SKIPPED}) if "/jobs" in path else \
                {"workflow_runs": runs[int(path.split("/workflows/")[1].split("/")[0])]}
            ar.agent_log = lambda repo, jobs: self.fail("the agent job never ran")
            ar.gate_log = lambda repo, jobs: GATE_LOG
            ar.rerun = lambda repo, rid, post=None: started.append(rid)
            lines, nxt = ar.scan("o/r", at("12:39"), 12, False, set(), {})
            self.assertEqual(started, [9])
            self.assertEqual(asked, ["repos/o/r/actions/runs/9/attempts/1/jobs?per_page=100"])
            self.assertIn("skipped by the quota gate, quota reset at 2026-11-27T12:08:00Z", lines[0])
            self.assertIsNone(nxt)
        finally:
            ar.agents, ar.gh, ar.agent_log, ar.gate_log, ar.rerun = saved

    def test_two_skipped_dailies_of_one_hole_go_one_a_pass(self):
        wfs = [{"id": 1, "name": "Daily status"}, {"id": 2, "name": "Process retro"}]
        runs = {1: [self.one], 2: [skipped(12, "2026-11-27T11:31:00Z", title="Process retro")]}
        started = []
        saved = (ar.agents, ar.gh, ar.agent_log, ar.gate_log, ar.rerun)
        try:
            ar.agents = lambda repo: wfs
            ar.gh = lambda path, raw=False: ({"jobs": GATE_SKIPPED} if "/jobs" in path
                                             else {"workflow_runs": runs[int(path.split("/workflows/")[1].split("/")[0])]})
            ar.agent_log = lambda repo, jobs: ""
            ar.gate_log = lambda repo, jobs: GATE_LOG
            ar.rerun = lambda repo, rid, post=None: started.append(rid)
            seen, logs = set(), {}
            lines, nxt = ar.scan("o/r", at("12:39"), 12, False, seen, logs)
            self.assertEqual((started, nxt), ([9], at("12:44")))
            self.assertIn("waits 5 minutes", lines[1])
            ar.scan("o/r", nxt, 12, False, seen, logs)
            self.assertEqual(started, [9, 12])
        finally:
            ar.agents, ar.gh, ar.agent_log, ar.gate_log, ar.rerun = saved


class Stagger(unittest.TestCase):
    """After a quota reset only one waiting run is re-run per pass (11-27: a burst met 429 [1302])."""

    def test_one_rerun_per_pass(self):
        now = dt.datetime(2026, 11, 25, 20, 10, tzinfo=UTC)
        wfs = [{"id": 1, "name": "Issue worker"}, {"id": 2, "name": "PR fixer"}]
        runs = {1: [run(11, "2026-11-25T19:21:11Z", ended="2026-11-25T19:33:30Z")],
                2: [run(21, "2026-11-25T19:22:11Z", ended="2026-11-25T19:34:30Z", title="PR fixer")]}
        started = []
        saved = (ar.agents, ar.gh, ar.agent_log, ar.rerun)
        try:
            ar.agents = lambda repo: wfs
            ar.gh = lambda path, raw=False: ({"jobs": AGENT_FAILED} if "/jobs" in path
                                             else {"workflow_runs": runs[int(path.split("/workflows/")[1].split("/")[0])]})
            ar.agent_log = lambda repo, jobs: QUOTA_LOG
            ar.rerun = lambda repo, rid, post=None: started.append(rid)
            seen, logs = set(), {}
            lines, nxt = ar.scan("o/r", now, 12, False, seen, logs)
            self.assertEqual(started, [11])
            self.assertEqual(nxt, now + ar.STAGGER)
            self.assertIn("waits 5 minutes", lines[1])
            ar.scan("o/r", nxt, 12, False, seen, logs)
            self.assertEqual(started, [11, 21])
        finally:
            ar.agents, ar.gh, ar.agent_log, ar.rerun = saved


if __name__ == "__main__":
    unittest.main()
