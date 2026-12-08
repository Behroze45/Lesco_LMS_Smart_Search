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


class TestRelatedCivilCaseAndAdvocateResults(unittest.TestCase):
    def make_related_plan(self):
        return SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Civil Cases",
                    base_entity="case",
                    columns=[
                        FieldReference(entity="case", field="case_number"),
                        FieldReference(entity="case", field="category"),
                        FieldReference(entity="advocate", field="name"),
                        FieldReference(
                            entity="advocate", field="enrollment_number"
                        ),
                    ],
                    filters=[{
                        "entity": "case",
                        "field": "category",
                        "operator": "equals",
                        "value": "Civil",
                    }],
                    any_of=[],
                    sort_by=[],
                    limit=100,
                ),
                ResultTablePlan(
                    title="Advocates Allocated to Civil Cases",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                        FieldReference(
                            entity="advocate", field="enrollment_number"
                        ),
                        FieldReference(entity="advocate", field="contact"),
                    ],
                    filters=[{
                        "entity": "case",
                        "field": "category",
                        "operator": "equals",
                        "value": "Civil",
                    }],
                    any_of=[],
                    sort_by=[],
                    limit=100,
                ),
            ],
            explanation=(
                "Showing Civil cases with their allocated advocates, "
                "followed by distinct full advocate details."
            ),
        )

    def test_civil_cases_and_allocated_advocates_are_two_related_tables(self):
        query = (
            "mujhy saary civil cases ki detail do unky advocates k sath "
            "or un allocated advocates ki bhi details do"
        )
        plan = self.make_related_plan()
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with patch("app.search.service.ask_ollama", return_value=response) as ollama:
            execution = run_search(query, data_access=fake_db)

        self.assertEqual(execution.action, "search")
        self.assertEqual(len(execution.plan.result_tables), 2)
        cases, advocates = execution.plan.result_tables
        self.assertEqual(cases.base_entity, "case")
        self.assertEqual(advocates.base_entity, "advocate")
        self.assertEqual(cases.filters[0].value, "Civil")
        self.assertEqual(advocates.filters[0].entity, "case")
        self.assertEqual(advocates.filters[0].field, "category")
        self.assertEqual(advocates.filters[0].value, "Civil")
        self.assertEqual(
            {(item.entity, item.field) for item in cases.columns},
            {
                ("case", "case_number"),
                ("case", "category"),
                ("advocate", "name"),
                ("advocate", "enrollment_number"),
            },
        )
        self.assertEqual(
            {(item.entity, item.field) for item in advocates.columns},
            {
                ("advocate", "name"),
                ("advocate", "enrollment_number"),
                ("advocate", "contact"),
            },
        )
        ollama.assert_called_once()
        fake_db.execute_search.assert_called_once_with(execution.plan)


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


    def test_free_text_clarification_resolves_ambiguity_without_dropdown(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Ahmed Ali Advocates",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                        FieldReference(
                            entity="advocate", field="enrollment_number"
                        ),
                        FieldReference(entity="advocate", field="contact"),
                    ],
                    filters=[{
                        "entity": "advocate",
                        "field": "name",
                        "operator": "contains",
                        "value": "Ahmed Ali",
                    }],
                    any_of=[],
                    sort_by=[],
                    limit=100,
                )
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

        with patch(
            "app.search.service.ask_ollama", return_value=response
        ) as ollama:
            execution = run_search(
                "show me records for Ahmed Ali",
                clarification_response="Ahmed Ali is an advocate",
                data_access=fake_db,
            )

        self.assertEqual(execution.action, "search")
        self.assertEqual(execution.plan.result_tables[0].base_entity, "advocate")
        ollama.assert_called_once()
        fake_db.execute_search.assert_called_once_with(execution.plan)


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
