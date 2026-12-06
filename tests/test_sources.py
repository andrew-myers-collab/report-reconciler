import sqlite3
import tempfile
import unittest
from pathlib import Path

from recon.config import ReconError
from recon.sources import check_query, load_csv, load_sqlite, open_readonly, strip_comments

from .helpers import make_db, write_csv


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_csv_with_bom(self):
        write_csv(self.d / "a.csv", ["id", "v"], [["1", "x"]], bom=True)
        cols, rows = load_csv(self.d / "a.csv", ",", "utf-8-sig")
        self.assertEqual(cols, ["id", "v"])
        self.assertEqual(rows, [{"id": "1", "v": "x"}])

    def test_csv_delimiter(self):
        write_csv(self.d / "a.csv", ["id", "v"], [["1", "x"]], delim=";")
        cols, rows = load_csv(self.d / "a.csv", ";", "utf-8")
        self.assertEqual(rows[0]["v"], "x")

    def test_csv_missing_file(self):
        with self.assertRaises(ReconError) as cm:
            load_csv(self.d / "none.csv", ",", "utf-8")
        self.assertEqual(cm.exception.code, "REC090")

    def test_sqlite_read_as_text(self):
        make_db(self.d / "a.db", ["id", "n"], [(1, 2.5), (2, None)])
        cols, rows = load_sqlite(self.d / "a.db", "SELECT id, n FROM t;")
        self.assertEqual(cols, ["id", "n"])
        self.assertEqual(rows, [{"id": "1", "n": "2.5"}, {"id": "2", "n": None}])

    def test_readonly_refuses_insert(self):
        make_db(self.d / "a.db", ["id"], [(1,)])
        conn = open_readonly(self.d / "a.db")
        with self.assertRaises(sqlite3.OperationalError):
            conn.execute("INSERT INTO t VALUES (2)")
        conn.close()

    def test_guard_accepts_with(self):
        q = check_query("  with x as (select 1 as a) select a from x ; ")
        self.assertTrue(q.lower().startswith("with"))
        self.assertNotIn(";", q)

    def test_guard_refuses_delete(self):
        with self.assertRaises(ReconError) as cm:
            check_query("DELETE FROM t")
        self.assertEqual(cm.exception.code, "REC090")

    def test_guard_refuses_two_statements(self):
        with self.assertRaises(ReconError):
            check_query("SELECT 1; SELECT 2")

    def test_guard_refuses_pragma(self):
        with self.assertRaises(ReconError):
            check_query("PRAGMA table_info(t)")

    def test_comment_stripping(self):
        sql = "-- note\nSELECT 'a--b' /* x; y */ FROM t -- end"
        self.assertEqual(strip_comments(sql).split(), ["SELECT", "'a--b'", "FROM", "t"])
        self.assertEqual(check_query("/* c */ SELECT 1 -- ; DELETE"), "SELECT 1")

    def test_writing_cte_is_blocked(self):
        make_db(self.d / "a.db", ["id"], [(1,)])
        with self.assertRaises(ReconError):
            load_sqlite(self.d / "a.db", "WITH x AS (SELECT 1) DELETE FROM t")

    def test_not_a_database(self):
        (self.d / "a.db").write_text("this is not a database " * 50)
        with self.assertRaises(ReconError) as cm:
            load_sqlite(self.d / "a.db", "SELECT 1 FROM t")
        self.assertEqual(cm.exception.code, "REC090")


if __name__ == "__main__":
    unittest.main()
