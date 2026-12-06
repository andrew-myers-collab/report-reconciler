import json
import tempfile
import unittest
from pathlib import Path

from .helpers import BASE, SAMPLES, cli_run, run_args, setup

IDS = [f"REC{n:03d}" for n in range(1, 11)]


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def sample_counts(self, name):
        code, _, _ = cli_run(*run_args(SAMPLES / name, self.d / name))
        s = json.loads((self.d / name / "summary.json").read_text("utf-8"))
        return code, s, {c["id"]: c["count"] for c in s["checks"]}

    def test_exit_codes(self):
        cfg = setup(self.d)
        self.assertEqual(cli_run(*run_args(cfg, self.d / "a"))[0], 0)
        cfg = setup(self.d, right=BASE[:2])
        self.assertEqual(cli_run(*run_args(cfg, self.d / "b"))[0], 1)
        self.assertEqual(cli_run(*run_args(self.d / "nope.json", self.d / "c"))[0], 2)
        self.assertEqual(cli_run(*run_args(SAMPLES / "bad_query.json", self.d / "d"))[0], 2)

    def test_bad_query_refused_with_rec090(self):
        code, _, err = cli_run(*run_args(SAMPLES / "bad_query.json", self.d / "o"))
        self.assertEqual(code, 2)
        self.assertIn("REC090", err)
        self.assertFalse((self.d / "o" / "summary.json").exists())

    def test_bad_date_is_exit_2(self):
        cfg = setup(self.d)
        code, _, _ = cli_run("run", "--config", cfg, "--prepared-by", "P", "--date", "12/01/2026")
        self.assertEqual(code, 2)

    def test_sample_counts_equal_expected(self):
        expected = json.loads((SAMPLES / "expected.json").read_text("utf-8"))
        for name in ("config.json", "clean_config.json", "offset_config.json"):
            code, s, counts = self.sample_counts(name)
            self.assertEqual(counts, expected[name]["counts"], name)
            self.assertEqual(s["status"], expected[name]["status"], name)
            self.assertEqual(code, 0 if s["status"] == "RECONCILED" else 1)

    def test_offset_sample_shows_rec010(self):
        code, s, counts = self.sample_counts("offset_config.json")
        self.assertEqual(counts["REC006"], 2)
        self.assertEqual(counts["REC010"], 1)
        self.assertEqual(counts["REC007"], 0)
        amount = next(t for t in s["totals"] if t["column"] == "amount")
        self.assertTrue(amount["ok"])
        self.assertEqual(code, 1)

    def test_demo_text_output(self):
        code, out, _ = cli_run(*run_args(SAMPLES / "config.json", "demo_out"))
        lines = out.splitlines()
        self.assertEqual(lines[0], "left 500 rows (csv)  right 501 rows (sqlite)")
        self.assertTrue(any(l.startswith("REC003 error  right-only keys: 3 (first: ") for l in lines))
        self.assertIn("status NOT RECONCILED", lines)
        self.assertEqual(lines[-1], "wrote demo_out/summary.json, summary.md, differences.csv")
        self.assertEqual(code, 1)
        import shutil
        shutil.rmtree("demo_out", ignore_errors=True)

    def test_json_format(self):
        cfg = setup(self.d)
        code, out, _ = cli_run(*run_args(cfg, self.d / "j"), "--format", "json")
        self.assertEqual(json.loads(out)["status"], "RECONCILED")


if __name__ == "__main__":
    unittest.main()
