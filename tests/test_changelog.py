import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import changelog

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "changelog.py"


def c(subject, body=""):
    return {"sha": "0" * 40, "date": "2026-11-21T00:00:00+01:00", "subject": subject, "body": body,
            "cc": changelog.parse(subject, body)}


class Parse(unittest.TestCase):
    def test_conventional(self):
        p = changelog.parse("feat(map): day slider")
        self.assertEqual((p["type"], p["scope"], p["breaking"], p["desc"]), ("feat", "map", False, "day slider"))

    def test_breaking_bang_and_footer(self):
        self.assertTrue(changelog.parse("feat!: new data format")["breaking"])
        self.assertTrue(changelog.parse("fix: x", "BREAKING CHANGE: alerts.json moved")["breaking"])

    def test_rejects_free_text_and_unknown_types(self):
        self.assertIsNone(changelog.parse("Add a map"))
        self.assertIsNone(changelog.parse("feature: a map"))
        self.assertIsNone(changelog.parse("feat:no space"))


class Versions(unittest.TestCase):
    def test_level(self):
        self.assertEqual(changelog.level([c("docs: readme"), c("fix: y")]), "patch")
        self.assertEqual(changelog.level([c("fix: y"), c("feat(map): x")]), "minor")
        self.assertEqual(changelog.level([c("feat!: x"), c("fix: y")]), "major")
        self.assertIsNone(changelog.level([c("docs: readme"), c("chore(data): 2 active")]))

    def test_bump(self):
        self.assertEqual(changelog.bump((1, 5, 1), "minor"), (1, 6, 0))
        self.assertEqual(changelog.bump((1, 5, 1), "patch"), (1, 5, 2))
        self.assertEqual(changelog.bump((1, 5, 1), "major"), (2, 0, 0))

    def test_lint(self):
        self.assertEqual(changelog.lint_subjects(["feat: a", "chore(data): 1 active, 2 alerts", "data: old bot"]), 0)
        self.assertEqual(changelog.lint_subjects(["Update stuff"]), 1)

    def test_lint_good_subjects(self):
        good = [
            "feat(map): day slider over the archive",
            "fix(parser): keep the old archive on a failed page",
            "feat(site)!: alerts.json moves to per-powiat files",
            'revert: "feat(map): day slider" again',
            "perf(parser): fewer detail-page fetches",
            "chore(release): v1.0.0",
        ]
        self.assertEqual(changelog.lint_subjects(good), 0)

    def test_lint_breaking_subjects(self):
        self.assertEqual(changelog.lint_subjects(["feat!: new data format", "fix(parser)!: drop legacy fields",
                                                  "fix: x (BREAKING CHANGE: alerts.json moved)"]), 0)
        self.assertTrue(changelog.parse("fix: x", "BREAKING CHANGE: alerts.json moved")["breaking"])
        self.assertEqual(changelog.level([c("fix: x", "BREAKING CHANGE: alerts.json moved")]), "major")

    def test_lint_bad_subjects(self):
        bad = ["Add a map", "feature: a map", "feat:no space", "fix:", "feat(): empty scope",
               "feat(Map): uppercase scope", "feat: ", "fix\nsecond line"]
        self.assertEqual(changelog.lint_subjects(bad), 1)


