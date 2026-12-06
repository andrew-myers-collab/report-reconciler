import tempfile
import unittest
from pathlib import Path

from recon.config import ReconError

from .helpers import BASE, HEADER, recon

EXTRA = ["C", "1", "1", "5.00"]


def edit(rows, i, col, value):
    out = [list(r) for r in rows]
    out[i][col] = value
    return out


class ChecksTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def counts(self, **kw):
        _, res = recon(self.d, **kw)
        return {k: v for k, v in res.counts.items() if v}, res

    def test_clean_is_reconciled(self):
        counts, res = self.counts()
        self.assertEqual(counts, {})
        self.assertEqual(res.status, "RECONCILED")
        self.assertEqual(res.matched, 3)

    def test_rec001_row_counts(self):
        counts, _ = self.counts(right=BASE + [EXTRA])
        self.assertEqual(counts["REC001"], 1)

    def test_rec002_left_only(self):
        counts, res = self.counts(right=BASE[:2])
        self.assertEqual(counts["REC002"], 1)
        self.assertEqual(res.examples["REC002"], ["B|1"])

    def test_rec003_right_only(self):
        counts, res = self.counts(right=BASE + [EXTRA])
        self.assertEqual(counts["REC003"], 1)
        self.assertEqual(res.examples["REC003"], ["C|1"])

    def test_rec004_duplicate_key(self):
        counts, res = self.counts(right=BASE + [BASE[0]])
        self.assertEqual(counts["REC004"], 1)
        self.assertEqual(res.matched, 2)  # the duplicate key is left out

    def test_rec005_blank_key(self):
        counts, _ = self.counts(right=BASE + [["", "1", "1", "1.00"]])
        self.assertEqual(counts["REC005"], 1)

    def test_rec006_value_difference(self):
        counts, res = self.counts(right=edit(BASE, 0, 3, "11.00"))
        self.assertEqual(counts["REC006"], 1)
        self.assertIn(("REC006", "A|1", "amount", "10.00", "11.00", "-1.00"), res.diffs)

    def test_rec007_total_difference(self):
        counts, res = self.counts(right=edit(BASE, 2, 3, "31.00"))
        self.assertEqual(counts["REC007"], 1)
        self.assertEqual(counts["REC006"], 1)
        self.assertNotIn("REC010", counts)

    def test_rec008_unparsable(self):
        counts, res = self.counts(right=edit(BASE, 1, 2, "5x"))
        self.assertEqual(counts["REC008"], 1)
        self.assertIn("right row 2 qty", res.examples["REC008"][0])
        self.assertNotIn("REC006", counts)  # no second finding for the same value

    def test_rec009_missing_column(self):
        left = [r + ["2026-11-20"] for r in BASE]
        counts, _ = self.counts(left=left, lheader=HEADER + ["ship_date"],
                                map={"qty": "qty", "amount": "amount", "ship_date": "ship_date"})
        self.assertEqual(counts, {"REC009": 1})

    def test_rec010_offsetting(self):
        right = edit(edit(BASE, 0, 3, "11.00"), 1, 3, "19.00")
        counts, res = self.counts(right=right)
        self.assertEqual(counts["REC006"], 2)
        self.assertEqual(counts["REC010"], 1)
        self.assertNotIn("REC007", counts)
        self.assertEqual(res.status, "NOT RECONCILED")

    def test_rec010_alone_keeps_info_out_of_status(self):
        # info severity never decides the status
        from recon.compare import SEVERITY
        self.assertEqual(SEVERITY["REC010"], "info")
        self.assertEqual(SEVERITY["REC009"], "warning")

    def test_rec090_missing_key_column(self):
        with self.assertRaises(ReconError) as cm:
            recon(self.d, rheader=["order_id", "qty", "amount", "x"],
                  right=[[r[0], r[2], r[3], ""] for r in BASE])
        self.assertEqual(cm.exception.code, "REC090")


if __name__ == "__main__":
    unittest.main()
