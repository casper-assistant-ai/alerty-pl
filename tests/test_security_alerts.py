import os
import sys
import unittest
from unittest.mock import patch, MagicMock
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import security_alerts as sa


class SecurityAlertsTest(unittest.TestCase):
    def test_secret_value_is_never_kept(self):
        rec = sa.from_secret_scanning({"number": 3, "secret": "ghp_abcdef", "secret_type": "github_personal_access_token",
                                       "secret_type_display_name": "GitHub PAT", "html_url": "u"})
        self.assertNotIn("ghp_abcdef", repr(rec))
        self.assertEqual(rec["kind"], "secret-scanning")

    def test_code_scanning_shape(self):
        rec = sa.from_code_scanning({"number": 1, "rule": {"id": "js/x", "severity": "warning",
                                                           "security_severity_level": "medium", "tags": ["security"]},
                                     "tool": {"name": "CodeQL"},
                                     "most_recent_instance": {"location": {"path": "a.js", "start_line": 5},
                                                              "message": {"text": "m"}}})
        self.assertEqual((rec["path"], rec["line"], rec["severity"]), ("a.js", 5, "medium"))

    def test_covered_refs_and_pending(self):
        refs = sa.covered_refs([
            {"number": 12, "is_pr": True, "body": "Fix.\n\nAlerts: code-scanning#1, dependabot#4\n"},
            {"number": 13, "body": "Alert: secret-scanning#2"},
            {"number": 14, "body": "mentions code-scanning#9 in prose only"},
        ])
        self.assertEqual(refs, {"code-scanning#1": "PR #12", "dependabot#4": "PR #12", "secret-scanning#2": "issue #13"})
        alerts = [{"kind": "code-scanning", "number": 1}, {"kind": "code-scanning", "number": 9}]
        self.assertEqual([a["number"] for a in sa.mark_pending(alerts, refs)], [9])

    def test_the_fixer_pr_is_known_by_its_footer_and_author_not_by_its_title(self):
        # security audit #329, finding 3: any account could title a PR `[security-fixer] ...` and, with an
        # `Alerts:` line, keep the fixer from an alert; the gate's rule since #164 is the footer and the author
        bot, stranger = {"login": "github-actions[bot]"}, {"login": "someone"}
        footer = ("Fix.\n\nAlerts: code-scanning#40\n\n<!-- gh-aw-workflow-id: security-fixer -->\n"
                  "<!-- gh-aw-agentic-workflow: Security fixer, engine: claude, model: glm-5.4, id: 1, "
                  "workflow_id: security-fixer, run: https://example.invalid/a/actions/runs/1 -->\n"
                  "<!-- gh-aw-execution: {} -->\n")
        fixer = {"number": 50, "user": bot, "title": "any title", "body": footer}
        titled = {"number": 51, "user": stranger, "title": "[security-fixer] tidy", "body": "Alerts: code-scanning#40"}
        self.assertEqual([p["number"] for p in sa.fixer_prs([fixer, titled])], [50])
        self.assertTrue(sa.fixer_prs([fixer])[0]["is_pr"])
        for bad in (titled,
                    {**titled, "user": bot},                                              # the bot, no footer
                    {**fixer, "body": footer.replace("security-fixer", "issue-worker")},   # another agent's footer
                    {**fixer, "body": footer + "text after the footer"},                   # the footer must end the body
                    {**fixer, "body": footer.replace("<!-- gh-aw-workflow-id: security-fixer -->",
                                                      "<!-- gh-aw-workflow-id: security-fixer -->\n<!-- gh-aw-workflow-id: issue-worker -->")}):
            self.assertFalse(sa.is_security_fixer_pr(bad), bad["number"])
        # so only the fixer's PR covers an alert; the titled one hides nothing
        refs = sa.covered_refs(sa.fixer_prs([fixer, titled]) + [{"number": 60, "body": "Alerts: dependabot#7"}])
        self.assertEqual(refs, {"code-scanning#40": "PR #50", "dependabot#7": "issue #60"})

    def test_dismissal_reasons(self):
        self.assertEqual(sa.check_dismissal("code-scanning", "false_positive", "x" * 30)[0], "false positive")
        self.assertEqual(sa.check_dismissal("dependabot", "not_used", "x" * 30)[0], "not_used")
        self.assertEqual(sa.check_dismissal("secret-scanning", "used_in_tests", "x" * 30)[0], "used_in_tests")
        with self.assertRaises(ValueError):
            sa.check_dismissal("secret-scanning", "tolerable_risk", "x" * 30)   # a live secret is never "fine"
        with self.assertRaises(ValueError):
            sa.check_dismissal("code-scanning", "revoked", "x" * 30)
        with self.assertRaises(ValueError):
            sa.check_dismissal("code-quality", "false_positive", "x" * 30)
        with self.assertRaises(ValueError):
            sa.check_dismissal("code-scanning", "false_positive", "too short")
        self.assertEqual(len(sa.check_dismissal("code-scanning", "false_positive", "y" * 500)[1]), sa.COMMENT_MAX)

    def test_flows_from_sarif(self):
        sarif = {"runs": [{"results": [{
            "ruleId": "js/x",
            "locations": [{"physicalLocation": {"artifactLocation": {"uri": "a.js"}, "region": {"startLine": 5}}}],
            "codeFlows": [{"threadFlows": [{"locations": [
                {"location": {"physicalLocation": {"artifactLocation": {"uri": "b.js"}, "region": {"startLine": 2}},
                              "message": {"text": "error"}}}]}]}]}]}]}
        self.assertEqual(sa.flows_by_location(sarif), {("js/x", "a.js", 5): [["b.js:2 error"]]})

    def test_markdown_lists_unreadable_kinds(self):
        md = sa.to_markdown({"repo": "o/r", "unreadable": {"dependabot": "HTTP 403: no"},
                             "alerts": [{"kind": "code-scanning", "number": 1, "rule": "js/x", "path": "a.js",
                                         "line": 5, "covered_by": "PR #2"}]})
        self.assertIn("dependabot: not readable", md)
        self.assertIn("covered by PR #2", md)
        self.assertIn("1 open, 0 not covered", md)

    def test_request_retries_on_5xx_then_succeeds(self):
        # a urlopen that raises HTTPError 502 twice and answers on the third call gives the answer
        success_response = MagicMock()
        success_response.read.return_value = b'{"result": "ok"}'
        success_response.headers = {}
        success_response.__enter__ = lambda self: self
        success_response.__exit__ = lambda self, *args: None
        responses = [
            urllib.error.HTTPError("http://test", 502, "Bad Gateway", {}, None),
            urllib.error.HTTPError("http://test", 502, "Bad Gateway", {}, None),
            success_response,
        ]
        with patch("urllib.request.urlopen", side_effect=responses) as mock_urlopen:
            with patch.object(sa, "token", return_value="test-token"):
                result, link = sa.request("/test", method="GET")
                self.assertEqual(result, {"result": "ok"})
                self.assertEqual(mock_urlopen.call_count, 3)

    def test_request_retries_exhausted_raises_apierror(self):
        # one that raises it four times ends in an ApiError that names the status
        responses = [
            urllib.error.HTTPError("http://test", 502, "Bad Gateway", {}, None),
            urllib.error.HTTPError("http://test", 502, "Bad Gateway", {}, None),
            urllib.error.HTTPError("http://test", 502, "Bad Gateway", {}, None),
            urllib.error.HTTPError("http://test", 502, "Bad Gateway", {}, None),
        ]
        with patch("urllib.request.urlopen", side_effect=responses) as mock_urlopen:
            with patch.object(sa, "token", return_value="test-token"):
                with self.assertRaises(sa.ApiError) as cm:
                    sa.request("/test", method="GET")
                self.assertIn("502", str(cm.exception))
                self.assertEqual(mock_urlopen.call_count, 4)

    def test_request_no_retry_on_post(self):
        # POST requests are not retried
        responses = [
            urllib.error.HTTPError("http://test", 502, "Bad Gateway", {}, None),
        ]
        with patch("urllib.request.urlopen", side_effect=responses) as mock_urlopen:
            with patch.object(sa, "token", return_value="test-token"):
                with self.assertRaises(sa.ApiError) as cm:
                    sa.request("/test", method="POST", body={})
                self.assertIn("502", str(cm.exception))
                self.assertEqual(mock_urlopen.call_count, 1)

    def test_request_no_retry_on_4xx(self):
        # 4xx errors are not retried
        responses = [
            urllib.error.HTTPError("http://test", 404, "Not Found", {}, None),
        ]
        with patch("urllib.request.urlopen", side_effect=responses) as mock_urlopen:
            with patch.object(sa, "token", return_value="test-token"):
                with self.assertRaises(sa.ApiError) as cm:
                    sa.request("/test", method="GET")
                self.assertIn("404", str(cm.exception))
                self.assertEqual(mock_urlopen.call_count, 1)

    def test_request_retries_on_urlerror(self):
        # connection errors (URLError) are retried for GET
        success_response = MagicMock()
        success_response.read.return_value = b'{"result": "ok"}'
        success_response.headers = {}
        success_response.__enter__ = lambda self: self
        success_response.__exit__ = lambda self, *args: None
        responses = [
            urllib.error.URLError("Connection refused"),
            urllib.error.URLError("Connection refused"),
            success_response,
        ]
        with patch("urllib.request.urlopen", side_effect=responses) as mock_urlopen:
            with patch.object(sa, "token", return_value="test-token"):
                result, link = sa.request("/test", method="GET")
                self.assertEqual(result, {"result": "ok"})
                self.assertEqual(mock_urlopen.call_count, 3)


if __name__ == "__main__":
    unittest.main()
