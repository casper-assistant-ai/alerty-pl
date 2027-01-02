"""The D1 loader refuses a dump whose estimated writes exceed the budget."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import d1_load


class WriteBudget(unittest.TestCase):
    def test_loader_estimate_stays_under_the_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "alerty.sqlite"
            rc = d1_load.main(["--sqlite", str(db_path)])
            self.assertEqual(rc, 0)
            db = sqlite3.connect(db_path)
            n = d1_load.estimate_writes(db)
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'",
            )}
            points = db.execute("SELECT count(*) FROM points").fetchone()[0]
            db.close()
            self.assertLessEqual(n, d1_load.WRITE_BUDGET)
            self.assertEqual(points, 0)
            self.assertIn("alerts", tables)

    def test_budget_refuses_a_large_estimate(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE alerts (id TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO alerts VALUES (?)", [(str(i),) for i in range(6000)])
        with self.assertRaises(SystemExit):
            d1_load.refuse_over_budget(db)


if __name__ == "__main__":
    unittest.main()
