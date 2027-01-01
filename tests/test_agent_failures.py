import datetime as dt
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import agent_failures as af

# Lines as they stand in real gh-aw v1.2.2 agent job logs of this repository (24.11.2026).
TIMEOUT_LOG = """2026-11-24T10:37:43.4632609Z {"type":"system","subtype":"thinking_tokens","estimated_tokens":3171}
2026-11-24T10:37:43.7999968Z ##[error]The action 'Execute Claude Code CLI' has timed out after 30 minutes.
2026-11-24T10:38:01.0510167Z ##[error]ERR_API: Maximum call stack size exceeded
2026-11-24T10:38:05.8852935Z Set output 'ai_credits_rate_limit_error'
"""
OVERLOAD_LOG = """2026-11-24T05:06:51.1Z {"type":"result","subtype":"success","is_error":true,"num_turns":1,"result":"API Error: 529 [1305][The service may be temporarily overloaded, please try again later][202611241306501fb03f8bfc3c428e]. This is a server-side issue"}
2026-11-24T05:06:57.6Z {"type":"assistant","message":"API Error: 529 [1305][The service may be temporarily overloaded, please try again later][20261124130657d6d1b2b00ed94dca]. This is a server-side issue"}
2026-11-24T05:07:00.5374996Z ##[error]Agent execution exited with code 1
2026-11-24T05:07:00.5385095Z ##[error]Process completed with exit code 1.
"""
# The quota (429 [1308]) as z.ai answered pr-fixer 45589262864 on 25.11.2026: the code is away from the colon,
# and the JSON line keeps the «·» before it as an escape.
QUOTA_LOG = (
    '2026-11-25T19:27:44.96Z {"type":"assistant","message":{"model":"<synthetic>","content":[{"type":"text",'
    '"text":"API Error: Request rejected (429) \\u00b7 [1308][Usage limit reached for 5 hour. Your limit will '
    'reset at 2026-11-26 04:01:55][20261126032744a932d41421574474]"}]},"error":"rate_limit",'
    '"is_api_error_message":true,"api_error_status":429}\n'
    '2026-11-25T19:29:26.40Z {"type":"result","subtype":"success","is_error":true,"terminal_reason":"api_error",'
    '"api_error_status":429,"result":"API Error: Request rejected (429) \\u00b7 [1308][Usage limit reached for 5 hour. '
    'Your limit will reset at 2026-11-26 04:01:55][202611260329256bddf080d53c40cc]"}\n'
    '2026-11-25T19:30:35.27Z ##[error]Agent execution exited with code 1\n'
)
# A result record whose text carries an astral character (a surrogate pair in JSON) and one that echoed a
# terminal escape (a control character, as an escape): the record is parsed undecoded.
EMOJI_LOG = ('2026-11-24T05:06:51.1Z {"type":"result","subtype":"success","is_error":true,"num_turns":1,'
             '"result":"Fixed \\ud83d\\ude00 in the table"}\n')
ESC_LOG = ('2026-11-24T05:06:51.1Z {"type":"result","subtype":"success","is_error":true,"num_turns":1,'
           '"result":"done, then \\u001b[2Kbefore the end"}\n')
# A job that died before its CLI step, as pr-fixer 46264925418 and pr-reviewer 46266031199 did (29.11.2026, 12:57 and
# 13:10 UTC): the gh listing of the `pipeline` PRs in the first step was refused with an HTTP 5xx, so the job ended in
# the runner's exit line; without gh's line nothing names the cause.
PRE_STEP_LOG = ("2026-11-29T13:03:12.4199175Z ##[group]Run gh pr list --label pipeline --json number,title\n"
                "2026-11-29T13:03:25.4802992Z gh: HTTP 502: Bad Gateway (https://api.github.com/graphql)\n"
                "2026-11-29T13:03:25.4834969Z ##[error]Process completed with exit code 1.\n")


# The records of a Pi session as `pi --mode json` prints them into the agent job's log (runs of 2026-12-14 to 16,
# shortened). `asked` is when the request went out, `got` when its answer was there.
REFUSED = '429 {"status":429,"title":"Too Many Requests"}'
NO_REPLY = "Request timed out.: This operation was aborted (20)"


def pi(at, kind, **rec):
    return f"2026-12-16T{at}.1234567Z " + json.dumps({"type": kind, **rec}, separators=(",", ":")) + "\n"


def answer(asked, got, stop="toolUse", error=None, ask="turn_start"):
    return pi(asked, ask) + pi(got, "message_end", message={"role": "assistant", "stopReason": stop,
                                                           **({"errorMessage": error} if error else {})})


def call(at, name, **args):
    return pi(at, "tool_execution_start", toolCallId="c", toolName=name, args=args)


KILLED = "##[error]The action 'Execute Pi CLI' has timed out after 20 minutes.\n"


def job(name, conclusion, steps=(), start="2026-11-24T10:00:00Z", end="2026-11-24T10:10:00Z"):
    return {"name": name, "conclusion": conclusion, "started_at": start, "completed_at": end,
            "steps": [{"name": s[0], "conclusion": s[1],
                       **({"started_at": s[2], "completed_at": s[3]} if len(s) > 2 else {})} for s in steps]}


def run(i, conclusion, jobs, at="2026-11-24T10:00:00Z", signals=None):
    r = {"id": i, "status": "completed", "conclusion": conclusion, "created_at": at, "event": "schedule",
         "html_url": f"https://example.test/runs/{i}", "jobs": jobs}
    if signals is not None:
        r["signals"] = signals
    return r


CRASH = [job("agent", "failure", [("Execute Claude Code CLI", "failure")])]
PARSER_ONLY = [job("agent", "failure", [("Execute Claude Code CLI", "success"),
                                        ("Parse agent logs for step summary", "failure")])]
MIRROR = [job("conclusion", "failure", [("Handle agent failure", "failure")])]
# The jobs of two real runs, as GitHub's jobs API gives them (24.11.2026).
# Site fixer 45248741714: the CLI step stopped at the step limit after 25m12s of 25 minutes, conclusion `failure`.
STEP_LIMIT = [job("agent", "failure", [("Execute Claude Code CLI", "failure", "2026-11-23T19:36:47Z", "2026-11-23T20:01:59Z"),
                                       ("Parse agent logs for step summary", "failure", "2026-11-23T20:02:19Z", "2026-11-23T20:02:33Z")],
                  start="2026-11-23T19:35:54Z", end="2026-11-23T20:02:42Z"),
              job("conclusion", "success", [])]
# Parser doctor 45288784687: the agent job was green, only the conclusion job's handler failed.
HANDLER_ONLY = [job("agent", "success", [("Execute Claude Code CLI", "success", "2026-11-23T23:28:08Z", "2026-11-23T23:35:14Z")],
                    start="2026-11-23T23:27:07Z", end="2026-11-23T23:35:34Z"),
                job("conclusion", "failure", [("Handle agent failure", "failure", "2026-11-23T23:38:11Z", "2026-11-23T23:38:15Z")],
                    start="2026-11-23T23:38:00Z", end="2026-11-23T23:38:27Z")]


