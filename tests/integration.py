"""Run only against a newly created disposable PostGIS database."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database
import sync
import health
import check_pipeline


def event(key, ms=2000, lon=35, mag=4.1):
    return dict(id=key, properties=dict(time=1000, updated=ms, mag=mag,
                type="earthquake", place="fixture", tsunami=0),
                geometry=dict(coordinates=[lon, 28, 7]))


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("EQ_DISPOSABLE") != "yes":
            raise RuntimeError("Use the disposable test runner")
        cls.db = database.get_connection()
        cls.addClassCleanup(cls.db.close)
        cls.db.autocommit = True
        if cls.db.execute("SELECT current_database(),to_regnamespace('core')").fetchone() != ("mmd_earthquake", None):
            raise RuntimeError("Expected an empty test database")
        for file in ("01_schema.sql", "02_spatial.sql"):
            cls.db.execute((ROOT / "sql" / file).read_text())

    def load(self, rows):
        with self.db.transaction():
            sync.merge(self.db, rows)
            self.db.execute("CALL quality.validate_events()")

    def test_probe(self):
        check_pipeline.run()

    def test_spatial_radius(self):
        self.load([event("near"), event("far", lon=-100)])
        rows = self.db.execute("""SELECT event_id, distance_km FROM analytics.nearby_events(35,28,1)
                                  WHERE event_id IN ('near','far')""").fetchall()
        self.assertEqual(rows, [("near", 0.0)])

    def test_exception_lifecycle(self):
        self.load([event("early", 500), event("warn", mag=None)])
        sql = "SELECT event_id FROM analytics.vw_trusted_events WHERE event_id IN ('early','warn') ORDER BY 1"
        self.assertEqual(self.db.execute(sql).fetchall(), [("warn",)])
        self.load([event("early", 3000), event("warn", 3000)])
        self.assertEqual(self.db.execute(sql).fetchall(), [("early",), ("warn",)])
        self.assertEqual(self.db.execute("""SELECT count(*) FROM quality.event_exceptions
            WHERE event_id IN ('early','warn') AND resolved_at IS NOT NULL""").fetchone(), (2,))

    def test_sync_and_recovery(self):
        with patch.object(sync, "fetch", return_value=[event("cursor")]):
            sync.main()
            sync.main()
        self.assertEqual(self.db.execute("SELECT count(*) FROM raw.earthquake_events WHERE event_id='cursor'").fetchone(), (1,))
        cursor = "SELECT cursor_at FROM audit.usgs_sync WHERE id=1"
        before = self.db.execute(cursor).fetchone()
        with patch.object(sync, "fetch", return_value=[event("invalid", lon=200)]):
            with self.assertRaises(psycopg.errors.CheckViolation):
                sync.main()
        self.assertEqual(before, self.db.execute(cursor).fetchone())
        self.assertIsNone(self.db.execute("SELECT 1 FROM raw.earthquake_events WHERE event_id='invalid'").fetchone())
        self.assertTrue(health.check(self.db)["healthy"])
        self.db.execute("UPDATE audit.usgs_sync SET cursor_at=now()-interval '37 hours'")
        self.assertFalse(health.check(self.db)["healthy"])
        with patch.object(sync, "fetch", return_value=[]):
            sync.main()
        self.assertTrue(health.check(self.db)["healthy"])

    def test_concurrent_loader_blocked(self):
        with self.db.transaction():
            self.db.execute("SELECT pg_advisory_xact_lock(710315)")
            with self.assertRaisesRegex(RuntimeError, "Another sync"):
                sync.main()


if __name__ == "__main__":
    unittest.main(verbosity=2)
