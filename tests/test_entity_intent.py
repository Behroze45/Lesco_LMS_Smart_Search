import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
from app.search.entity_intent import mentioned_entity_types
from app.search.schemas import FieldReference, ResultTablePlan, SearchPlan
from app.search.service import run_search as _run_search


def run_search(*args, **kwargs):
    """Supply an isolated fake adapter unless a test provides its own."""
    kwargs.setdefault("data_access", MagicMock())
    return _run_search(*args, **kwargs)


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

    def test_entity_terms_require_word_boundaries(self):
        with patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")):
            self.assertEqual(mentioned_entity_types("clerkship records"), set())
            self.assertEqual(mentioned_entity_types("officeholder records"), set())

    def test_detects_oracle_only_entity_types(self):
        with patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")):
            self.assertEqual(
                mentioned_entity_types("court clerk ka record dikhao"),
                {"court_clerk"},
            )
            self.assertEqual(
                mentioned_entity_types("advocate payments aur direction case actions"),
                {"advocate_payment", "direction_case_action"},
            )
            self.assertEqual(
                mentioned_entity_types("office addresses aur practice areas"),
                {"office_address", "area_of_practice"},
            )
            self.assertEqual(
                mentioned_entity_types("customer records"),
                {"consumer"},
            )
            self.assertEqual(
                mentioned_entity_types("party office records"),
                {"party_office"},
            )
            self.assertEqual(
                mentioned_entity_types("party office instructions"),
                {"party_office_instruction"},
            )
            self.assertEqual(
                mentioned_entity_types("multi office cases"),
                {"multi_office_case"},
            )
            self.assertEqual(
                mentioned_entity_types("CIBS deferments"),
                {"cibs_deferment"},
            )
            self.assertEqual(
                mentioned_entity_types("CIBS withdrawals"),
                {"cibs_deferment_withdrawal"},
            )
            self.assertEqual(
                mentioned_entity_types("CIBS users"),
                {"cibs_user"},
            )
            self.assertEqual(
                mentioned_entity_types("counsel engagements"),
                {"counsel_engagement"},
            )
            self.assertEqual(
                mentioned_entity_types("case approvals"),
                {"case_approval"},
            )
            self.assertEqual(
                mentioned_entity_types("advocate payments aur advocates"),
                {"advocate_payment", "advocate"},
            )

    def test_direction_case_directory_uses_all_mapped_display_fields(self):
        with patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")):
            self.assertEqual(
                mentioned_entity_types("direction cases ki list dikhao"),
                {"direction_case"},
            )
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Direction Cases",
                    base_entity="direction_case",
                    columns=[FieldReference(entity="direction_case", field="file_number")],
                ),
            ],
            explanation="Showing direction cases.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []
        with (
            patch("app.search.service.settings", SimpleNamespace(database_type="oracle", query_default_limit=100)),
            patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search("direction cases ki list dikhao", data_access=fake_db)
        self.assertEqual(outcome.action, "search")
        expected = {
            name
            for name, field in ORACLE_SCHEMA_REGISTRY.get_entity(
                "direction_case"
            ).fields.items()
            if field.displayable
        }
        self.assertEqual(
            {column.field for column in outcome.plan.result_tables[0].columns},
            expected,
        )
        self.assertEqual(outcome.plan.result_tables[0].limit, 500)
        fake_db.execute_search.assert_called_once()

    def test_direction_case_action_directory_uses_all_mapped_display_fields(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Direction Case Actions",
                    base_entity="direction_case_action",
                    columns=[FieldReference(entity="direction_case_action", field="action_type")],
                ),
            ],
            explanation="Showing compliance actions.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []
        with (
            patch("app.search.service.settings", SimpleNamespace(database_type="oracle", query_default_limit=100)),
            patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search(
                "direction case actions ki list dikhao",
                data_access=fake_db,
            )
        self.assertEqual(outcome.action, "search")
        from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

        expected_fields = {
            name
            for name, definition in ORACLE_SCHEMA_REGISTRY.get_entity(
                "direction_case_action"
            ).fields.items()
            if definition.displayable
        }
        self.assertEqual(
            {column.field for column in outcome.plan.result_tables[0].columns},
            expected_fields,
        )
        self.assertEqual(outcome.plan.result_tables[0].limit, 500)
        fake_db.execute_search.assert_called_once()

    def test_remaining_oracle_module_directories_use_all_mapped_fields(self):
        cases = (
            ("office", "office records ki list dikhao"),
            ("office_address", "office addresses ki list dikhao"),
            ("court", "court records ki list dikhao"),
            ("area_of_practice", "areas of practice ki list dikhao"),
            ("tariff", "tariffs ki list dikhao"),
            ("advocate_payment", "advocate payments ki list dikhao"),
            ("party_office", "party office records ki list dikhao"),
            ("party_office_instruction", "party office instructions ki list dikhao"),
            ("multi_office_case", "multi office cases ki list dikhao"),
            ("cibs_deferment", "CIBS deferments ki list dikhao"),
            ("cibs_deferment_withdrawal", "CIBS withdrawals ki list dikhao"),
            ("cibs_user", "CIBS users ki list dikhao"),
            ("counsel_engagement", "counsel engagements ki list dikhao"),
            ("case_approval", "case approvals ki list dikhao"),
        )
        responses = []
        expected_fields = {}
        for entity, query in cases:
            plan = SearchPlan(
                operation="search",
                result_tables=[
                    ResultTablePlan(
                        title=f"{entity} directory",
                        base_entity=entity,
                        columns=[FieldReference(entity=entity, field=next(
                            name for name, definition in ORACLE_SCHEMA_REGISTRY.get_entity(entity).fields.items()
                            if definition.displayable
                        ))],
                    ),
                ],
                explanation=f"Showing {entity} records.",
            )
            responses.append(json.dumps({
                "action": "search",
                "search_plan": plan.model_dump(),
                "clarification_question": None,
            }))
            expected_fields[entity] = {
                name
                for name, definition in ORACLE_SCHEMA_REGISTRY.get_entity(entity).fields.items()
                if definition.displayable
            }

        fake_db = MagicMock()
        fake_db.execute_search.return_value = []
        with (
            patch("app.search.service.settings", SimpleNamespace(database_type="oracle", query_default_limit=100)),
            patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", side_effect=responses),
        ):
            for (entity, query), expected in zip(cases, expected_fields.values(), strict=True):
                outcome = run_search(query, data_access=fake_db)
                self.assertEqual(outcome.action, "search")
                self.assertEqual(
                    {column.field for column in outcome.plan.result_tables[0].columns},
                    expected,
                )
                self.assertEqual(outcome.plan.result_tables[0].limit, 500)

        self.assertEqual(fake_db.execute_search.call_count, len(cases))

    def test_court_clerk_directory_includes_approved_designation_name(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Court Clerk Directory",
                    base_entity="court_clerk",
                    columns=[
                        FieldReference(entity="court_clerk", field="clerk_name"),
                    ],
                ),
            ],
            explanation="Showing court clerks.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []
        with (
            patch("app.search.service.settings", SimpleNamespace(database_type="oracle", query_default_limit=100)),
            patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search("court clerk ki list dikhao", data_access=fake_db)

        self.assertEqual(outcome.action, "search")
        selected = {
            (column.entity, column.field)
            for column in outcome.plan.result_tables[0].columns
        }
        from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

        expected_fields = {
            ("court_clerk", name)
            for name, definition in ORACLE_SCHEMA_REGISTRY.get_entity(
                "court_clerk"
            ).fields.items()
            if definition.displayable
        }
        expected_fields.add(
            ("court_clerk_designation", "designation_name")
        )
        self.assertEqual(selected, expected_fields)
        self.assertEqual(outcome.plan.result_tables[0].limit, 500)
        fake_db.execute_search.assert_called_once()

    def test_oracle_court_clerk_phrase_does_not_match_court_entity(self):
        with patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")):
            self.assertEqual(
                mentioned_entity_types("court clerk details"),
                {"court_clerk"},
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
        ):
            outcome = run_search("ahemd ali k records dekhao")

        self.assertEqual(outcome.action, "clarify")
        self.assertIsNone(outcome.plan)
        self.assertEqual(outcome.results, [])
        self.assertIn("advocate", outcome.clarification_question)
        self.assertIn("consumer", outcome.clarification_question)
        self.assertIn("case", outcome.clarification_question)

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
        ):
            outcome = run_search("Ahmed Ali ka advocate record dikhao", data_access=fake_db)

        self.assertEqual(outcome.action, "search")
        fake_db.execute_search.assert_called_once()


if __name__ == "__main__":
    unittest.main()
