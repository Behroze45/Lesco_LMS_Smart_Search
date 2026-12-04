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
        fake_db.execute_search.return_value = []

        with (
            patch("app.search.service.ask_ollama", return_value=response),
            patch(
                "app.search.service.get_data_access",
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


class TestClarifiedEntityEnforcement(unittest.TestCase):
    def make_plan(self, entity):
        field = {
            "advocate": "name",
            "consumer": "consumer_name",
            "case": "case_number",
        }[entity]
        return SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title=f"{entity.title()} records",
                    base_entity=entity,
                    columns=[FieldReference(entity=entity, field=field)],
                    filters=[],
                    any_of=[],
                    sort_by=[],
                    limit=100,
                )
            ],
            explanation=f"Showing {entity} records.",
        )

    def test_model_cannot_switch_entity_after_user_selected_advocate(self):
        response = json.dumps({
            "action": "search",
            "search_plan": self.make_plan("consumer").model_dump(),
            "clarification_question": None,
        })
        with (
            patch("app.search.service.ask_ollama", return_value=response),
            patch("app.search.service.get_data_access") as session_local,
            self.assertRaisesRegex(ValueError, "did not follow your selected"),
        ):
            run_search(
                "show me records for Ahmed Ali",
                clarified_entity="advocate",
            )
        session_local.assert_not_called()

    def test_model_cannot_add_an_unselected_entity_table(self):
        advocate_plan = self.make_plan("advocate")
        consumer_plan = self.make_plan("consumer")
        advocate_plan.result_tables.extend(consumer_plan.result_tables)
        response = json.dumps({
            "action": "search",
            "search_plan": advocate_plan.model_dump(),
            "clarification_question": None,
        })
        with (
            patch("app.search.service.ask_ollama", return_value=response),
            patch("app.search.service.get_data_access") as session_local,
            self.assertRaisesRegex(ValueError, "did not follow your selected"),
        ):
            run_search(
                "show me records for Ahmed Ali",
                clarified_entity="advocate",
            )
        session_local.assert_not_called()


if __name__ == "__main__":
    unittest.main()
