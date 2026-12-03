import unittest

from app.main import parse_entity_selection


class TestEntitySelection(unittest.TestCase):
    def test_single_entity_reply(self):
        self.assertEqual(parse_entity_selection("advocate"), {"advocate"})

    def test_all_three_reply(self):
        self.assertEqual(
            parse_entity_selection("all three"),
            {"advocate", "consumer", "case"},
        )


    def test_natural_language_all_three_reply(self):
        self.assertEqual(
            parse_entity_selection("I want all three"),
            {"advocate", "consumer", "case"},
        )

    def test_comma_separated_entities(self):
        self.assertEqual(
            parse_entity_selection("advocate, consumer, case"),
            {"advocate", "consumer", "case"},
        )

    def test_natural_language_multiple_entities(self):
        self.assertEqual(
            parse_entity_selection("I want advocates and consumers"),
            {"advocate", "consumer"},
        )

    def test_unrelated_reply_is_not_accepted(self):
        self.assertIsNone(parse_entity_selection("show me everything"))


if __name__ == "__main__":
    unittest.main()