class LintCli(unittest.TestCase):
    """`lint --title` checks one PR title without touching git."""

    def run_lint(self, title):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "lint", "--title", title],
                              capture_output=True, text=True)

    def test_good_title_passes(self):
        # ci.yml strips the "[agent-name] " prefix before linting a PR title
        r = self.run_lint("test(changelog): cover lint")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_agent_prefix_alone_is_not_conventional(self):
        self.assertEqual(changelog.lint_subjects(["[issue-worker] test(changelog): cover lint"]), 1)

    def test_bad_title_fails_with_a_hint(self):
        r = self.run_lint("Honest status signals")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a Conventional Commit", r.stderr)
        self.assertIn("feat", r.stderr)

    def test_cut_title_fails_and_names_the_cut(self):
        # PR #180: the create-pull-request tool stored 128 characters, a line break and a marker that is cut
        # too; the type and the scope were right, so the hint of the format misled the CI doctor (#189)
        title = ("chore(process): issue-worker runs of managed issues call noop, a python clock for the 80% "
                 "rule, the ledger of t\n[Content truncat")
        self.assertEqual(len(title), 128)
        self.assertIsNone(changelog.parse(title))  # the rejection stays
        self.assertEqual(changelog.lint_subjects([title]), 1)
        r = self.run_lint(title)
        self.assertEqual(r.returncode, 1)
        self.assertIn("the title was cut: 128 characters, the cut after 111", r.stderr)
        self.assertIn("shorten the PR title", r.stderr)
        self.assertNotIn("Use <type>", r.stderr)

    def test_cut_marker_without_a_line_break_is_rejected_too(self):
        title = "fix(map): a day slider over the whole archive of [Content truncat"
        self.assertIsNotNone(changelog.parse(title))  # CC alone takes the marker for a description
        self.assertEqual(changelog.lint_subjects([title]), 1)

    def test_the_finished_parts_of_a_cut_title(self):
        # the gate puts them on the PR; #502 (2026-12-16) had red checks and a doctor's session for its cut title
        for cut, whole in (
                ("[process-doctor] chore(process): ledger of 2026-12-16: slow-model 24, provider-overload 12, cut-answer 4, CAO engine-crash 4, un\n[Content truncat",
                 "[process-doctor] chore(process): ledger of 2026-12-16: slow-model 24, provider-overload 12, cut-answer 4, CAO engine-crash 4"),
                ("chore(process): issue-worker runs of managed issues call noop, a python clock for the 80% rule, the ledger of t\n[Content truncat",
                 "chore(process): issue-worker runs of managed issues call noop, a python clock for the 80% rule"),
                ("fix(map): a day slider over the whole archive of the regi[Content truncat", "fix(map): a day slider over the whole archive"),
                ("fix(map): a day slider over the whole archive of every region (the counties of one voi\n[Con",
                 "fix(map): a day slider over the whole archive of every region"),
                ("fix(map): one, a long clause that nothing separates from the beginning of this title and goes on and o\n[Con",
                 "fix(map): one, a long clause that nothing separates from the beginning of this title and goes")):
            self.assertEqual(changelog.whole(cut), whole)
            self.assertEqual(changelog.lint_subjects([whole.removeprefix("[process-doctor] ")]), 0)
        for title in ("fix(map): a day slider, with the archive", "no type, but whole"):
            self.assertEqual(changelog.whole(title), title)
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "whole", "--title", "fix(map): a slider, the archive o\n[Content truncat"], capture_output=True, text=True)
        self.assertEqual(r.stdout, "fix(map): a slider\n")

    def test_a_long_whole_title_passes(self):
        # 128 is a rule for agents, not a limit of the lint: a commit subject has none
        title = ("fix(changelog): the lint names a PR title that the tooling cut, with its length and "
                 "where the cut fell, and keeps rejecting it on the line break and on the marker")
        self.assertGreater(len(title), 128)
        self.assertEqual(changelog.lint_subjects([title]), 0)


