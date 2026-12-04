import json
import unittest
from unittest.mock import MagicMock, patch

from app.search.entity_intent import mentioned_entity_types
from app.search.schemas import FieldReference, ResultTablePlan, SearchPlan
from app.search.service import run_search


class TestEntityIntent(unittest.TestCase):
    def test_detects_explicit_record_types(self):
        self.assertEqual(
            mentioned_entity_types("Ahmed Ali ka advocate record dikhao"),
            {"advocate"},
        )
        self.assertEqual(
            mentioned_entity_types("Ahmed Ali ke consumer aur case records"),
            {"consumer", "case"},
        )

    def test_person_name_search_is_clarified_even_if_qwen_guesses_advocate(self):
        guessed_plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Ahmed Ali",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                    ],
                ),
            ],
            explanation="Showing records for Ahmed Ali.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": guessed_plan.model_dump(),
            "clarification_question": None,
        })

        with (
            patch("app.search.service.ask_ollama", return_value=response),
            patch("app.search.service.get_data_access") as session_local,
        ):
            outcome = run_search("ahemd ali k records dekhao")

        self.assertEqual(outcome.action, "clarify")
        self.assertIsNone(outcome.plan)
        self.assertEqual(outcome.results, [])
        self.assertIn("advocate", outcome.clarification_question)
        self.assertIn("consumer", outcome.clarification_question)
        self.assertIn("case", outcome.clarification_question)
        session_local.assert_not_called()

    def test_explicit_advocate_request_can_execute(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Ahmed Ali Advocates",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                    ],
                ),
            ],
            explanation="Showing advocate records for Ahmed Ali.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch("app.search.service.ask_ollama", return_value=response),
            patch("app.search.service.get_data_access", return_value=fake_db),
            patch("app.search.service.execute_search_plan", return_value=[]) as execute,
        ):
            outcome = run_search("Ahmed Ali ka advocate record dikhao")

        self.assertEqual(outcome.action, "search")
        execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
