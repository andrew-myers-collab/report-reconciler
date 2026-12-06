import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from recon.summary import canonical, content_hash

from .helpers import SAMPLES, cli_run, recon, run_args, setup


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def run_fixture(self, out="out", extra=(), **kw):
        cfg = setup(self.d, **kw)
        code, stdout, _ = cli_run(*run_args(cfg, self.d / out), *extra)
        return code, json.loads((self.d / out / "summary.json").read_text("utf-8"))

    def test_canonical_json_stable(self):
        a = {"b": 1, "a": [1, {"y": "é", "x": 2}]}
        b = {"a": [1, {"x": 2, "y": "é"}], "b": 1}
        self.assertEqual(canonical(a), canonical(b))
        self.assertEqual(canonical(a), '{"a":[1,{"x":2,"y":"é"}],"b":1}'.encode("utf-8"))

    def test_content_hash_changes_with_one_count(self):
        _, s = self.run_fixture()
        before = content_hash(s)
        self.assertEqual(before, s["content_sha256"])
        s["checks"][0]["count"] += 1
        self.assertNotEqual(content_hash(s), before)

    def test_signoffs_do_not_change_content_hash(self):
        _, s = self.run_fixture()
        s["signoffs"].append({"x": 1})
        self.assertEqual(content_hash(s), s["content_sha256"])

    def test_input_hashes_match_hashlib(self):
        _, s = self.run_fixture()
        for side, name in (("left", "l.csv"), ("right", "r.csv")):
            self.assertEqual(s["inputs"][side]["sha256"],
                             hashlib.sha256((self.d / name).read_bytes()).hexdigest())
        self.assertEqual(s["config_sha256"],
                         hashlib.sha256((self.d / "config.json").read_bytes()).hexdigest())

    def test_sqlite_input_has_query_hash(self):
        code, _, _ = cli_run(*run_args(SAMPLES / "clean_config.json", self.d / "o"))
        s = json.loads((self.d / "o" / "summary.json").read_text("utf-8"))
        q = json.loads((SAMPLES / "clean_config.json").read_text("utf-8"))["right"]["query"]
        self.assertEqual(s["inputs"]["right"]["query_sha256"], hashlib.sha256(q.encode()).hexdigest())
        self.assertEqual(s["inputs"]["right"]["sha256"],
                         hashlib.sha256((SAMPLES / "new_clean.db").read_bytes()).hexdigest())

    def test_max_diffs_limit_keeps_full_counts(self):
        code, s = self.run_fixture(right=[["A", str(i), "1", "1.00"] for i in range(10)],
                                   extra=["--max-diffs", "3"])
        with open(self.d / "out" / "differences.csv", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["check_id", "key", "column", "left", "right", "diff"])
        self.assertEqual(len(rows) - 1, 3)
        counts = {c["id"]: c["count"] for c in s["checks"]}
        self.assertEqual(counts["REC003"], 8)  # keys A|0 and A|3 to A|9 are new
        self.assertEqual(counts["REC002"], 1)
        self.assertGreater(sum(c["count"] for c in s["checks"]), 3)

    def test_markdown_has_totals_table(self):
        self.run_fixture()
        md = (self.d / "out" / "summary.md").read_text("utf-8")
        self.assertIn("| column | left | right | diff | tol | ok |", md)
        self.assertIn("| amount | 60.00 | 60.00 | 0.00 | 0.05 | yes |", md)
        self.assertIn("RECONCILED", md)

    def test_decimals_are_strings(self):
        _, s = self.run_fixture()
        for t in s["totals"]:
            self.assertIsInstance(t["left"], str)
            self.assertIsInstance(t["tol"], str)


if __name__ == "__main__":
    unittest.main()