class Signals(unittest.TestCase):
    def test_timeout_log(self):
        lines = af.signal_lines(TIMEOUT_LOG)
        self.assertEqual(lines, ["The action 'Execute Claude Code CLI' has timed out after 30 minutes."])
        self.assertEqual(af.classify(["agent / Execute Claude Code CLI"], lines), "timeout")

    def test_every_escape_and_control_sequence_is_stripped(self):
        # erase-line, colour, an OSC title, a charset select, NUL, bell, backspace; a tab stays
        log = ("2026-11-24T10:00:00.1Z ##[error]\x1b[2KAgent \x1b[1;31mfailed\x1b[0m\x1b]0;title\x07\x1b(B\x00\x07\x08x\n"
               "2026-11-24T10:00:01Z \x1b[36mplain\x1b[0m line\x7f\n")
        self.assertEqual(af.signal_lines(log), ["Agent failedx"])

    def test_gh_aw_config_noise_is_not_a_signal(self):
        # the whole log names "rate_limit_error" in gh-aw's outputs; only the signal lines count
        self.assertNotEqual(af.classify([], af.signal_lines(TIMEOUT_LOG)), "provider-overload")

    def test_overload_folds_request_ids(self):
        lines = af.signal_lines(OVERLOAD_LOG)
        api = [l for l in lines if l.startswith("API Error")]
        self.assertEqual(len(api), 1, lines)
        self.assertTrue(any(l.startswith("result: ") for l in lines))
        self.assertEqual(af.classify(["agent / Execute Claude Code CLI"], lines), "provider-overload")

    def test_quota_1308_is_provider_overload(self):
        # 20 runs of the seven days to 27.11.2026 read `engine-crash`: the code does not follow the colon
        lines = af.signal_lines(QUOTA_LOG)
        self.assertEqual(lines[0], "API Error: Request rejected (429) · [1308][Usage limit reached for 5 hour. "
                                   "Your limit will reset at 2026-11-26 04:01:55][…]")    # the reset time stays
        self.assertEqual(lines[2], "Agent execution exited with code 1")
        self.assertEqual(af.classify(["agent / Execute Claude Code CLI"], lines), "provider-overload")
        rate = "API Error: Request rejected (429) · [1302][Rate limit reached for requests][…]"
        self.assertEqual(af.classify(["agent / Execute Claude Code CLI"], [rate, lines[2]]), "provider-overload")
        # a 400 that ends the CLI is no overload
        bad = "API Error: 400 invalid_request_error: messages.0: field required"
        self.assertEqual(af.classify(["agent / Execute Claude Code CLI"], [bad, lines[2]]), "engine-crash")

    def test_result_record_with_an_emoji_still_parses(self):
        # decoded half by half, the pair is two lone surrogates and the report could not be written as UTF-8
        lines = af.signal_lines(EMOJI_LOG)
        want = "result: subtype=success is_error=True turns=1 terminal_reason=None Fixed 😀 in the table"
        self.assertEqual("\n".join(lines).encode("utf-8"), want.encode("utf-8"))    # json.loads folds the pair
        self.assertEqual(lines, [want])

    def test_result_record_with_an_escaped_escape_stays(self):
        # strict json.loads refuses a decoded control character: the record must still give its result line
        lines = af.signal_lines(ESC_LOG)
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("result: subtype=success is_error=True turns=1 terminal_reason=None done, then "))
        self.assertTrue(lines[0].endswith("before the end"))

    def test_step_names_classify_without_a_log(self):
        self.assertEqual(af.classify(["safe_outputs / Process Safe Outputs"]), "safe-outputs")
        self.assertEqual(af.classify(["agent (timed_out)"]), "timeout")
        self.assertEqual(af.classify(["agent / Execute Claude Code CLI"]), "unknown")

    def test_safe_outputs_step_beats_quoted_quota_in_log(self):
        # issue-worker 45694892006: the agent quoted a 429 from AGENTS.md in its answer;
        # the log contains "API Error: 429" but the only failed step is safe_outputs
        quota_line = "API Error: Request rejected (429) · [1308][Usage limit reached for 5 hour. Your limit will reset at 2026-11-26 04:01:55][…]"
        self.assertEqual(af.classify(["safe_outputs / Process Safe Outputs"], [quota_line]), "safe-outputs")
        # also with the log lines that signal_lines would produce
        log_lines = [quota_line, "Agent execution exited with code 1"]
        self.assertEqual(af.classify(["safe_outputs / Process Safe Outputs"], log_lines), "safe-outputs")
        # and when the log has the result record too
        result_line = "result: subtype=success is_error=True terminal_reason=api_error api_error_status=429"
        self.assertEqual(af.classify(["safe_outputs / Process Safe Outputs"], [quota_line, result_line]), "safe-outputs")

    def test_pre_step_log_keeps_ghs_error_line(self):
        # the run died before the CLI: without gh's line the report names nothing but the exit code
        lines = af.signal_lines(PRE_STEP_LOG, pre_step=True)
        self.assertEqual(lines, ["gh: HTTP 502: Bad Gateway (https://api.github.com/graphql)",
                                 "Process completed with exit code 1."])
        # a run whose CLI step failed keeps none of it: an agent session's log is full of such lines
        self.assertEqual(af.signal_lines(PRE_STEP_LOG), ["Process completed with exit code 1."])
        self.assertEqual(af.signal_lines(PRE_STEP_LOG, pre_step=False), ["Process completed with exit code 1."])

    def test_pre_step_keeps_the_last_five_error_lines_before_the_exit_line(self):
        retries = "".join(f"2026-11-29T12:5{i}:00Z gh: HTTP 50{i}: Bad Gateway, try {i}\n" for i in range(7))
        log = (retries
               + "2026-11-29T12:58:00Z gh: API error (HTTP 403): You have exceeded a secondary rate limit. "
                 "Please wait a few minutes before you try again.\n"
               "2026-11-29T12:58:01Z ##[error]Process completed with exit code 1.\n")
        lines = af.signal_lines(log, pre_step=True)
        self.assertEqual(len(lines), af.PRE_LINES + 1)
        self.assertEqual(lines[0], "gh: HTTP 503: Bad Gateway, try 3")      # the last five of the eight
        self.assertEqual(lines[-2], "gh: API error (HTTP 403): You have exceeded a secondary rate limit. "
                                    "Please wait a few minutes before you try again.")
        self.assertEqual(lines[-1], "Process completed with exit code 1.")   # the cause comes before the exit line
        self.assertEqual(af.signal_lines(log), ["Process completed with exit code 1."])
        # a repeated line counts once, and a tool's own error counts too
        twice = ("2026-11-29T12:58:00Z error: something broke\n" * 2
                 + "2026-11-29T12:58:01Z Error: and then this\n2026-11-29T12:58:02Z ##[error]Process completed with exit code 1.\n")
        self.assertEqual(af.signal_lines(twice, pre_step=True), ["error: something broke", "Error: and then this",
                                                                 "Process completed with exit code 1."])

    def test_pre_step_log_keeps_a_python_exception_line(self):
        # the step «Gather the agents' failures» of the process-doctor is this script: when a refused `gh` call
        # ended it (2026-11-30, 46418880313), the traceback's last line named the call, and nothing kept it
        log = ("2026-11-30T12:27:04Z Traceback (most recent call last):\n"
               "2026-11-30T12:27:05Z RuntimeError: gh api x: gh: HTTP 504: Gateway Timeout (https://api.github.com)\n"
               "2026-11-30T12:27:05Z ##[error]Process completed with exit code 1.\n")
        self.assertEqual(af.signal_lines(log, pre_step=True),
                         ["RuntimeError: gh api x: gh: HTTP 504: Gateway Timeout (https://api.github.com)",
                          "Process completed with exit code 1."])
        self.assertEqual(af.signal_lines(log), ["Process completed with exit code 1."])

    def test_pre_step_log_keeps_a_scripts_own_line_and_a_dotted_exception(self):
        # the issue-worker's first step runs `scripts/retro.py queue` (run 47656656621, 2026-12-06): its main() exits
        # with one line of its own (`retro: GitHub API <code> (…) on GET …`), and a traceback ends in an exception
        # qualified by its module (`urllib.error.URLError:`). PRE_STEP matched `HTTP 5xx` and a bare `Error:` at the
        # start of a line, so the report showed the exit line alone
        own = "retro: GitHub API 502 (Bad Gateway) on GET https://api.github.com/repos/o/r/pulls"
        log = f"2026-12-06T13:43:12.1Z {own}\n2026-12-06T13:43:12.2Z ##[error]Process completed with exit code 1.\n"
        self.assertEqual(af.signal_lines(log, pre_step=True), [own, "Process completed with exit code 1."])
        # the line api() of scripts/retro.py ends with since its tries: no status in it
        never = "retro: GitHub API GET https://api.github.com/repos/o/r/pulls failed (timed out); asked again after 5, 15 and 30 s, and it failed each time"
        self.assertEqual(af.signal_lines(f"2026-12-06T13:43:12.1Z {never}\n##[error]Process completed with exit code 1.\n",
                                         pre_step=True), [never, "Process completed with exit code 1."])
        for last in ("urllib.error.URLError: <urlopen error timed out>",
                     "json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)"):
            log = ("2026-12-06T13:43:12.1Z Traceback (most recent call last):\n"
                   f"2026-12-06T13:43:12.2Z   File \"/home/runner/work/x/scripts/retro.py\", line 240, in api\n"
                   f"2026-12-06T13:43:12.3Z {last}\n"
                   "2026-12-06T13:43:12.3Z ##[error]Process completed with exit code 1.\n")
            with self.subTest(last=last):
                self.assertEqual(af.signal_lines(log, pre_step=True), [last, "Process completed with exit code 1."])
                self.assertEqual(af.signal_lines(log), ["Process completed with exit code 1."])
        # a script's name before GitHub's refusal only: an ordinary line with a colon is no error line
        talk = "2026-12-06T13:43:12.1Z note: GitHub is asked next\n##[error]Process completed with exit code 1.\n"
        self.assertEqual(af.signal_lines(talk, pre_step=True), ["Process completed with exit code 1."])
        path = "2026-12-06T13:43:12.1Z scripts/retro.py:240: in api\n##[error]Process completed with exit code 1.\n"
        self.assertEqual(af.signal_lines(path, pre_step=True), ["Process completed with exit code 1."])


