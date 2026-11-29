"""The Learned rules block of AGENTS.md, as a test.

The agent-coach may edit only the part of AGENTS.md between the two markers, keeps it under
20 rules, and each rule names its evidence (a run, PR or issue number) with no URL in it
(.github/workflows/agent-coach.md, steps 3 and 4; the block was opened by PR #28). Those bounds
were a rule for one agent; this file makes them hold for every run that touches the file.
"""

import re
import unittest
from pathlib import Path

AGENTS = Path(__file__).resolve().parent.parent / "AGENTS.md"
START = "<!-- learned:start -->"
END = "<!-- learned:end -->"
MAX_RULES = 20
# a bracket that holds a PR or issue number, or a run id (8 digits or more)
EVIDENCE = re.compile(r"\[[^\[\]]*?(?:#\d+|\b\d{8,})[^\[\]]*\]")
URL = re.compile(r"https?://")


def learned_block(text: str) -> str:
    """The lines between the two markers; fails when a marker is missing or they are swapped."""
    if text.count(START) != 1 or text.count(END) != 1:
        raise AssertionError(f"{AGENTS.name} needs exactly one {START} and one {END}")
    before, rest = text.split(START)
    if END not in rest:
        raise AssertionError(f"{END} comes before {START} in {AGENTS.name}")
    block, _ = rest.split(END)
    if "## Reliability rules" in block:
        raise AssertionError("the Learned rules block reaches into the Reliability rules")
    return block


def rules_of(block: str) -> list[str]:
    """One string per rule: a bullet at column 0 and its indented continuation lines."""
    rules: list[str] = []
    for line in block.splitlines():
        if line.startswith("- "):
            rules.append(line)
        elif rules and line[:1].isspace():
            rules[-1] += " " + line.strip()
    return rules


class LearnedRules(unittest.TestCase):
    def setUp(self) -> None:
        self.block = learned_block(AGENTS.read_text(encoding="utf-8"))
        self.rules = rules_of(self.block)

    def test_the_block_has_rules(self) -> None:
        self.assertTrue(self.rules, "the Learned rules block is empty")

    def test_at_most_twenty_rules(self) -> None:
        self.assertLessEqual(len(self.rules), MAX_RULES, [r[:60] for r in self.rules])

    def test_every_rule_names_its_evidence(self) -> None:
        for rule in self.rules:
            with self.subTest(rule=rule[:60]):
                self.assertRegex(rule, EVIDENCE, "no [PR #n], [issue #n] or [run id] in the rule")

    def test_no_url_in_the_block(self) -> None:
        self.assertIsNone(URL.search(self.block), "a rule may not add a URL")


class LearnedBlockParsing(unittest.TestCase):
    def test_markers_once_and_in_order(self) -> None:
        with self.assertRaises(AssertionError):
            learned_block("no markers")
        with self.assertRaises(AssertionError):
            learned_block(f"{START}\n{START}\n{END}")
        with self.assertRaises(AssertionError):
            learned_block(f"{END}\n{START}")
        with self.assertRaises(AssertionError):
            learned_block(f"{START}\n## Reliability rules\n{END}")
        self.assertEqual(learned_block(f"a\n{START}\n- x [PR #1]\n{END}\nb"), "\n- x [PR #1]\n")

    def test_rules_join_their_continuation_lines(self) -> None:
        rules = rules_of("\n- one [PR #1]\n  goes on\n- two [issue #2]\n\n  more\n")
        self.assertEqual(rules, ["- one [PR #1] goes on", "- two [issue #2] more"])
        self.assertEqual(rules_of(""), [])
        self.assertEqual(rules_of("just text\n  indented\n"), [])


if __name__ == "__main__":
    unittest.main()
