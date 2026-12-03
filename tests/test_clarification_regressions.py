import json
import unittest
from unittest.mock import MagicMock, patch

from app.search.schemas import FieldReference, ResultTablePlan, SearchPlan
from app.search.service import (
    _clarification_in_query_language,
    _query_language,
    run_search,
)


class TestClarificationLanguage(unittest.TestCase):
    def test_english_request_does_not_receive_roman_urdu_clarification(self):
        query = "show me records for Ahmed Ali"
        roman_urdu_candidate = (
            "Aap Ahmed Ali ke hawale se kis record ki baat kar rahe hain? "
            "Kya Ahmed Ali advocate hain, consumer hain, ya case se related hain?"
        )

        question = _clarification_in_query_language(
            query,
            roman_urdu_candidate,
        )

        self.assertEqual(_query_language(query), "english")
        self.assertIn("Ahmed Ali", question)
        self.assertIn("Are you asking", question)
        self.assertNotIn("Aap", question)

    def test_roman_urdu_request_is_detected(self):
        self.assertEqual(
            _query_language("Ahmed Ali k records dekhao"),
            "roman_urdu",
        )

    def test_urdu_script_request_is_detected(self):
        self.assertEqual(
            _query_language("احمد علی کا ریکارڈ دکھائیں"),
            "urdu",
        )


class TestClarifiedEntitySelection(unittest.TestCase):
    def test_single_entity_set_is_normalized_before_prompt_creation(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Ahmed Ali Advocates",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                        FieldReference(
                            entity="advocate",
                            field="enrollment_number",
                        ),
                    ],
                    filters=[
                        {
                            "entity": "advocate",
                            "field": "name",
                            "operator": "equals",
                            "value": "Ahmed Ali",
                        }
                    ],
                    any_of=[],
                    sort_by=[],
                    limit=100,
                )
            ],
            explanation="Showing Ahmed Ali advocate records.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()

        with (
            patch("app.search.service.ask_ollama", return_value=response),
            patch(
                "app.search.service.SessionLocal",
                return_value=fake_db,
            ),
            patch(
                "app.search.service.execute_search_plan",
                return_value=[],
            ) as execute,
        ):
            execution = run_search(
                "show me records for Ahmed Ali",
                clarified_entity={"advocate"},
            )

        self.assertEqual(execution.action, "search")
        self.assertEqual(execution.plan.result_tables[0].base_entity, "advocate")
        execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