class PiSession(unittest.TestCase):
    """What a Pi session's records say: 37 failed runs from 2026-12-13 to 16 read `timeout`, `engine-crash` or, with
    a green agent job, nothing at all, and all 37 were the model's."""

    def lines(self, log):
        return af.signal_lines(log)

    def test_a_session_that_did_its_work(self):
        log = (answer("10:00:00", "10:00:20") + call("10:00:20", "read", path="AGENTS.md")
               + answer("10:00:21", "10:00:31") + call("10:00:31", "codemode", code='await tools.mcp__safeoutputs__add_comment({})')
               + answer("10:00:32", "10:00:42") + call("10:00:42", "bash", command="safeoutputs noop '{}'; safeoutputs --help")
               + answer("10:00:43", "10:00:53") + call("10:00:53", "mcp__safeoutputs__create_issue", title="x")
               + answer("10:00:54", "10:01:00", "stop") + pi("10:01:00", "agent_settled", aborted=False))
        s = af.pi_session(log)
        self.assertEqual((s["answers"], s["seconds"], s["errors"], s["stop"], s["settled"], s["span"]),
                         (5, [20, 10, 10, 10, 6], {}, "stop", True, 60))
        self.assertEqual(s["outputs"], ["add_comment", "noop", "create_issue"])
        self.assertIsNone(af.model_error(s))
        self.assertFalse(af.out_of_time(s))
        self.assertIsNone(af.pi_session("2026-12-16T10:00:00.1Z ##[error]Process completed with exit code 1.\n"))

    def test_refused_for_good(self):
        # process-doctor 49187458191: three 429s in four seconds, and Pi exits 0
        log = (answer("10:00:00", "10:01:00") + answer("10:01:01", "10:01:02", "error", REFUSED)
               + answer("10:01:04", "10:01:05", "error", REFUSED, ask="auto_retry_start") + pi("10:01:05", "agent_settled"))
        self.assertEqual(self.lines(log), [f"pi: ended on the error «{REFUSED}»",
                                           "pi: 1 answers in 1 min (median 60 s) of a session of 1 min, 0 min lost on 2 x 429"])
        self.assertEqual(af.classify([], self.lines(log)), "provider-overload")
        self.assertEqual(af.model_error(af.pi_session(log)), {"status": 429, "text": REFUSED})
        for text, status in ((NO_REPLY, None), ('503 {"status":503,"detail":"queue max_wait_ms limit reached"}', 503),
                             ("Connection error.", None)):
            log = answer("10:00:00", "10:05:00", "error", text) + pi("10:05:00", "agent_settled")
            self.assertEqual(af.model_error(af.pi_session(log))["status"], status)
            self.assertEqual(af.classify([], self.lines(log)), "provider-overload", text)
        # a refusal no retry helps against, and one the session got over, are not the model's end of it
        key = answer("10:00:00", "10:00:01", "error", '401 {"detail":"Authentication failed"}') + pi("10:00:01", "agent_settled")
        self.assertIsNone(af.model_error(af.pi_session(key)))
        over = answer("10:00:00", "10:00:01", "error", REFUSED) + answer("10:00:03", "10:00:09", "stop") + pi("10:00:09", "agent_settled")
        self.assertIsNone(af.model_error(af.pi_session(over)))

    def test_killed_at_its_limit_while_waiting_for_the_model(self):
        # daily-status 49192976010: seven answers of 83 s each in the 20 minutes it had
        slow = "".join(answer(f"10:{2 * i:02}:00", f"10:{2 * i + 1:02}:30") for i in range(9)) + pi("10:18:01", "turn_start")
        log = slow + "2026-12-16T10:20:00.1Z " + KILLED
        self.assertEqual(self.lines(log)[:2], ["The action 'Execute Pi CLI' has timed out after 20 minutes.",
                                               "pi: slow model: the session ran out of its time waiting for the model's answers"])
        self.assertEqual(af.classify(["agent / Execute Pi CLI (timeout)"], self.lines(log)), "slow-model")
        self.assertEqual(round(af.pi_session(log)["lost"]), 119)      # the answer that never came
        # requests with no answer in time, though the answers it got were quick (ci-doctor 49501137785)
        lost = (answer("10:00:00", "10:00:20") + answer("10:00:21", "10:05:21", "error", NO_REPLY)
                + pi("10:05:22", "auto_retry_start") + "2026-12-16T10:10:00.1Z " + KILLED)
        self.assertEqual(af.classify([], self.lines(lost)), "slow-model")
        # many quick answers are a task too big for its limit: a timeout, whose cure is in the process
        busy = "".join(answer(f"10:{i:02}:00", f"10:{i:02}:25") for i in range(19)) + "2026-12-16T10:20:00.1Z " + KILLED
        self.assertEqual(af.classify([], self.lines(busy)), "timeout")

    def test_a_cut_answer(self):
        # process-doctor 49227615516: GLM-5.3-flash on NIM stops at its output limit, Pi's one recovery fails
        log = answer("10:00:00", "10:03:38") + answer("10:03:39", "10:10:00", "length") + pi("10:10:00", "agent_settled")
        self.assertEqual(af.classify([], ["gh-aw: no final safe output (missing_terminal_safe_output)", *self.lines(log)]), "cut-answer")

    def test_a_session_that_gave_up_says_why(self):
        said = "The 50-minute step limit was reached before the fix PR could be opened"
        log = (answer("10:00:00", "10:00:10") + call("10:00:10", "bash", command="cat AGENTS.md") + answer("10:40:00", "10:40:10")
               + call("10:40:10", "mcp__safeoutputs__report_incomplete", reason=said) + pi("10:40:20", "agent_settled"))
        self.assertEqual(self.lines(log)[-1], f"report_incomplete: {said}")
        self.assertEqual(af.classify([], self.lines(log)), "unfinished")

    def test_what_the_agent_read_is_no_signal(self):
        # the process-doctor reads a ledger full of old error lines, and its records quote them
        quoted = "API Error: 529 [1305][overloaded]\n##[error]Process completed with exit code 1.\n{\"type\":\"turn_start\"}"
        log = (answer("10:00:00", "10:00:10") + pi("10:00:11", "tool_execution_end", result={"content": [{"text": quoted}]})
               + "2026-12-16T10:00:12.1Z - ✓ read `API Error: 529 [1305]` ##[error]x\n"
               + answer("10:00:12", "10:00:20", "stop") + pi("10:00:20", "agent_settled"))
        self.assertEqual(self.lines(log), ["pi: 2 answers in 0 min (median 9 s) of a session of 0 min"])
        self.assertEqual(af.classify([], self.lines(log)), "unknown")


