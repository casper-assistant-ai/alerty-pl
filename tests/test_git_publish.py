"""Update data push retries: rebase onto a moved main, skip a tag the remote already has."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import git_publish

UPDATE = (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")


def git(cwd, *args, check=True):
    return subprocess.run(["git", "-C", str(cwd), *args], check=check, capture_output=True, text=True)


def init_repo(path):
    git(path, "init", "-b", "main")
    git(path, "config", "user.name", "test")
    git(path, "config", "user.email", "test@example.com")
    (path / "README").write_text("one\n", encoding="utf-8")
    git(path, "add", "README")
    git(path, "commit", "-m", "feat: start")


class PublishRetry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.remote = base / "remote.git"
        self.local = base / "local"
        self.other = base / "other"
        git(base, "init", "--bare", "-b", "main", str(self.remote))
        self.local.mkdir()
        init_repo(self.local)
        git(self.local, "remote", "add", "origin", str(self.remote))
        git(self.local, "push", "-u", "origin", "main")
        git(base, "clone", str(self.remote), str(self.other))
        git(self.other, "config", "user.name", "other")
        git(self.other, "config", "user.email", "other@example.com")
        self.root_patch = mock.patch.object(git_publish, "ROOT", self.local)
        self.root_patch.start()

    def tearDown(self):
        self.root_patch.stop()
        self.tmp.cleanup()

    def test_push_rebases_when_main_moved(self):
        (self.other / "README").write_text("remote\n", encoding="utf-8")
        git(self.other, "commit", "-am", "fix: remote")
        git(self.other, "push", "origin", "main")
        (self.local / "data.txt").write_text("alerts\n", encoding="utf-8")
        git(self.local, "add", "data.txt")
        git(self.local, "commit", "-m", "chore(data): 1 active, 1 alerts")
        sleeps = []
        self.assertEqual(git_publish.push_main(sleeper=lambda n: sleeps.append(n)), 0)
        self.assertTrue(sleeps)
        log = git(self.remote, "log", "--format=%s", "main").stdout
        self.assertIn("chore(data): 1 active, 1 alerts", log)
        self.assertIn("fix: remote", log)

    def test_push_gives_up_after_five_attempts(self):
        sleeps = []
        with mock.patch.object(git_publish, "git", side_effect=self.reject_push):
            self.assertEqual(git_publish.push_main(attempts=5, sleeper=sleeps.append), 1)
        self.assertEqual(len(sleeps), 4)

    def reject_push(self, *args, check=True):
        if args[:2] == ("push", "origin"):
            return subprocess.CompletedProcess(args, 1, "", "rejected\n")
        if args[0] == "fetch" or args[0] == "pull":
            return subprocess.CompletedProcess(args, 0, "", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    def test_push_tags_skips_a_tag_the_remote_already_holds(self):
        git(self.local, "tag", "-a", "v1.42.0", "-m", "v1.42.0")
        git(self.local, "push", "origin", "v1.42.0")
        (self.local / "README").write_text("later\n", encoding="utf-8")
        git(self.local, "commit", "-am", "feat: later")
        git(self.local, "tag", "-d", "v1.42.0")
        git(self.local, "tag", "-a", "v1.42.0", "-m", "other", "HEAD")
        self.assertEqual(git_publish.push_tags(sleeper=lambda _n: None), 0)
        remote = git_publish.remote_tag_commit("v1.42.0")
        first = git(self.other, "rev-parse", "HEAD").stdout.strip()
        self.assertEqual(remote, first)


class WorkflowWiring(unittest.TestCase):
    def test_one_update_data_run_at_a_time(self):
        block = UPDATE.split("concurrency:", 1)[1].split("jobs:", 1)[0]
        self.assertIn("group: update-data", block)
        self.assertIn("cancel-in-progress: false", block)

    def test_pages_deploy_runs_before_the_git_push(self):
        hosted = UPDATE.split("\n  update:", 1)[1]
        self.assertLess(hosted.index("id: deploy"), hosted.index("scripts/git_publish.py push"))
        self.assertIn("continue-on-error: true", hosted.split("id: persist", 1)[1][:200])
        self.assertIn("scripts/git_publish.py sync", hosted)
        helper = (ROOT / "scripts" / "git_publish.py").read_text(encoding="utf-8")
        self.assertIn('"--rebase"', helper)
        self.assertIn("ATTEMPTS = 5", helper)
        self.assertIn("the data is live", hosted)


if __name__ == "__main__":
    unittest.main()
