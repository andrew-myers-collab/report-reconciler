import json
import tempfile
import unittest
from pathlib import Path

from .helpers import BASE, cli_run, run_args, setup


class SignoffTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def make(self, right=BASE):
        self.cfg = setup(self.d, right=right)
        self.out = self.d / "out"
        code, _, _ = cli_run(*run_args(self.cfg, self.out))
        self.sj = self.out / "summary.json"
        return code

    def sign(self, reviewer="Rev", meaning="approved", *extra):
        return cli_run("signoff", self.sj, "--reviewer", reviewer, "--date", "2026-12-02",
                       "--meaning", meaning, *extra)

    def load(self):
        return json.loads(self.sj.read_text("utf-8"))

    def test_signoff_appends_with_chain(self):
        self.assertEqual(self.make(), 0)
        self.assertEqual(self.sign("Rev One")[0], 0)
        self.assertEqual(self.sign("Rev Two", "rejected")[0], 0)  # rejected is recorded
        s = self.load()
        a, b = s["signoffs"]
        self.assertEqual(a["prev_sha256"], s["content_sha256"])
        self.assertEqual(b["prev_sha256"], a["sha256"])
        self.assertEqual(b["meaning"], "rejected")
        self.assertIn("Rev Two", (self.out / "summary.md").read_text("utf-8"))

    def test_reviewer_equal_to_preparer_exits_2(self):
        self.make()
        code, _, err = self.sign("  prep ")
        self.assertEqual(code, 2)
        self.assertIn("differ", err)
        self.assertEqual(self.load()["signoffs"], [])

    def test_not_reconciled_approval_needs_comment(self):
        self.assertEqual(self.make(right=BASE[:2]), 1)
        self.assertEqual(self.sign()[0], 2)
        self.assertEqual(self.sign("Rev", "approved", "--comment", "  ")[0], 2)
        self.assertEqual(self.sign("Rev", "approved", "--comment", "Known cutover gap")[0], 0)
        self.assertEqual(self.load()["signoffs"][0]["comment"], "Known cutover gap")

    def test_signoff_refuses_edited_summary(self):
        self.make()
        self.sj.write_text(self.sj.read_text("utf-8").replace('"Prep"', '"Other"'), encoding="utf-8")
        self.assertEqual(self.sign()[0], 2)

    def test_verify_passes(self):
        self.make()
        self.sign()
        code, out, _ = cli_run("verify", self.sj, "--config", self.cfg)
        self.assertEqual(code, 0)
        self.assertIn("verify OK", out)

    def test_verify_fails_after_one_character_edit(self):
        self.make()
        self.sign()
        text = self.sj.read_text("utf-8")
        self.sj.write_text(text.replace("Prep", "Prop", 1), encoding="utf-8")
        code, out, _ = cli_run("verify", self.sj)
        self.assertEqual(code, 1)
        self.assertIn("content_sha256", out)

    def test_verify_fails_after_signoff_edit(self):
        self.make()
        self.sign("Rev", "approved", "--comment", "ok")
        self.sj.write_text(self.sj.read_text("utf-8").replace('"ok"', '"oK"'), encoding="utf-8")
        code, out, _ = cli_run("verify", self.sj)
        self.assertEqual(code, 1)
        self.assertIn("signoff 1", out)

    def test_verify_detects_changed_input_file(self):
        self.make()
        self.sign()
        with open(self.d / "l.csv", "a", encoding="utf-8") as fh:
            fh.write("Z,9,1,1.00\n")
        code, out, _ = cli_run("verify", self.sj, "--config", self.cfg)
        self.assertEqual(code, 1)
        self.assertIn("FAIL left input file hash", out)

    def test_verify_bad_file_exits_2(self):
        bad = self.d / "bad.json"
        bad.write_text("not json", encoding="utf-8")
        self.assertEqual(cli_run("verify", bad)[0], 2)
        self.assertEqual(cli_run("verify", self.d / "missing.json")[0], 2)


if __name__ == "__main__":
    unittest.main()