NO_OUTPUT = [{"annotation_level": "failure", "message": "The workflow recorded a report_incomplete signal; task completion was not "
              "confirmed. Collector classification: missing_terminal_safe_output. Check the conclusion job summary"}]
GAVE_UP = [{"annotation_level": "failure", "message": "Agent reported that it could not complete the task (report_incomplete). A successful "
            "agent job does not confirm task completion."}]


class Unfinished(unittest.TestCase):
    """A run whose agent job passed and whose conclusion job failed: the annotations of that job say whether the
    session was unfinished (fifteen runs from 2026-12-13 to 16 passed for good ones)."""

    def test_the_annotation_decides(self):
        def noted(annotations):
            jobs = json.loads(json.dumps(HANDLER_ONLY))
            af.note_unfinished(jobs, annotations)
            return jobs
        self.assertEqual(af.failed_steps(noted(NO_OUTPUT)), ["conclusion / Handle agent failure"])
        self.assertEqual(af.unfinished(noted(NO_OUTPUT)), "no final safe output (missing_terminal_safe_output)")
        self.assertEqual(af.unfinished(noted(GAVE_UP)), "the agent reported it could not finish (report_incomplete)")
        for other in ([], None, [{"message": "Unable to download artifact(s): Artifact not found for name: detection"}]):
            self.assertEqual(af.failed_steps(noted(other)), [])
            self.assertIsNone(af.unfinished(noted(other)))

    def test_only_a_handler_that_failed_alone_is_asked_about(self):
        self.assertEqual(af.handler_alone(HANDLER_ONLY)["name"], "conclusion")
        for jobs in (CRASH + MIRROR, PARSER_ONLY + MIRROR, MIRROR, [job("agent", "success")], []):
            self.assertIsNone(af.handler_alone(jobs))
            af.note_unfinished(jobs, NO_OUTPUT)
            self.assertIsNone(af.unfinished(jobs))


class Steps(unittest.TestCase):
    def test_the_cli_step_of_any_engine(self):
        for name in ("Execute Claude Code CLI", "Execute Pi CLI", "Execute GitHub Copilot CLI"):
            self.assertTrue(af.is_cli({"name": name}))
        self.assertFalse(af.is_cli({"name": "Execute threat detection with AWF"}))

    def test_parser_crash_is_not_a_failure(self):
        self.assertEqual(af.failed_steps(PARSER_ONLY), [])
        self.assertEqual(af.failed_steps(CRASH), ["agent / Execute Claude Code CLI"])

    def test_handler_mirror_is_dropped_when_the_agent_job_did_not_fail(self):
        self.assertEqual(af.failed_steps(PARSER_ONLY + MIRROR), [])
        self.assertEqual(af.failed_steps(HANDLER_ONLY), [])
        self.assertEqual(af.failed_steps(CRASH + MIRROR),
                         ["agent / Execute Claude Code CLI", "conclusion / Handle agent failure"])
        self.assertEqual(af.failed_steps(MIRROR), ["conclusion / Handle agent failure"])

    def test_cli_step_at_the_step_limit_is_a_timeout(self):
        steps = af.failed_steps(STEP_LIMIT, 25)
        self.assertEqual(steps, ["agent / Execute Claude Code CLI (timeout)"])
        self.assertEqual(af.classify(steps), "timeout")
        self.assertEqual(af.failed_steps(STEP_LIMIT), ["agent / Execute Claude Code CLI"])
        self.assertEqual(af.failed_steps(STEP_LIMIT, 60), ["agent / Execute Claude Code CLI"])

        def cli(minutes, seconds, conclusion="failure"):
            end = dt.datetime(2026, 11, 24, 10) + dt.timedelta(minutes=minutes, seconds=seconds)
            return [job("agent", "failure", [("Execute Claude Code CLI", conclusion, "2026-11-24T10:00:00Z",
                                              end.strftime("%Y-%m-%dT%H:%M:%SZ"))])]
        self.assertEqual(af.failed_steps(cli(23, 45), 25), ["agent / Execute Claude Code CLI (timeout)"])   # 95% sharp
        self.assertEqual(af.failed_steps(cli(23, 40), 25), ["agent / Execute Claude Code CLI"])
        self.assertEqual(af.failed_steps(cli(3, 0), 25), ["agent / Execute Claude Code CLI"])
        self.assertEqual(af.failed_steps(cli(25, 0, "timed_out"), 25), ["agent / Execute Claude Code CLI (timed_out)"])

    def test_before_cli(self):
        # the CLI step failed: the agent's own lines are the evidence; a step ahead of it failed, or the job failed
        # with no failed step: the job died before it, and its steps' lines are all the log has
        self.assertFalse(af.before_cli(CRASH[0]))
        self.assertFalse(af.before_cli(STEP_LIMIT[0]))
        self.assertTrue(af.before_cli(job("agent", "failure", [("Run gh pr list", "failure"),
                                                                ("Execute Claude Code CLI", "skipped")])))
        self.assertTrue(af.before_cli(job("safe_outputs", "failure", [("Create Pull Request", "failure")])))
        self.assertTrue(af.before_cli(job("agent", "failure")))

    def test_timeout_of_frontmatter(self):
        self.assertEqual(af.timeout_of("---\non:\n  schedule: x\ntimeout-minutes: 50\n---"), 50)
        self.assertEqual(af.timeout_of("---\non: x\n---"), 20)

    def test_known_patterns(self):
        text = "| Signature | Agents |\n| --- | --- |\n| `timeout` | Issue worker |\n| provider-overload | all |\n"
        self.assertEqual(af.known_patterns(text), {"timeout", "provider-overload"})

    def test_known_patterns_reads_a_scoped_row_by_its_leading_word(self):
        # the process-doctor rows a signature with its scope in the same cell; the report of
        # 2026-11-29 20:24 UTC said «in failure-patterns.md: no» for engine-crash, whose row is
        # the ledger's first line. A cell about something else is no signature.
        text = ("| signature | agents |\n| --- | --- |\n"
                "| engine-crash (a `gh` call of the first step refused) | pr-fixer |\n"
                "| provider-overload (429 [1308], the account's 5-hour quota) | all |\n"
                "| timeout (near the limit) | issue-worker |\n"
                "| metadata (a title and a body the diff does not carry) | process-doctor |\n")
        self.assertEqual(af.known_patterns(text), {"engine-crash", "provider-overload", "timeout"})
        self.assertEqual(af.known_patterns("| metadata (a title) | x |"), set())


