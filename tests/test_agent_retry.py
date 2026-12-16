import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import agent_failures as af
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
# A Pi session (runs of 2026-12-14 to 16), its agent job green although the model refused it for good.
GREEN = [{"name": "agent", "id": 71, "conclusion": "success", "steps": [{"name": "Execute Pi CLI", "conclusion": "success"}]},
         {"name": "conclusion", "id": 72, "conclusion": "failure", "steps": [{"name": "Handle agent failure", "conclusion": "failure"}]}]
NO_OUTPUT = [{"message": "The workflow recorded a report_incomplete signal; … Collector classification: missing_terminal_safe_output."}]
GAVE_UP = [{"message": "Agent reported that it could not complete the task (report_incomplete)."}]


def noted(annotations=NO_OUTPUT):
    jobs = json.loads(json.dumps(GREEN))
    af.note_unfinished(jobs, annotations)
    return jobs


def pi(at, kind, **rec):
    return f"2026-12-16T{at}.1Z " + json.dumps({"type": kind, **rec}, separators=(",", ":")) + "\n"


def answer(asked, got, stop="toolUse", error=None):
    return pi(asked, "turn_start") + pi(got, "message_end", message={"role": "assistant", "stopReason": stop, "errorMessage": error})


def call(at, name, **args):
    return pi(at, "tool_execution_start", toolName=name, args=args)


SETTLED = pi("10:30:00", "agent_settled")
REFUSED_LOG = answer("10:00:00", "10:01:00") + answer("10:01:01", "10:01:02", "error", '429 {"status":429,"title":"Too Many Requests"}') + SETTLED
SLOW_LOG = ("".join(answer(f"10:{2 * i:02}:00", f"10:{2 * i + 1:02}:40") for i in range(10))
            + "2026-12-16T10:20:00.1Z ##[error]The action 'Execute Pi CLI' has timed out after 20 minutes.\n")
CUT_LOG = answer("10:00:00", "10:03:00", "length") + SETTLED
STOPPED_LOG = answer("10:00:00", "10:00:30") + answer("10:00:31", "10:01:00", "stop") + SETTLED


def run(i, at, conclusion="failure", status="completed", event="schedule", attempt=1, title="Issue worker", ended=None):
    return {"id": i, "created_at": at, "updated_at": ended or at, "status": status, "conclusion": conclusion,
            "event": event, "run_attempt": attempt, "display_title": title, "html_url": f"https://example.test/{i}",
            "head_sha": "0ld"}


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