class FullTimestamp(unittest.TestCase):
    """Releases and changes keep the full commit stamp: the Zmiany page shows HH:MM (#49)."""

    def commit(self, sha, date, subject):
        return {"sha": sha, "date": date, "subject": subject, "body": "", "cc": changelog.parse(subject)}

    def test_entry_keeps_the_full_stamp_next_to_the_day(self):
        e = changelog.entry(self.commit("a" * 40, "2026-11-21T21:32:05+01:00", "feat(map): slider"))
        self.assertEqual(e["date"], "2026-11-21")
        self.assertEqual(e["time"], "2026-11-21T21:32:05+01:00")

    def test_released_cut_carries_the_tagged_commit_stamp(self):
        first = self.commit("a" * 40, "2026-11-21T20:00:00+01:00", "feat: the map")
        tagged = self.commit("b" * 40, "2026-11-22T23:04:12+01:00", "fix(map): label")
        with mock.patch.object(changelog, "tags", return_value={tagged["sha"]: (1, 0, 0)}), \
                mock.patch.object(changelog, "commits", return_value=[first, tagged]), \
                mock.patch.object(changelog, "history", return_value=[first, tagged]):
            rels = changelog.releases()
        self.assertEqual(rels[0]["date"], "2026-11-22")
        self.assertEqual(rels[0]["time"], "2026-11-22T23:04:12+01:00")

    def test_unreleased_entry_carries_the_last_commit_stamp(self):
        pending = self.commit("c" * 40, "2026-11-23T06:12:00+01:00", "docs: readme")
        with mock.patch.object(changelog, "tags", return_value={}), \
                mock.patch.object(changelog, "commits", return_value=[pending]), \
                mock.patch.object(changelog, "history", return_value=[pending]):
            rels = changelog.releases()
        self.assertIsNone(rels[0]["version"])
        self.assertEqual(rels[0]["date"], "2026-11-23")
        self.assertEqual(rels[0]["time"], "2026-11-23T06:12:00+01:00")


class NextVersion(unittest.TestCase):
    """next_version() cuts the unreleased commits against the last version tag."""

    def releases(self, pending, last="1.2.3"):
        rels = []
        if pending:
            rels.append({"version": None, "date": "2026-11-22", "sha": "f" * 40, "commits": pending})
        if last:
            rels.append({"version": last, "date": "2026-11-20", "sha": "e" * 40, "commits": []})
        return rels

    def next(self, pending, last="1.2.3", taken=()):
        with mock.patch.object(changelog, "releases", return_value=self.releases(pending, last)), \
                mock.patch.object(changelog, "existing_versions", return_value=list(taken)):
            return changelog.next_version()

    def test_fix_perf_and_feat(self):
        self.assertEqual(self.next([c("fix(map): label")]), "1.2.4")
        self.assertEqual(self.next([c("perf(parser): cache pages"), c("docs: readme")]), "1.2.4")
        self.assertEqual(self.next([c("fix: y"), c("feat(map): slider")]), "1.3.0")

    def test_breaking_asks_for_a_major(self):
        self.assertEqual(self.next([c("feat(site)!: new data format")]), "2.0.0")
        self.assertEqual(self.next([c("fix: x", "BREAKING CHANGE: alerts.json moved")]), "2.0.0")

    def test_nothing_releasable(self):
        self.assertIsNone(self.next([c("docs: readme"), c("chore(data): 2 active")]))
        self.assertIsNone(self.next([]))  # everything is tagged already

    def test_first_release(self):
        self.assertEqual(self.next([c("feat: the map")], last=None), "0.1.0")
        self.assertEqual(self.next([c("feat!: the map")], last=None), "1.0.0")

    def test_an_existing_tag_name_is_not_reused(self):
        self.assertEqual(self.next([c("feat(map): slider")], taken=[(1, 3, 0)]), "1.4.0")
        self.assertEqual(self.next([c("fix(map): label")], taken=[(1, 2, 4), (1, 2, 5)]), "1.2.6")