class Summary(unittest.TestCase):
    def rep(self, runs, timeout=20, patterns=()):
        wf = {"name": "Issue worker", "file": "issue-worker.md", "timeout": timeout, "runs": runs}
        issues = [{"number": 96, "title": "[aw] Issue worker: 2 failed runs in a row",
                   "labels": ["agentic-workflows", "agent-health"], "doctor_commented": False}]
        return af.summarize([wf], issues, set(patterns), "2026-11-24T12:00:00Z", 7)

    def test_recurring_needs_runs_on_two_days(self):
        same_day = [run(i, "failure", CRASH, signals=["Agent execution exited with code 1"]) for i in range(3)]
        rep = self.rep(same_day)
        self.assertEqual(rep["signatures"][0]["signature"], "engine-crash")
        self.assertFalse(rep["signatures"][0]["recurring"])
        two_days = same_day + [run(9, "failure", CRASH, at="2026-11-23T08:00:00Z", signals=["exited with code 1"])]
        self.assertTrue(self.rep(two_days)["signatures"][0]["recurring"])

    def test_the_models_failures_ask_for_no_rule_and_no_longer_limit(self):
        # 2026-12-16: «needs a rule» beside slow-model and a job at 95% of its limit made the doctor raise the limits of eight agents
        slow = [run(i, "failure", STEP_LIMIT, at=f"2026-11-2{i}T08:00:00Z",
                    signals=["pi: slow model: the session ran out of its time waiting for the model's answers"]) for i in (2, 3, 4)]
        good = [run(8, "success", [job("agent", "success", end="2026-11-24T10:09:00Z")], at="2026-11-24T09:00:00Z")]
        rep = self.rep(slow + good, timeout=25)
        s = rep["signatures"][0]
        self.assertEqual((s["signature"], s["runs"], s["days"], s["model"], s["recurring"]), ("slow-model", 3, 3, True, False))
        self.assertEqual((rep["agents"][0]["longest_minutes"], rep["agents"][0]["near_timeout"]), (9, False))
        text = af.markdown(rep)
        self.assertIn("| the model, not an agent: no rule |", text)
        self.assertNotIn("needs a rule", text)

    def test_unread_runs_never_recur(self):
        runs = [run(i, "failure", CRASH, at=f"2026-11-2{i}T08:00:00Z") for i in range(1, 5)]
        s = self.rep(runs)["signatures"][0]
        self.assertEqual((s["signature"], s["recurring"]), ("unread", False))

    def test_counts_near_timeout_and_known(self):
        long_ok = run(1, "success", [job("agent", "success", start="2026-11-24T10:00:00Z", end="2026-11-24T10:18:00Z")])
        timed = run(2, "failure", CRASH, signals=["The action 'Execute Claude Code CLI' has timed out after 20 minutes."])
        parser = run(3, "failure", PARSER_ONLY)
        rep = self.rep([long_ok, timed, parser], timeout=20, patterns={"timeout"})
        a = rep["agents"][0]
        self.assertEqual((a["ok"], a["failed"], a["near_timeout"]), (2, 1, True))
        self.assertEqual(rep["signatures"][0]["signature"], "timeout")
        self.assertTrue(rep["signatures"][0]["known"])
        md = af.markdown(rep)
        self.assertIn("#96", md)
        self.assertIn("timed out after 20 minutes", md)

    def test_a_failure_with_a_good_run_after_it_says_so(self):
        # #501 (2026-12-16): the doctor asked for a change to «CAO validation», which had been green for half an hour
        bad, good = run(1, "failure", CRASH, at="2026-11-23T08:00:00Z", signals=["exited with code 1"]), run(2, "success", [job("agent", "success")], at="2026-11-24T09:30:00Z")
        md = af.markdown(self.rep([good, bad]))
        self.assertIn("| 1 | 1 | good, 11-24 09:30 |", md)
        self.assertIn("`engine-crash`, a good run came after it", md)
        md = af.markdown(self.rep([bad, dict(good, created_at="2026-11-22T09:30:00Z")]))
        self.assertIn("| 1 | 1 | failed, 11-23 08:00 |", md)
        self.assertNotIn("a good run came after it", md)
        self.assertIn("| 0 | 0 | - |", af.markdown(self.rep([])))

    def test_step_limit_is_a_timeout_without_a_log(self):
        # site-fixer 45248741714: no log read, the step's 25m12s of 25 minutes name the signature
        rep = self.rep([run(1, "failure", STEP_LIMIT, at="2026-11-23T19:35:00Z")], timeout=25)
        f = rep["failures"][0]
        self.assertEqual((f["signature"], f["steps"]), ("timeout", ["agent / Execute Claude Code CLI (timeout)"]))
        self.assertEqual(rep["signatures"][0]["known"], False)
        self.assertIn("Execute Claude Code CLI (timeout)", af.markdown(rep))

    def test_handler_mirror_alone_is_not_a_failure(self):
        runs = [run(1, "success", [job("agent", "success")]),
                run(2, "failure", PARSER_ONLY + MIRROR),
                run(3, "failure", HANDLER_ONLY, at="2026-11-23T23:26:00Z")]
        rep = self.rep(runs)
        self.assertEqual((rep["agents"][0]["ok"], rep["agents"][0]["failed"]), (3, 0))
        self.assertEqual((rep["failures"], rep["signatures"]), ([], []))


def listed(i, status, conclusion, attempt, at):
    """A run as GitHub lists it: no jobs, and no conclusion while it is not completed."""
    return {"id": i, "status": status, "conclusion": conclusion, "run_attempt": attempt, "created_at": at,
            "event": "schedule", "html_url": f"https://example.test/runs/{i}"}


def fake_get(answers):
    """A stand-in for gh(): answers by path and records every path asked."""
    paths = []
    def get(path, raw=False):
        paths.append(path)
        return answers[path]
    get.paths = paths
    return get


def refusing(answers, refused, times):
    """A stand-in for gh() that answers an HTTP 504 to the given paths `times` times over, then like fake_get."""
    get = fake_get(answers)
    left = {p: times for p in refused}
    def ask(path, raw=False):
        if left.get(path):
            left[path] -= 1
            get.paths.append(path)
            raise RuntimeError(f"gh api {path}: gh: HTTP 504: Gateway Timeout (https://api.github.com)")
        return get(path, raw=raw)
    ask.paths = get.paths
    return ask


# 2026-11-25: the issue worker's run 45684338261 failed in its first attempt (CLI step 19:23 to 19:30 UTC)
# and was in progress on attempt 2 since 20:07 UTC, so `status=completed` did not list it and the newest
# completed run was the good one of 17:35, 45663764218.
AGAIN = listed(45684338261, "in_progress", None, 2, "2026-11-25T19:23:00Z")
GOOD = listed(45663764218, "completed", "success", 1, "2026-11-25T17:35:00Z")
FIRST_JOBS = [dict(job("agent", "failure", [("Execute Claude Code CLI", "failure", "2026-11-25T19:23:10Z", "2026-11-25T19:30:20Z")],
                         start="2026-11-25T19:22:50Z", end="2026-11-25T19:30:40Z"), id=502), job("conclusion", "success")]
WF = "repos/o/r/actions/workflows/7/runs?status="
PAGE = "&per_page=100&created=%3E%3D2026-11-24"
NOW = "2026-11-25T20:08:00Z"
ISSUES = "repos/o/r/issues?state=open&labels=agentic-workflows&per_page=100"
WC = "repos/o/r/issues?state=open&labels=workflow-change&per_page=100"


