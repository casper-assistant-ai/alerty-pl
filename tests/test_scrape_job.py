"""Self-hosted scrape job: classify gov.pl failures and pin the Update data split."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import scrape_job

UPDATE = (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
GATE = (ROOT / ".github" / "workflows" / "agent-pr-gate.yml").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def fetch_failed(detail):
    return RuntimeError(
        f"fetch failed: https://www.gov.pl/web/rcb/komunikaty?page=1&size=10: {detail}")


class Classify(unittest.TestCase):
    def test_network_is_unreachable(self):
        err = fetch_failed("<urlopen error [Errno 101] Network is unreachable>")
        self.assertEqual(scrape_job.classify(err), "unreachable")

    def test_parse_failure_is_parse(self):
        err = RuntimeError("list page 1 has no items: the gov.pl layout may have changed")
        self.assertEqual(scrape_job.classify(err), "parse")


class Run(unittest.TestCase):
    def run_job(self, update, out, status):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = scrape_job.run(3, out, status, update=update)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_ok_writes_status(self):
        with tempfile.TemporaryDirectory() as d:
            alerts = os.path.join(d, "alerts.json")
            status = os.path.join(d, "status.json")

            def update():
                with open(alerts, "w", encoding="utf-8") as fh:
                    json.dump({"alerts": [{"id": "a"}]}, fh)

            code, out, _ = self.run_job(update, d, status)
            self.assertEqual(code, 0)
            self.assertIn("scrape ok", out)
            with open(status, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["kind"], "ok")

    def test_unreachable_is_not_a_parse_failure(self):
        def boom():
            raise fetch_failed("<urlopen error [Errno 101] Network is unreachable>")

        with tempfile.TemporaryDirectory() as d:
            status = os.path.join(d, "status.json")
            code, out, _ = self.run_job(boom, d, status)
            self.assertEqual(code, 1)
            self.assertIn("scrape unreachable", out)
            with open(status, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["kind"], "unreachable")

    def test_parse_failure_is_parse(self):
        def boom():
            raise RuntimeError("list page 1 has no items: the gov.pl layout may have changed")

        with tempfile.TemporaryDirectory() as d:
            status = os.path.join(d, "status.json")
            code, out, _ = self.run_job(boom, d, status)
            self.assertEqual(code, 1)
            self.assertIn("scrape parse", out)
            with open(status, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["kind"], "parse")


class Wiring(unittest.TestCase):
    def test_scrape_runs_on_the_polish_self_hosted_runner(self):
        scrape = UPDATE.split("jobs:", 1)[1].split("update:", 1)[0]
        self.assertIn("runs-on: [self-hosted, pl-home]", scrape)
        self.assertIn("timeout-minutes: 10", scrape)
        self.assertIn("contents: read", scrape)
        self.assertIn("group: rcb-scrape-pl-home", scrape)
        self.assertIn("python3 -I scripts/scrape_job.py --pages 3", scrape)
        self.assertIn("actions/upload-artifact@v4", scrape)
        self.assertNotIn("UPDATE_DEPLOY_KEY", scrape)
        self.assertNotIn("secrets.", scrape)
        self.assertIn("github.event_name == 'schedule'", scrape)
        self.assertIn("github.event_name == 'workflow_dispatch'", scrape)
        self.assertIn("github.event_name == 'push'", scrape)
        self.assertIn("github.event.repository.fork == false", scrape)
        self.assertNotIn("pull_request", scrape)
        self.assertNotIn("ubuntu-latest", scrape)

    def test_hosted_job_deploys_and_does_not_scrape_gov_pl(self):
        hosted = UPDATE.split("\n  update:", 1)[1]
        self.assertIn("runs-on: ubuntu-latest", hosted)
        self.assertNotIn("scripts/rcb.py update", hosted)
        self.assertNotIn("scripts/scrape_job.py", hosted)
        self.assertIn("gh run download", hosted)
        self.assertIn("12 * 60", hosted)
        self.assertIn("actions/upload-pages-artifact@v4", hosted)
        self.assertIn("id: deploy", hosted)
        self.assertIn("Compare scraped data with the committed copy", hosted)
        self.assertIn("docs/data/alerts.json docs/data/archive.json docs/data/unmatched.json", hosted)
        self.assertIn("steps.data.outputs.deploy == 'true'", hosted)
        self.assertLess(hosted.index("id: deploy"), hosted.index("scripts/git_publish.py push"))

    def test_schedule_is_every_five_minutes_and_runs_do_not_overlap(self):
        self.assertIn('cron: "0,5,10,15,20,25,30,35,40,45,50,55 * * * *"', UPDATE)
        self.assertNotIn('cron: "0,30 * * * *"', UPDATE)
        self.assertIn("group: update-data", UPDATE)
        self.assertIn("cancel-in-progress: false", UPDATE)

    def test_parser_doctor_only_on_parse_failure(self):
        self.assertIn("steps.scrape.outputs.kind == 'parse'", UPDATE)
        self.assertIn("parser-doctor.lock.yml", UPDATE)
        self.assertNotIn("steps.scrape.outcome == 'failure'", UPDATE)
        doctor = UPDATE.split("steps.scrape.outputs.kind == 'parse'", 1)[1]
        self.assertIn("parser-doctor.lock.yml", doctor)

    def test_saved_docs_still_deploy_when_the_scrape_is_missing(self):
        hosted = UPDATE.split("\n  update:", 1)[1]
        self.assertLess(hosted.index("Wait for the self-hosted scrape"), hosted.index("id: deploy"))
        self.assertIn("publishing the saved docs/data", hosted)
        self.assertIn("Fail when the scrape did not refresh the data", hosted)

    def test_ci_and_gate_do_not_require_gov_pl_from_hosted_runners(self):
        self.assertIn("scripts/ci_smoke.py", CI)
        self.assertIn("scripts/ci_smoke.py", GATE)
        self.assertNotIn("scripts/rcb.py update --pages 1 --out /tmp/gate-", GATE)
        self.assertNotIn("self-hosted", CI)
        self.assertNotIn("self-hosted", GATE)


if __name__ == "__main__":
    unittest.main()