class Pi(unittest.TestCase):
    """A Pi session the model refused, kept waiting or cut is started again; what the agent did itself is not."""

    def setUp(self):
        self.run = run(1, "2026-12-16T10:00:00Z", ended="2026-12-16T10:30:00Z", title="Process doctor")

    def decide(self, log, jobs=None, attempt=1, minute=45, hour=11):
        return ar.decide(dict(self.run, run_attempt=attempt), [self.run], jobs or noted(), log,
                         dt.datetime(2026, 12, 16, hour, minute, tzinfo=UTC))

    def test_a_refusal_is_tried_twice_more(self):
        self.assertEqual(self.decide(REFUSED_LOG)[:2], ("retry", "the model refused: 429"))
        self.assertEqual(self.decide(REFUSED_LOG, attempt=2)[0], "retry")
        v, why, due = self.decide(REFUSED_LOG, hour=10, minute=35)
        self.assertEqual((v, due), ("wait", dt.datetime(2026, 12, 16, 10, 40, tzinfo=UTC)))
        self.assertIn("retry at 2026-12-16T10:40:00Z", why)

    def test_a_slow_model_a_cut_answer_and_a_session_that_stopped_are_tried_once_more(self):
        for log, why in ((SLOW_LOG, "the model was too slow"), (CUT_LOG, "the model's last answer was cut"),
                         (STOPPED_LOG, "the session stopped without a final output")):
            jobs = AGENT_FAILED if log is SLOW_LOG else None
            self.assertEqual(self.decide(log, jobs)[:2], ("retry", why))
            self.assertEqual(self.decide(log, jobs, hour=10, minute=50)[2], dt.datetime(2026, 12, 16, 11, 0, tzinfo=UTC))
            self.assertEqual(self.decide(log, jobs, attempt=2)[:2], ("skip", f"{why}, attempt 2 of 2"))

    def test_what_is_not_the_models_doing(self):
        # the handler failed for another reason: the agent did its work
        self.assertEqual(self.decide(REFUSED_LOG, noted([]))[:2], ("skip", "the agent job did not fail"))
        # it gave up with a reason in good time: the process-doctor reads why
        gave_up = answer("10:00:00", "10:00:30") + call("10:00:30", "mcp__safeoutputs__report_incomplete", reason="no write access") + SETTLED
        self.assertEqual(self.decide(gave_up, noted(GAVE_UP))[:2], ("skip", "the model was not the cause"))
        # quick answers up to the limit: the task is too big for it
        busy = ("".join(answer(f"10:{i:02}:00", f"10:{i:02}:20") for i in range(20))
                + "2026-12-16T10:20:00.1Z ##[error]The action 'Execute Pi CLI' has timed out after 20 minutes.\n")
        self.assertEqual(self.decide(busy, AGENT_FAILED)[:2], ("skip", "the model was not the cause"))

    def test_outputs_already_sent(self):
        for sent in (call("10:00:40", "mcp__safeoutputs__create_issue"), call("10:00:40", "codemode", code="await tools.mcp__safeoutputs__create_issue({})"),
                     call("10:00:40", "bash", command="echo x && safeoutputs create_issue '{}'")):
            self.assertEqual(self.decide(sent + REFUSED_LOG)[:2], ("skip", "outputs already sent: create_issue"))
        self.assertEqual(self.decide(call("10:00:40", "mcp__safeoutputs__add_comment") + REFUSED_LOG)[0], "retry")

    def test_runs_of_a_branch_are_left_alone(self):
        tried = dict(self.run, head_branch="toolchain/v1.5.0")
        now = dt.datetime(2026, 12, 16, 11, 0, tzinfo=UTC)
        self.assertEqual(ar.candidates([tried, dict(self.run, head_branch="main")], now, 12), [dict(self.run, head_branch="main")])
        self.assertIsNone(ar.superseded(self.run, [dict(tried, id=2, created_at="2026-12-16T10:40:00Z")]))

    def scan(self, event, changed, name="Process doctor", keeper="2026-12-16T10:20:00Z", now=None, log=REFUSED_LOG):
        """One scan over one failed run of `event`: what it started. `changed`: main has another lock file than the
        commit of the run. The Model keeper ran last at `keeper`."""
        asked, started = [], []
        saved = (ar.agents, ar.gh, ar._post)
        answers = {"/workflows/5/runs?": {"workflow_runs": [dict(self.run, event=event)]}, "/jobs?": {"jobs": json.loads(json.dumps(GREEN))},
                   "/check-runs/72/annotations": NO_OUTPUT, "/jobs/71/logs": log,
                   "/agent-models.yml/runs": {"workflow_runs": [{"created_at": keeper}] if keeper else []},
                   "/contents/x.lock.yml?ref=0ld": {"sha": "a"}, "/contents/x.lock.yml?ref=main": {"sha": "b" if changed else "a"}}
        try:
            ar.agents = lambda repo: [{"id": 5, "name": name, "path": "x.lock.yml"}]
            ar.gh = lambda path, raw=False: (asked.append(path), next(v for k, v in answers.items() if k in path))[1]
            ar._post = lambda args, post=None: started.append(args[2])
            lines, _ = ar.scan("o/r", now or dt.datetime(2026, 12, 16, 11, 0, tzinfo=UTC), 12, False, set(), {})
            return started, lines
        finally:
            ar.agents, ar.gh, ar._post = saved

    def test_a_run_whose_workflow_changed_since_is_dispatched_anew(self):
        # a re-run keeps the lock file of its own commit, so it would meet the same model again
        started, lines = self.scan("schedule", True)
        self.assertEqual(started, ["repos/o/r/actions/workflows/5/dispatches"])
        self.assertIn("a new run started on main", lines[0])
        self.assertEqual(self.scan("workflow_dispatch", True)[0], started)
        rerun = ["repos/o/r/actions/runs/1/rerun"]
        self.assertEqual(self.scan("schedule", False)[0], rerun)                             # the same file
        self.assertEqual(self.scan("workflow_run", True)[0], rerun)                          # only a re-run keeps its event
        self.assertEqual(self.scan("workflow_dispatch", True, "CI doctor")[0], rerun)        # and its input


    def test_a_run_its_model_ended_starts_the_model_keeper(self):
        rerun, wake = "repos/o/r/actions/runs/1/rerun", "repos/o/r/actions/workflows/agent-models.yml/dispatches"
        started, lines = self.scan("schedule", False, keeper="2026-12-16T09:25:00Z")
        self.assertEqual(started, [rerun, wake])
        self.assertIn("the Model keeper started", lines[-1])
        self.assertEqual(self.scan("schedule", False, keeper=None)[0], [rerun, wake])        # it never ran
        self.assertEqual(self.scan("schedule", False)[0], [rerun])                           # it ran within the hour
        day = dt.datetime(2026, 12, 16, 13, 0, tzinfo=UTC)
        self.assertEqual(self.scan("schedule", False, keeper=None, now=day)[0], [rerun])     # the failure is hours old
        gave_up = answer("10:00:00", "10:00:30") + call("10:00:30", "mcp__safeoutputs__report_incomplete", reason="no access") + SETTLED
        self.assertEqual(self.scan("schedule", False, keeper=None, log=gave_up)[0], [])      # not the model's doing


class Stagger(unittest.TestCase):
    """After a quota reset only one waiting run is re-run per pass (11-27: a burst met 429 [1302])."""

    def test_one_rerun_per_pass(self):
        now = dt.datetime(2026, 11, 25, 20, 10, tzinfo=UTC)
        wfs = [{"id": 1, "name": "Issue worker", "path": "a"}, {"id": 2, "name": "PR fixer", "path": "b"}]
        runs = {1: [run(11, "2026-11-25T19:21:11Z", ended="2026-11-25T19:33:30Z")],
                2: [run(21, "2026-11-25T19:22:11Z", ended="2026-11-25T19:34:30Z", title="PR fixer")]}
        started = []
        saved = (ar.agents, ar.gh, ar.agent_log, ar.rerun)
        try:
            ar.agents = lambda repo: wfs
            ar.gh = lambda path, raw=False: ({"sha": "a"} if "/contents/" in path else {"jobs": AGENT_FAILED} if "/jobs" in path
                                             else {"workflow_runs": [{"created_at": "2026-11-25T20:00:00Z"}]} if ar.KEEPER in path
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
