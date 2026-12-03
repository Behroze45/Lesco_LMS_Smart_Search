import unittest

from app.main import format_cell_value


class TestCellFormatting(unittest.TestCase):
    def test_none_is_displayed_as_em_dash(self):
        self.assertEqual(format_cell_value(None), "—")

    def test_empty_string_is_displayed_as_em_dash(self):
        self.assertEqual(format_cell_value(""), "—")

    def test_whitespace_only_string_is_displayed_as_em_dash(self):
        self.assertEqual(format_cell_value("   "), "—")

    def test_existing_value_is_preserved(self):
        self.assertEqual(format_cell_value("ADV-005"), "ADV-005")

    def test_numeric_zero_is_not_treated_as_missing(self):
        self.assertEqual(format_cell_value(0), "0")


if __name__ == "__main__":
    unittest.main()
