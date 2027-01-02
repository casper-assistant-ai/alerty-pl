"""Subscriber import SQL must be acceptable to D1."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ImportSubs(unittest.TestCase):
    def test_sql_has_no_transaction_statements_and_logs_only_a_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "alerty.db"
            sql = Path(tmp) / "subs.sql"
            con = sqlite3.connect(db)
            con.execute(
                "CREATE TABLE subs (channel, address, data, prefs, token, confirmed, created)"
            )
            con.execute(
                "INSERT INTO subs VALUES ('email','a@example.com',NULL,'{}','tok',1,'2026-01-01')"
            )
            con.commit()
            con.close()
            import subprocess
            import sys
            run = subprocess.run(
                [sys.executable, "-I", str(ROOT / "scripts" / "import_subs.py"),
                 "--db", str(db), "--sql", str(sql)],
                check=True, capture_output=True, text=True,
            )
            text = sql.read_text(encoding="utf-8")
            self.assertNotIn("BEGIN", text)
            self.assertNotIn("COMMIT", text)
            self.assertIn("INSERT OR REPLACE INTO subs", text)
            self.assertEqual(run.stdout.strip(), f"wrote {sql} (1 subscribers)")
            self.assertNotIn("a@example.com", run.stdout)


if __name__ == "__main__":
    unittest.main()