class Fetch(unittest.TestCase):
    """fetch() through a stand-in for gh: the runs the report counts."""

    def answers(self, going):
        return {
            "repos/o/r/actions/workflows?per_page=100":
                {"workflows": [{"id": 7, "name": "Issue worker", "path": ".github/workflows/issue-worker.lock.yml"}]},
            WF + "completed" + PAGE: {"workflow_runs": [GOOD]},
            WF + "in_progress" + PAGE: {"workflow_runs": going},
            WF + "queued" + PAGE: {"workflow_runs": []},
            "repos/o/r/actions/runs/45663764218/attempts/1/jobs?per_page=100": {"jobs": [dict(job("agent", "success"), id=501)]},
            "repos/o/r/actions/runs/45684338261/attempts/1/jobs?per_page=100": {"jobs": FIRST_JOBS},
            "repos/o/r/actions/jobs/502/logs": "2026-11-25T19:30:20Z ##[error]Agent execution exited with code 1\n",
            ISSUES: [],
            WC: [],
        }

    def report(self, going, get=None, sleeps=None):
        get = get or fake_get(self.answers(going))
        waits = sleeps if sleeps is not None else []
        workflows, issues, not_read = af.fetch("o/r", 1, NOW, get=get, sleep=waits.append)
        return get, af.summarize(workflows, issues, set(), NOW, 1, not_read)

    def test_a_run_being_re_run_counts_by_its_first_attempt(self):
        get, rep = self.report([AGAIN])
        self.assertEqual([(f["run"], f["rerun"]) for f in rep["failures"]], [(45684338261, True)])
        f = rep["failures"][0]
        self.assertEqual((f["signature"], f["steps"], f["agent_minutes"]), ("engine-crash", ["agent / Execute Claude Code CLI"], 8))
        self.assertEqual(rep["signatures"][0]["signature"], "engine-crash")
        self.assertEqual((rep["agents"][0]["ok"], rep["agents"][0]["failed"]), (1, 1))    # the good run of 17:35 stays a success
        md = af.markdown(rep)
        self.assertIn("run 45684338261, 2026-11-25 19:23 UTC", md)
        self.assertIn("the first attempt of a re-run that was under way", md)
        self.assertIn("Agent execution exited with code 1", md)
        self.assertIn("repos/o/r/actions/runs/45684338261/attempts/1/jobs?per_page=100", get.paths)
        self.assertIn("repos/o/r/actions/jobs/502/logs", get.paths)                       # that attempt's log is read
        self.assertFalse(any("attempts/2/" in p for p in get.paths))

    def test_a_first_attempt_still_waiting_for_its_runner_is_nothing(self):
        first = listed(45690000000, "queued", None, 1, "2026-11-25T20:05:00Z")
        get, rep = self.report([AGAIN, first])
        self.assertEqual([f["run"] for f in rep["failures"]], [45684338261])
        self.assertFalse(any("45690000000" in p for p in get.paths))

    def test_a_listing_refused_once_is_asked_again_and_the_report_is_the_same(self):
        # process-doctor 46418880313 (2026-11-30, 12:27 UTC): one 504 on a run list ended the step before
        # anything was written. The same report as with a gh that never fails, five seconds later.
        path = WF + "completed" + PAGE
        _, steady = self.report([])
        sleeps = []
        get, rep = self.report([], get=refusing(self.answers([]), [path], 1), sleeps=sleeps)
        self.assertEqual(rep, steady)
        self.assertEqual(rep["not_read"], [])
        self.assertEqual(get.paths.count(path), 2)
        self.assertEqual(sleeps, [5])

    def test_a_workflow_whose_runs_are_not_read_is_left_out_and_named(self):
        # refused on every try: the workflow is missing from the tables and a line under the title says so,
        # instead of the exit line the next doctor run could not read (46462965843, 47163563867, 47190848744)
        pages = [WF + s + PAGE for s in ("completed", "in_progress", "queued")]
        sleeps = []
        _, rep = self.report([], get=refusing(self.answers([]), pages, 4), sleeps=sleeps)
        self.assertEqual((rep["agents"], rep["failures"], rep["signatures"]), ([], [], []))
        self.assertEqual(rep["not_read"], ["the queued runs of Issue worker, HTTP 504",
                                           "the running runs of Issue worker, HTTP 504",
                                           "the runs of Issue worker, HTTP 504"])
        md = af.markdown(rep)
        self.assertIn("(not read: the runs of Issue worker, HTTP 504)", md)
        self.assertLess(md.index("(not read:"), md.index("## Agents"))      # under the title, before the tables
        self.assertEqual(sorted(sleeps), sorted([5, 15, 30] * 3))
        # refused three times and answered on the fourth call: read, and nothing is left out
        sleeps = []
        _, rep = self.report([], get=refusing(self.answers([]), [pages[0]], 3), sleeps=sleeps)
        self.assertEqual((rep["not_read"], rep["agents"][0]["ok"]), ([], 1))
        self.assertEqual(sleeps, [5, 15, 30])

    def test_a_failed_run_whose_jobs_are_not_read_is_left_out_not_counted_as_a_success(self):
        # a run with no job would read as a success (failed_steps of nothing): it is left out and named
        path = "repos/o/r/actions/runs/45684338261/attempts/1/jobs?per_page=100"
        _, rep = self.report([AGAIN], get=refusing(self.answers([AGAIN]), [path], 4), sleeps=[])
        self.assertEqual((rep["failures"], rep["agents"][0]["failed"]), ([], 0))
        self.assertEqual(rep["agents"][0]["ok"], 1)                        # the good run of 17:35 is still read
        self.assertEqual(rep["not_read"], ["the first attempt of run 45684338261, HTTP 504"])

    def test_an_issue_whose_comments_are_not_read_is_left_out_and_named(self):
        issue = {"number": 96, "title": "[aw] Issue worker: 2 failed runs in a row", "comments": 3,
                 "labels": [{"name": "agentic-workflows"}], "updated_at": "2026-11-25T19:40:00Z"}
        answers = self.answers([])
        answers[ISSUES] = [issue]
        comments = "repos/o/r/issues/96/comments?per_page=100"
        # the comments refused: whether the doctor commented is unknown, so the issue is not listed as uncommented
        _, rep = self.report([], get=refusing(answers, [comments], 4), sleeps=[])
        self.assertEqual((rep["open_issues"], rep["not_read"]), ([], ["the comments of #96, HTTP 504"]))
        # the list of issues refused: no issue is listed, and the report says so above «None.»
        answers[comments] = [{"body": "Process doctor: noted"}]
        _, rep = self.report([], get=refusing(answers, [ISSUES], 4), sleeps=[])
        self.assertEqual(rep["open_issues"], [])
        self.assertEqual(rep["not_read"],
                         ["the open agent-tooling issues labelled agentic-workflows, HTTP 504"])
        self.assertIn("(not read: the open agent-tooling issues labelled agentic-workflows, HTTP 504)",
                      af.markdown(rep))

    def test_a_run_that_died_before_the_cli_keeps_its_steps_error_line(self):
        # pr-reviewer 46266031199 (29.11.2026): the gh listing of the `pipeline` PRs was refused in the first step and
        # the CLI step never ran; the report names the refused call, which the doctor could not read from the log
        pre = [dict(job("agent", "failure", [("Run gh pr list", "failure"), ("Execute Claude Code CLI", "skipped")]), id=601),
               job("conclusion", "success")]
        page = "&per_page=100&created=%3E%3D2026-11-28"
        get = fake_get({
            "repos/o/r/actions/workflows?per_page=100":
                {"workflows": [{"id": 7, "name": "PR reviewer", "path": ".github/workflows/pr-reviewer.lock.yml"}]},
            WF + "completed" + page: {"workflow_runs": [listed(46266031199, "completed", "failure", 1, "2026-11-29T13:00:00Z")]},
            WF + "in_progress" + page: {"workflow_runs": []},
            WF + "queued" + page: {"workflow_runs": []},
            "repos/o/r/actions/runs/46266031199/attempts/1/jobs?per_page=100": {"jobs": pre},
            "repos/o/r/actions/jobs/601/logs": PRE_STEP_LOG,
            "repos/o/r/issues?state=open&labels=agentic-workflows&per_page=100": [],
            "repos/o/r/issues?state=open&labels=workflow-change&per_page=100": [],
        })
        workflows, issues, not_read = af.fetch("o/r", 1, "2026-11-29T13:30:00Z", get=get)
        rep = af.summarize(workflows, issues, set(), "2026-11-29T13:30:00Z", 1, not_read)
        f = rep["failures"][0]
        self.assertEqual(f["steps"], ["agent / Run gh pr list"])
        self.assertEqual(f["errors"], ["gh: HTTP 502: Bad Gateway (https://api.github.com/graphql)",
                                       "Process completed with exit code 1."])
        self.assertIn("gh: HTTP 502: Bad Gateway", af.markdown(rep))

    def test_an_unfinished_run_is_a_failure_and_its_session_says_why(self):
        # process-doctor 49742388864 and fourteen more: the agent job is green, so the report had counted a good run
        jobs = [dict(job("agent", "success", [("Execute Pi CLI", "success")]), id=701),
                dict(job("conclusion", "failure", [("Handle agent failure", "failure")]), id=702)]
        failed = dict(listed(49742388864, "completed", "failure", 1, "2026-11-25T18:00:00Z"), head_branch="main")
        branch = dict(listed(49774434132, "completed", "failure", 1, "2026-11-25T19:00:00Z"), head_branch="trial/nim")
        answers = self.answers([])
        answers[WF + "completed" + PAGE] = {"workflow_runs": [branch, failed, GOOD]}
        listing = "repos/o/r/actions/runs/49742388864/attempts/1/jobs?per_page=100"
        answers[listing] = {"jobs": json.loads(json.dumps(jobs))}
        answers["repos/o/r/check-runs/702/annotations"] = NO_OUTPUT
        answers["repos/o/r/actions/jobs/701/logs"] = answer("10:00:00", "10:00:02", "error", REFUSED) + pi("10:00:02", "agent_settled")
        get, rep = self.report([], get=fake_get(answers))
        self.assertEqual([(f["run"], f["signature"], f["steps"]) for f in rep["failures"]],
                         [(49742388864, "provider-overload", ["conclusion / Handle agent failure"])])
        self.assertEqual(rep["failures"][0]["errors"][0], "gh-aw: no final safe output (missing_terminal_safe_output)")
        self.assertEqual((rep["agents"][0]["ok"], rep["agents"][0]["failed"]), (1, 1))      # a branch's run counts for nothing
        self.assertFalse(any("49774434132" in p for p in get.paths))
        # the annotations refused: named, and the run counts as before
        answers[listing] = {"jobs": jobs}
        get = refusing(answers, ["repos/o/r/check-runs/702/annotations"], 4)
        _, rep = self.report([], get=get, sleeps=[])
        self.assertEqual((rep["failures"], rep["not_read"]), ([], ["why run 49742388864 ended unfinished, HTTP 504"]))

    def test_a_plain_workflow_that_fails_is_listed_apart_with_its_last_lines(self):
        # «Update shelters» failed every day for two weeks (the ruleset refused its commit) and no report showed it
        stamp = "2026-12-12T05:00:01.0000000Z "
        log = "\n".join(stamp + line for line in (
            "##[group]Run python3 -I scripts/shelters.py", "[command]/usr/bin/bash -e", "##[endgroup]", "",
            "shelters: 3 new", "remote: error: GH013: Repository rule violations found for refs/heads/main.",
            "##[error]Process completed with exit code 1.", "Post job cleanup."))
        runs = "repos/o/r/actions/workflows/9/runs?branch=main&status="
        bad = listed(71, "completed", "failure", 1, "2026-12-12T05:00:00Z")
        older = [listed(70 - k, "completed", "failure", 1, f"2026-12-{11 - k}T05:00:00Z") for k in range(2)]
        since = PAGE.split("created=")[1]
        answers = {**self.answers([]),
                   "repos/o/r/actions/workflows?per_page=100": {"workflows": [
                       {"id": 9, "name": "Update shelters", "path": ".github/workflows/shelters.yml", "state": "active"},
                       {"id": 8, "name": "Gone", "path": ".github/workflows/gone.yml", "state": "active"},
                       {"id": 6, "name": "Dependabot Updates", "path": "dynamic/dependabot/dependabot-updates", "state": "active"}]},
                   f"{runs}failure&per_page=30&created={since}": {"workflow_runs": [bad, *older]},
                   f"{runs}completed&per_page=1": {"workflow_runs": [bad]},
                   "repos/o/r/actions/jobs/900/logs": log}
        for r in (71, 70):
            answers[f"repos/o/r/actions/runs/{r}/attempts/1/jobs?per_page=100"] = {
                "jobs": [dict(job("update", "failure", [("Commit when shelters changed", "failure")]), id=900)]}
        _, rep = self.report([], get=fake_get(answers))
        self.assertEqual(rep["plain"], [{"workflow": "Update shelters", "file": "shelters.yml", "failed": 3, "last": "failure"}])
        self.assertEqual((rep["agents"], rep["signatures"]), ([], []))          # the agents' tables stay theirs
        self.assertEqual([(f["run"], f["steps"]) for f in rep["failures"]],
                         [(71, ["update / Commit when shelters changed"]), (70, ["update / Commit when shelters changed"])])
        self.assertEqual(rep["failures"][0]["errors"], ["shelters: 3 new", "remote: error: GH013: Repository rule violations found for refs/heads/main.",
                                                        "Process completed with exit code 1."])
        md = af.markdown(rep)
        self.assertIn("| Update shelters | shelters.yml | 3 | failure |", md)
        self.assertIn("### Update shelters: run 71, 2026-12-12 05:00 UTC, schedule, plain workflow, `", md)

    def test_the_report_names_ledger_rows_that_grew_too_long(self):
        row = "| timeout (near the limit) | process-doctor | " + "x" * 900 + " | open |"
        self.assertEqual(af.long_rows(f"# Agent failure patterns\n\n{'prose ' * 200}\n| signature | agents |\n| --- | --- |\n| slow-model | all |\n{row}\n"),
                         ["timeout (near the limit)"])
        _, rep = self.report([], get=fake_get(self.answers([])))
        self.assertNotIn("shorten them", af.markdown(rep))
        self.assertIn("characters, shorten them in this run's PR: timeout (near the limit))", af.markdown({**rep, "long_rows": ["timeout (near the limit)"]}))
        ledger = Path(__file__).resolve().parent.parent / "process/failure-patterns.md"
        self.assertTrue(af.known_patterns(ledger.read_text(encoding="utf-8")) >= {"slow-model", "provider-overload", "cut-answer", "timeout", "safe-outputs"})

    def test_first_attempt_record(self):
        r = af.first_attempt(AGAIN, FIRST_JOBS)
        self.assertEqual((r["status"], r["conclusion"], r["run_attempt"], r["rerun"], r["id"]),
                         ("completed", "failure", 1, True, 45684338261))
        self.assertEqual(af.first_attempt(AGAIN, [job("agent", "success")])["conclusion"], "success")

    def test_workflow_change_issues_are_listed_too(self):
        # an issue labelled workflow-change alone is in the report's open issues
        answers = self.answers([])
        body = "the patch for pr-fixer.md"
        answers[WC] = [{"number": 374, "title": "[issue-worker] draft patch for pr-fixer.md",
                        "body": body, "labels": [{"name": "workflow-change"}],
                        "comments": 0, "updated_at": "2026-12-06T20:55:00Z"}]
        get = fake_get(answers)
        _, rep = self.report([], get=get)
        self.assertEqual([i["number"] for i in rep["open_issues"]], [374])
        i = rep["open_issues"][0]
        self.assertEqual(i["labels"], ["workflow-change"])
        self.assertFalse(i["doctor_commented"])
        self.assertFalse(i["not_applied"])

    def test_workflow_change_issue_with_both_labels_is_listed_once(self):
        answers = self.answers([])
        body = "the patch"
        issue = {"number": 96, "title": "x", "body": body,
                 "labels": [{"name": "agentic-workflows"}, {"name": "workflow-change"}],
                 "comments": 0, "updated_at": "2026-12-06T20:55:00Z"}
        answers[ISSUES] = [issue]
        answers[WC] = [issue]
        get = fake_get(answers)
        _, rep = self.report([], get=get)
        self.assertEqual([i["number"] for i in rep["open_issues"]], [96])

    def test_workflow_change_issue_ended_by_the_maintainer_reads_not_applied(self):
        answers = self.answers([])
        body = "the patch for pr-fixer.md"
        digest = hashlib.sha256(body.encode()).hexdigest()[:12]
        answers[WC] = [{"number": 374, "title": "[issue-worker] draft patch for pr-fixer.md",
                        "body": body, "labels": [{"name": "workflow-change"}],
                        "comments": 1, "updated_at": "2026-12-06T20:55:00Z"}]
        answers["repos/o/r/issues/374/comments?per_page=100"] = [
            {"user": {"login": "github-actions[bot]"},
             "body": "Run: https://example.test/runs/47713065219\n\n"
                     f"<!-- workflow-maintainer: issue=374 body={digest} result=failed -->"}]
        get = fake_get(answers)
        _, rep = self.report([], get=get)
        i = rep["open_issues"][0]
        self.assertTrue(i["not_applied"])
        md = af.markdown(rep)
        self.assertIn("- #374 [issue-worker] draft patch for pr-fixer.md "
                      "(labels: workflow-change; process-doctor commented: no; "
                      "not applied by the maintainer)", md)
        # a result=review marker leaves the patch open and says nothing
        answers["repos/o/r/issues/374/comments?per_page=100"] = [
            {"user": {"login": "github-actions[bot]"},
             "body": f"<!-- workflow-maintainer: issue=374 body={digest} result=review -->"}]
        get = fake_get(answers)
        _, rep = self.report([], get=get)
        self.assertFalse(rep["open_issues"][0]["not_applied"])


