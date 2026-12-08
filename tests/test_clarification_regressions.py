import json
import unittest
from unittest.mock import MagicMock, patch

from app.search.schemas import FieldReference, ResultTablePlan, SearchPlan
from app.search.service import (
    _clarification_in_query_language,
    _query_language,
)
from app.search.service import (
    run_search as _run_search,
)


def run_search(*args, **kwargs):
    """Supply an isolated fake adapter unless a test provides its own."""
    kwargs.setdefault("data_access", MagicMock())
    return _run_search(*args, **kwargs)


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


class TestExplicitCivilCaseAdvocateRequests(unittest.TestCase):
    def test_roman_urdu_civil_cases_with_allocated_advocates_skip_clarification(self):
        query = (
            "mujhy saary civil cases ki detail do unky advocates k sath "
            "or un allocated advocates ki bhi details do"
        )
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch("app.search.service.ask_ollama") as ollama,
        ):
            execution = run_search(query, data_access=fake_db)

        self.assertEqual(execution.action, "search")
        self.assertEqual(len(execution.plan.result_tables), 1)
        table = execution.plan.result_tables[0]
        self.assertEqual(table.base_entity, "case")
        self.assertEqual(
            [
                (item.entity, item.field, item.operator, item.value)
                for item in table.filters
            ],
            [("case", "category", "equals", "Civil")],
        )
        self.assertEqual(table.any_of, [])
        self.assertEqual(
            {item.entity for item in table.columns},
            {"case", "advocate"},
        )
        self.assertNotIn("consumer", {item.entity for item in table.columns})
        advocate_fields = {
            item.field
            for item in table.columns
            if item.entity == "advocate"
        }
        self.assertIn("contact", advocate_fields)
        ollama.assert_not_called()
        fake_db.execute_search.assert_called_once_with(execution.plan)

    def test_urdu_civil_cases_with_lawyers_are_recognized(self):
        query = "تمام دیوانی کیسز کی تفصیل وکلاء کے ساتھ دکھائیں"
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with patch("app.search.service.ask_ollama") as ollama:
            execution = run_search(query, data_access=fake_db)

        self.assertEqual(execution.action, "search")
        self.assertEqual(execution.plan.result_tables[0].base_entity, "case")
        self.assertEqual(
            execution.plan.result_tables[0].filters[0].value,
            "Civil",
        )
        ollama.assert_not_called()
        fake_db.execute_search.assert_called_once()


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
        ):
            execution = run_search(
                "show me records for Ahmed Ali",
                clarified_entity={"advocate"},
                data_access=fake_db,
            )

        self.assertEqual(execution.action, "search")
        self.assertEqual(execution.plan.result_tables[0].base_entity, "advocate")
        fake_db.execute_search.assert_called_once()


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
            self.assertRaisesRegex(ValueError, "did not follow your selected"),
        ):
            run_search(
                "show me records for Ahmed Ali",
                clarified_entity="advocate",
            )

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
            self.assertRaisesRegex(ValueError, "did not follow your selected"),
        ):
            run_search(
                "show me records for Ahmed Ali",
                clarified_entity="advocate",
            )


if __name__ == "__main__":
    unittest.main()
