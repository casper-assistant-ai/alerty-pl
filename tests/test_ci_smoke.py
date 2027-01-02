"""CI live smoke: unreachable gov.pl warns and passes; a parse failure still fails."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import ci_smoke
import rcb

CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
UPDATE = (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")


def fetch_failed(detail):
    return RuntimeError(
        f"fetch failed: https://www.gov.pl/web/rcb/komunikaty?page=1&size=10: {detail}")


class Unreachable(unittest.TestCase):
    def test_network_timeout_dns_refused_reset(self):
        cases = [
            fetch_failed("<urlopen error [Errno 101] Network is unreachable>"),
            fetch_failed("<urlopen error timed out>"),
            fetch_failed("timed out"),
            fetch_failed("<urlopen error [Errno -2] Name or service not known>"),
            fetch_failed("<urlopen error [Errno -3] Temporary failure in name resolution>"),
            fetch_failed("<urlopen error [Errno 111] Connection refused>"),
            fetch_failed("<urlopen error [Errno 104] Connection reset by peer>"),
            fetch_failed("<urlopen error [Errno 113] No route to host>"),
            TimeoutError("timed out"),
            ConnectionRefusedError(111, "Connection refused"),
            ConnectionResetError(104, "Connection reset by peer"),
            urllib.error.URLError(OSError(101, "Network is unreachable")),
        ]
        for err in cases:
            with self.subTest(err=err):
                self.assertTrue(ci_smoke.is_unreachable(err), err)

    def test_http_403_and_5xx_are_a_geo_block_or_outage(self):
        for detail in ("HTTP Error 403: Forbidden", "HTTP Error 500: Internal Server Error",
                       "HTTP Error 502: Bad Gateway", "HTTP Error 503: Service Unavailable"):
            with self.subTest(detail=detail):
                self.assertTrue(ci_smoke.is_unreachable(fetch_failed(detail)), detail)
        err = urllib.error.HTTPError("https://www.gov.pl/", 403, "Forbidden", hdrs=None, fp=None)
        self.assertTrue(ci_smoke.is_unreachable(err))
        err = urllib.error.HTTPError("https://www.gov.pl/", 503, "Unavailable", hdrs=None, fp=None)
        self.assertTrue(ci_smoke.is_unreachable(err))

    def test_parse_failure_and_http_404_are_reachable(self):
        cases = [
            RuntimeError("list page 1 has no items: the gov.pl layout may have changed"),
            RuntimeError("not the alert page: https://www.gov.pl/web/rcb/x: gov.pl answered "
                         "«Portal Gov.pl» 3 times"),
            RuntimeError("no alerts"),
            fetch_failed("HTTP Error 404: Not Found"),
            fetch_failed("HTTP Error 401: Unauthorized"),
            ValueError("alerts.json is not JSON"),
        ]
        for err in cases:
            with self.subTest(err=err):
                self.assertFalse(ci_smoke.is_unreachable(err), err)


class SmokeRun(unittest.TestCase):
    def run_smoke(self, update, out):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = ci_smoke.smoke(out, update=update)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_unreachable_warns_and_passes(self):
        def boom():
            raise fetch_failed("<urlopen error [Errno 101] Network is unreachable>")

        with tempfile.TemporaryDirectory() as d:
            code, out, err = self.run_smoke(boom, d)
        self.assertEqual(code, 0)
        self.assertIn("::warning::gov.pl unreachable, live smoke skipped:", out)
        self.assertIn("Network is unreachable", out)
        self.assertEqual(err, "")

    def test_http_403_warns_and_passes(self):
        def boom():
            raise fetch_failed("HTTP Error 403: Forbidden")

        with tempfile.TemporaryDirectory() as d:
            code, out, _ = self.run_smoke(boom, d)
        self.assertEqual(code, 0)
        self.assertIn("::warning::", out)

    def test_parse_failure_still_raises(self):
        def boom():
            raise RuntimeError("list page 1 has no items: the gov.pl layout may have changed")

        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError, "list page 1 has no items"):
                ci_smoke.smoke(d, update=boom)

    def test_zero_alerts_fails(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "alerts.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"alerts": []}, fh)
            code, _, err = self.run_smoke(lambda: None, d)
        self.assertEqual(code, 1)
        self.assertIn("no alerts", err)

    def test_parsed_alerts_pass(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "alerts.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"alerts": [{"id": "a"}]}, fh)
            code, out, _ = self.run_smoke(lambda: None, d)
        self.assertEqual(code, 0)
        self.assertIn("1 alerts", out)

    def test_cli_unreachable_exits_zero(self):
        err = fetch_failed("<urlopen error [Errno 101] Network is unreachable>")
        with tempfile.TemporaryDirectory() as d:
            stdout = io.StringIO()
            with mock.patch.object(rcb, "update", side_effect=err), redirect_stdout(stdout):
                code = ci_smoke.main(["--out", d])
        self.assertEqual(code, 0)
        self.assertIn("::warning::", stdout.getvalue())


class Wiring(unittest.TestCase):
    def test_ci_smoke_step_uses_the_helper(self):
        self.assertIn("scripts/ci_smoke.py", CI)
        self.assertNotIn("python3 -I scripts/rcb.py update --pages 1 --out /tmp/smoke", CI)

    def test_update_data_still_fails_on_a_fetch_error(self):
        self.assertIn("python3 -I scripts/rcb.py update --pages 3", UPDATE)
        self.assertNotIn("ci_smoke.py", UPDATE)

    def test_failed_scrape_still_deploys_saved_docs_then_fails_the_run(self):
        scrape = UPDATE.split("id: scrape", 1)[1].split("- name:", 1)[0]
        self.assertIn("continue-on-error: true", scrape)
        after = UPDATE.split("id: scrape", 1)[1]
        for needle in (
            "Release and changelog",
            "Commit data when alerts changed",
            "Regenerate the blog, JSON-LD and the sitemap",
            "actions/upload-pages-artifact@v4",
            "id: deploy",
        ):
            self.assertIn(needle, after)
        self.assertIn("if: ${{ always() && steps.scrape.outcome == 'failure' }}", UPDATE)
        self.assertLess(
            UPDATE.index("id: deploy"),
            UPDATE.index("always() && steps.scrape.outcome == 'failure'"),
        )
        doctor = UPDATE.split("always() && steps.scrape.outcome == 'failure'", 1)[1]
        self.assertIn("parser-doctor.lock.yml", doctor)
        self.assertIn("exit 1", doctor)
        self.assertNotIn("if: failure() && steps.scrape.outcome == 'failure'", UPDATE)


if __name__ == "__main__":
    unittest.main()