class LegacyMap(unittest.TestCase):
    """LEGACY maps prose commits (pre-convention, web editor) to Conventional subjects (#55, #57)."""

    def test_every_mapping_parses(self):
        for sha, subject in changelog.LEGACY.items():
            with self.subTest(sha=sha):
                self.assertIsNotNone(changelog.parse(subject), subject)

    def test_web_editor_prose_commit_becomes_ci(self):
        # 8253358 "Update dependabot configuration for weekly checks" reached main as prose and
        # failed the CI lint; commits() must read it through LEGACY as a non-releasing ci change.
        rec = ("8253358fd0a8e80dd42d6eef944638f3bf5c807a\x1f2026-11-23T11:40:00+01:00\x1f"
               "Update dependabot configuration for weekly checks\x1f\x1e")
        with mock.patch.object(changelog, "git", return_value=rec):
            items = changelog.commits()
        self.assertEqual(len(items), 1)
        cc = items[0]["cc"]
        self.assertEqual((cc["type"], cc["scope"]), ("ci", None))
        self.assertIsNone(changelog.level(items))  # a mapped ci/chore commit asks for no release

    def test_workflow_self_update_commit_mapped_to_ci(self):
        # 57f31ae "site-designer: timeout-minutes 25 -> 45" was pushed to main by a workflow's
        # self-update with an invalid type; commits() must read it through LEGACY as ci(workflow).
        rec = ("57f31ae6aeef9f45eab2f6db7d29f05ead16fd5b\x1f2026-12-17T12:00:00+01:00\x1f"
               "site-designer: timeout-minutes 25 -> 45\x1f\x1e")
        with mock.patch.object(changelog, "git", return_value=rec):
            items = changelog.commits()
        self.assertEqual(len(items), 1)
        cc = items[0]["cc"]
        self.assertEqual((cc["type"], cc["scope"]), ("ci", "workflow"))
        self.assertEqual(cc["desc"], "timeout-minutes 25 -> 45")
        self.assertIsNone(changelog.level(items))  # a mapped ci change asks for no release


def git_repo(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout


class MergeTagRelease(unittest.TestCase):
    """A GitHub merge commit can carry the version tag; the next release must not reuse it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        git_repo(self.root, "init", "-b", "main")
        git_repo(self.root, "config", "user.name", "test")
        git_repo(self.root, "config", "user.email", "test@example.com")
        (self.root / "README").write_text("one\n", encoding="utf-8")
        git_repo(self.root, "add", "README")
        git_repo(self.root, "commit", "-m", "feat: the map")
        git_repo(self.root, "checkout", "-b", "side")
        (self.root / "README").write_text("two\n", encoding="utf-8")
        git_repo(self.root, "commit", "-am", "feat(site): live data")
        git_repo(self.root, "checkout", "main")
        git_repo(self.root, "merge", "--no-ff", "side", "-m", "Merge pull request #1")
        git_repo(self.root, "tag", "-a", "v0.1.0", "-m", "v0.1.0")
        (self.root / "README").write_text("three\n", encoding="utf-8")
        git_repo(self.root, "commit", "-am", "feat(site): footer")
        self.root_patch = mock.patch.object(changelog, "ROOT", self.root)
        self.root_patch.start()

    def tearDown(self):
        self.root_patch.stop()
        self.tmp.cleanup()

    def test_a_tag_on_a_merge_commit_is_the_last_release(self):
        rels = changelog.releases()
        versions = [r["version"] for r in rels]
        self.assertIn("0.1.0", versions)
        self.assertEqual(changelog.next_version(), "0.2.0")

    def test_release_skips_a_tag_that_points_at_another_commit(self):
        git_repo(self.root, "tag", "-a", "v0.2.0", "-m", "v0.2.0", "HEAD~1")
        with mock.patch.object(changelog, "next_version", return_value="0.2.0"):
            self.assertEqual(changelog.release(), 0)
        pointed = git_repo(self.root, "rev-parse", "v0.2.0^{}").strip()
        head = git_repo(self.root, "rev-parse", "HEAD").strip()
        self.assertNotEqual(pointed, head)
        self.assertEqual(changelog.next_version(), "0.3.0")

    def test_release_is_quiet_when_the_tag_already_points_at_head(self):
        self.assertEqual(changelog.release(), 0)
        with mock.patch.object(changelog, "next_version", return_value="0.2.0"):
            self.assertEqual(changelog.release(), 0)
        self.assertEqual(git_repo(self.root, "describe", "--tags", "--exact-match").strip(), "v0.2.0")


if __name__ == "__main__":
    unittest.main()