class Retry(unittest.TestCase):
    """`retrying`: a request GitHub refused for a moment is asked again; any other answer raises at once."""

    def flaky(self, errors, answer):
        calls = []
        def get(path, raw=False):
            calls.append(path)
            if errors:
                raise errors.pop(0)
            return answer
        get.calls = calls
        return get

    def test_a_momentary_refusal_is_asked_again(self):
        refused = RuntimeError("gh api x: gh: HTTP 502: Bad Gateway (https://api.github.com/graphql)")
        get = self.flaky([refused, refused], {"a": 1})
        sleeps = []
        self.assertEqual(af.retrying(get, sleep=sleeps.append)("x"), {"a": 1})
        self.assertEqual((len(get.calls), sleeps), (3, [5, 15]))
        # the wait gh names replaces the one of the table
        limited = RuntimeError("gh api x: gh: API error (HTTP 403): You have exceeded a secondary rate limit. "
                               "Please wait a few minutes before you try again. (retry after 42s)")
        sleeps = []
        af.retrying(self.flaky([limited], {}), sleep=sleeps.append)("x")
        self.assertEqual(sleeps, [42])
        sleeps = []
        af.retrying(self.flaky([RuntimeError("gh api x: gh: API error (HTTP 429): Retry-After: 600")], {}), sleep=sleeps.append)("x")
        self.assertEqual(sleeps, [af.RETRY_MAX])
        # gh's own timeout, and the 120 s the script gives a call
        for err in (RuntimeError("gh api x: gh: error connecting to api.github.com: dial tcp: i/o timeout"),
                    subprocess.TimeoutExpired("gh", 120)):
            sleeps = []
            self.assertEqual(af.retrying(self.flaky([err], "log"), sleep=sleeps.append)("x", raw=True), "log")
            self.assertEqual(sleeps, [5])

    def test_the_fourth_refusal_raises(self):
        get = self.flaky([subprocess.TimeoutExpired("gh", 120)] * 4, {})
        sleeps = []
        with self.assertRaises(subprocess.TimeoutExpired):
            af.retrying(get, sleep=sleeps.append)("x")
        self.assertEqual((len(get.calls), sleeps), (4, [5, 15, 30]))

    def test_an_answer_that_is_no_momentary_refusal_raises_at_once(self):
        for said in ("gh: API error (HTTP 404): Not Found (https://api.github.com/x)",
                     "gh: API error (HTTP 401): Bad credentials",
                     "gh: API error (HTTP 403): Resource not accessible by integration",
                     "unknown flag: --allow-escape-sequences"):
            get = self.flaky([RuntimeError(f"gh api x: {said}")], {})
            sleeps = []
            with self.assertRaises(RuntimeError):
                af.retrying(get, sleep=sleeps.append)("x")
            self.assertEqual((len(get.calls), sleeps), (1, []), said)

    def test_cause_names_the_rate_limit_before_its_status(self):
        limited = RuntimeError("gh api x: gh: API error (HTTP 403): You have exceeded a secondary rate limit. ...")
        self.assertEqual(af.cause(limited), "secondary rate limit")
        self.assertEqual(af.cause(RuntimeError("gh api x: gh: HTTP 504: Gateway Timeout (https://api.github.com)")), "HTTP 504")
        self.assertEqual(af.cause(subprocess.TimeoutExpired("gh", 120)), "timeout")
        self.assertEqual(af.cause(RuntimeError("gh api x: gh: something else")), "gh api x: gh: something else")


