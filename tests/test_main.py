import unittest
from unittest.mock import patch

import httpx
from sqlalchemy.exc import SQLAlchemyError

from app.main import parse_entity_selection, process_query


class TestEntitySelection(unittest.TestCase):
    def test_single_entity_reply(self):
        self.assertEqual(parse_entity_selection("advocate"), {"advocate"})

    def test_all_three_reply(self):
        self.assertEqual(
            parse_entity_selection("all three"),
            {"advocate", "consumer", "case"},
        )


    def test_natural_language_all_three_reply(self):
        expected = {"advocate", "consumer", "case"}
        for answer in (
            "I want all three",
            "please show all three",
            "I want all of them",
            "show all 3",
            "teeno dikhao",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(parse_entity_selection(answer), expected)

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



class TestProcessQueryErrorHandling(unittest.TestCase):
    def test_ollama_http_errors_are_handled(self):
        with patch("app.main.run_search", side_effect=httpx.HTTPError("Ollama unavailable")):
            self.assertEqual(process_query("show advocates"), "error")

    def test_database_errors_are_handled(self):
        with patch("app.main.run_search", side_effect=SQLAlchemyError("database unavailable")):
            self.assertEqual(process_query("show advocates"), "error")

    def test_unexpected_programming_errors_are_not_silently_swallowed(self):
        with (
            patch(
                "app.main.run_search",
                side_effect=RuntimeError("unexpected bug"),
            ),
            self.assertRaisesRegex(RuntimeError, "unexpected bug"),
        ):
            process_query("show advocates")


if __name__ == "__main__":
    unittest.main()
