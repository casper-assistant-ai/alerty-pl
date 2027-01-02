"""Backfill seeding must not print subscriber addresses."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SeedSent(unittest.TestCase):
    def test_sql_selects_subscribers_inside_d1_and_logs_counts_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            alerts = Path(tmp) / "alerts.json"
            archive = Path(tmp) / "archive.json"
            sql = Path(tmp) / "sent.sql"
            alerts.write_text(json.dumps({"alerts": [{"id": "a1"}, {"id": "a2"}]}), encoding="utf-8")
            archive.write_text(json.dumps({"alerts": [{"id": "a2"}, {"id": "a3"}]}), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-I", str(ROOT / "scripts" / "seed_sent.py"),
                 "--alerts", str(alerts), "--archive", str(archive), "--subscribers", "4", "--sql", str(sql)],
                check=True, capture_output=True, text=True,
            )
            text = sql.read_text(encoding="utf-8")
            self.assertIn("INSERT OR IGNORE INTO sent", text)
            self.assertIn("WHERE s.confirmed=1", text)
            self.assertNotIn("@", text)
            self.assertEqual(run.stdout.strip(), "seed alerts 3 subscribers 4 kinds 4 batches 1")
            self.assertIn("INSERT OR IGNORE INTO sent", text)
            self.assertLessEqual(text.count("INSERT OR IGNORE"), 1)


if __name__ == "__main__":
    unittest.main()