class Gh(unittest.TestCase):
    class Done:
        def __init__(self, code, out="", err=""):
            self.returncode, self.stdout, self.stderr = code, out, err

    def test_logs_are_read_with_escape_sequences_allowed(self):
        calls = []
        def run(cmd, **kw):
            calls.append(cmd)
            return self.Done(0, "\x1b[36mlog\x1b[0m")
        self.assertIn("log", af.gh("repos/o/r/actions/jobs/1/logs", raw=True, run=run))
        self.assertIn(af.ESCAPES, calls[0])

    def test_old_gh_without_the_flag_retries_plain(self):
        calls = []
        def run(cmd, **kw):
            calls.append(cmd)
            if af.ESCAPES in cmd:
                return self.Done(1, err="unknown flag: --allow-escape-sequences")
            return self.Done(0, "log")
        self.assertEqual(af.gh("x/logs", raw=True, run=run), "log")
        self.assertEqual(len(calls), 2)
        self.assertNotIn(af.ESCAPES, calls[1])

    def test_json_calls_do_not_take_the_flag(self):
        calls = []
        def run(cmd, **kw):
            calls.append(cmd)
            return self.Done(0, '{"a": 1}')
        self.assertEqual(af.gh("x", run=run), {"a": 1})
        self.assertNotIn(af.ESCAPES, calls[0])


if __name__ == "__main__":
    unittest.main()
