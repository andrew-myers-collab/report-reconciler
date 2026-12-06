import unittest
from decimal import Decimal

from recon.config import ColumnCfg
from recon.normalize import (norm_key, norm_text, number_equal, parse_date, parse_number,
                             typed, values_equal)

D = Decimal


class NormalizeTest(unittest.TestCase):
    def test_abs_tol_edge(self):
        self.assertTrue(number_equal(D("10.01"), D("10.00"), D("0.01"))[0])
        self.assertFalse(number_equal(D("10.02"), D("10.00"), D("0.01"))[0])

    def test_rel_tol(self):
        self.assertTrue(number_equal(D("1000"), D("1010"), D(0), D("0.01"))[0])
        self.assertFalse(number_equal(D("1000"), D("1011"), D(0), D("0.01"))[0])

    def test_null_both_equal(self):
        self.assertEqual(number_equal(None, None), (True, None))

    def test_null_one_side_differs(self):
        self.assertFalse(number_equal(D(1), None)[0])
        self.assertFalse(number_equal(None, D(1))[0])

    def test_blank_number_is_null(self):
        self.assertIsNone(parse_number(""))
        self.assertIsNone(parse_number("  "))
        self.assertIsNone(parse_number(None))

    def test_text_trim(self):
        self.assertEqual(norm_text("  Ab "), "Ab")
        self.assertEqual(norm_text("  Ab ", trim=False), "  Ab ")
        self.assertIsNone(norm_text("   "))

    def test_text_casefold(self):
        self.assertEqual(norm_text("AbC", casefold=True), "abc")
        self.assertEqual(norm_text("AbC"), "AbC")

    def test_date_compare(self):
        col = ColumnCfg("date")
        a, b = typed("2026-11-20", "date"), typed("2026-11-21", "date")
        self.assertTrue(values_equal(a, a, col)[0])
        self.assertFalse(values_equal(a, b, col)[0])

    def test_date_rejects_other_formats(self):
        for bad in ("20261120", "2026-13-01", "11/20/2026"):
            with self.assertRaises(ValueError):
                parse_date(bad)

    def test_decimal_sum_exact(self):
        self.assertEqual(parse_number("0.1") + parse_number("0.2"), D("0.3"))
        self.assertNotEqual(0.1 + 0.2, 0.3)  # float would fail here

    def test_thousands_separator_refused(self):
        with self.assertRaises(ValueError):
            parse_number("1,234.50")

    def test_garbage_number_refused(self):
        for bad in ("5.0x", "1e5", "abc", "--1"):
            with self.assertRaises(ValueError):
                parse_number(bad)

    def test_key_trim(self):
        self.assertEqual(norm_key("  K1 "), "K1")
        self.assertEqual(norm_key("Ab", casefold=True), "ab")
        self.assertIsNone(norm_key(" "))


if __name__ == "__main__":
    unittest.main()
