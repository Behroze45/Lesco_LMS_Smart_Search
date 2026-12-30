import json
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
from app.search.entity_intent import mentioned_entity_types
from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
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

    def test_document_and_attachment_storage_are_not_standalone_lms_modules(self):
        with patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")):
            self.assertEqual(mentioned_entity_types("documents ki list dikhao"), set())
            self.assertEqual(mentioned_entity_types("attachments dikhao"), set())
            self.assertEqual(mentioned_entity_types("case attachments dikhao"), set())

    def test_detects_oracle_only_entity_types(self):
        with patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")):
            self.assertEqual(
                mentioned_entity_types("court clerk ka record dikhao"),
                {"court_clerk"},
            )
            self.assertEqual(
                mentioned_entity_types("monthly payments due dikhao"),
                set(),
            )
            self.assertEqual(
                mentioned_entity_types("advocate payments aur direction case actions"),
                set(),
            )
            self.assertEqual(
                mentioned_entity_types("office addresses aur practice areas"),
                set(),
            )
            self.assertEqual(
                mentioned_entity_types("customer records"),
                {"consumer"},
            )
            self.assertEqual(
                mentioned_entity_types("advocates ki list dikhao"),
                {"advocate"},
            )

    def test_direction_cases_screen_uses_only_captured_data_columns(self):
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
        self.assertEqual(
            {column.field for column in outcome.plan.result_tables[0].columns},
            {
                "file_number", "writ_petition_number", "title", "court_order_date",
                "time_limit", "received_on", "nature_of_case", "action_by",
                "forwarded_on", "concerned_office_remarks",
                "connected_file_number", "remarks", "compliance_status",
            },
        )
        self.assertEqual(outcome.plan.result_tables[0].limit, 100)
        fake_db.execute_search.assert_called_once()

    def test_direction_case_actions_are_not_a_standalone_lms_module(self):
        with patch(
            "app.search.entity_intent.settings",
            SimpleNamespace(database_type="oracle"),
        ):
            self.assertEqual(
                mentioned_entity_types("direction case actions ki list dikhao"),
                set(),
            )

    def test_office_report_keeps_planner_columns_without_inventing_directory_fields(self):
        cases = (
            ("office", "office records ki list dikhao", False),
        )
        responses = []
        expected_fields = {}
        for entity, query, is_directory in cases:
            first_field = next(
                name for name, definition in ORACLE_SCHEMA_REGISTRY.get_entity(entity).fields.items()
                if definition.displayable
            )
            plan = SearchPlan(
                operation="search",
                result_tables=[
                    ResultTablePlan(
                        title=f"{entity} records",
                        base_entity=entity,
                        columns=[FieldReference(entity=entity, field=first_field)],
                    ),
                ],
                explanation=f"Showing requested {entity} records.",
            )
            responses.append(json.dumps({
                "action": "search",
                "search_plan": plan.model_dump(),
                "clarification_question": None,
            }))
            expected_fields[entity] = (
                {
                    name
                    for name, definition in ORACLE_SCHEMA_REGISTRY.get_entity(entity).fields.items()
                    if definition.displayable
                }
                if is_directory else {first_field}
            )

        fake_db = MagicMock()
        fake_db.execute_search.return_value = []
        with (
            patch("app.search.service.settings", SimpleNamespace(database_type="oracle", query_default_limit=100)),
            patch("app.search.entity_intent.settings", SimpleNamespace(database_type="oracle")),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", side_effect=responses),
        ):
            for (entity, query, is_directory), expected in zip(cases, expected_fields.values(), strict=True):
                outcome = run_search(query, data_access=fake_db)
                self.assertEqual(outcome.action, "search")
                self.assertEqual(
                    {column.field for column in outcome.plan.result_tables[0].columns},
                    expected,
                )
                self.assertEqual(
                    outcome.plan.result_tables[0].limit,
                    500 if is_directory else 100,
                )

        self.assertEqual(fake_db.execute_search.call_count, len(cases))

    def test_daily_diary_is_routed_to_case_proceedings(self):
        with patch(
            "app.search.entity_intent.settings",
            SimpleNamespace(database_type="oracle"),
        ):
            self.assertEqual(
                mentioned_entity_types("daily diary ki list dikhao"),
                {"case_proceeding"},
            )

    def test_daily_diary_adds_only_reviewed_screen_columns(self):
        with patch(
            "app.search.entity_intent.settings",
            SimpleNamespace(database_type="oracle"),
        ):
            self.assertEqual(
                mentioned_entity_types("daily diary ki list dikhao"),
                {"case_proceeding"},
            )

        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Daily Diary",
                    base_entity="case_proceeding",
                    columns=[
                        FieldReference(
                            entity="case_proceeding",
                            field="hearing_date",
                        ),
                    ],
                ),
            ],
            explanation="Showing Daily Diary records.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch(
                "app.search.service._three_months_before",
                return_value=date(2026, 9, 30),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search("daily diary ki list dikhao", data_access=fake_db)

        self.assertEqual(outcome.action, "search")
        selected = {
            (column.entity, column.field)
            for column in outcome.plan.result_tables[0].columns
        }
        expected = {
            ("case_proceeding", "hearing_date"),
            ("case", "case_number"),
            ("case", "reference_number"),
            ("case", "title"),
            ("case", "court_name"),
            ("case_proceeding", "disputed_amount"),
            ("case_proceeding", "comments"),
            ("case", "next_hearing_label"),
            ("proceeding_case_status", "case_status_name"),
            ("case", "remarks"),
        }
        self.assertEqual(selected, expected)
        self.assertNotIn(("case", "court_id"), selected)
        self.assertNotIn(("case_proceeding", "next_date"), selected)
        fake_db.execute_search.assert_called_once()

    def test_party_offices_screen_uses_captured_columns_and_keeps_geography_filterable(self):
        with patch(
            "app.search.entity_intent.settings",
            SimpleNamespace(database_type="oracle"),
        ):
            self.assertEqual(
                mentioned_entity_types("party offices ki list dikhao"),
                {"party_office"},
            )

        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Party Offices",
                    base_entity="party_office",
                    columns=[
                        FieldReference(
                            entity="party_office",
                            field="party_office_name",
                        ),
                    ],
                ),
            ],
            explanation="Showing Party Offices.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch(
                "app.search.service._three_months_before",
                return_value=date(2026, 9, 30),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search(
                "party offices ki list dikhao",
                data_access=fake_db,
            )

        self.assertEqual(outcome.action, "search")
        self.assertEqual(
            {column.field for column in outcome.plan.result_tables[0].columns},
            {"party_office_name", "hierarchy_label", "instructions_label"},
        )
        party_office = ORACLE_SCHEMA_REGISTRY.get_entity("party_office")
        self.assertTrue(
            all(
                party_office.fields[name].filterable
                for name in ("party_office_name", "circle_code", "division_code", "subdivision_code")
            )
        )
        self.assertEqual(outcome.plan.result_tables[0].limit, 100)
        fake_db.execute_search.assert_called_once()

    def test_advocate_efficiency_report_selects_only_mapped_ui_fields(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Advocate Efficiency Report",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                    ],
                ),
            ],
            explanation="Showing Advocate Efficiency Report records.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search(
                "Advocate Efficiency Report dikhao",
                data_access=fake_db,
            )

        self.assertEqual(outcome.action, "search")
        selected = {
            (column.entity, column.field)
            for column in outcome.plan.result_tables[0].columns
        }
        self.assertEqual(
            selected,
            {
                ("advocate", "advocate_type"),
                ("advocate", "name"),
                ("advocate", "father_name"),
                ("advocate", "contact_no"),
                ("advocate", "station_label"),
                ("advocate", "appointment_type"),
                ("advocate", "appointment_date"),
                ("advocate", "expiry_date"),
                ("advocate", "status"),
                ("advocate", "total_cases_label"),
                ("advocate", "win_count_label"),
                ("advocate", "loss_count_label"),
                ("advocate", "win_percentage_label"),
                ("advocate", "assigned_in_year_label"),
                ("advocate", "activity_label"),
            },
        )
        self.assertNotIn(("advocate", "city_code"), selected)
        self.assertNotIn(("advocate", "total_cases"), selected)
        fake_db.execute_search.assert_called_once()

    def test_unattended_cases_screen_selects_only_verified_columns(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Unattended Cases",
                    base_entity="case",
                    columns=[
                        FieldReference(entity="case", field="case_number"),
                    ],
                ),
            ],
            explanation="Showing Unattended Cases.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search(
                "Unattended Cases dikhao",
                data_access=fake_db,
            )

        self.assertEqual(outcome.action, "search")
        table = outcome.plan.result_tables[0]
        selected = {(column.entity, column.field) for column in table.columns}
        expected = {
            ("case", "office_name"),
            ("subdivision_hierarchy", "circle_name"),
            ("subdivision_hierarchy", "division_name"),
            ("subdivision_hierarchy", "subdivision_name"),
            ("case", "party_office_name"),
            ("case", "plaintiff"),
            ("case", "defendant"),
            ("case", "case_type"),
            ("case", "case_number"),
            ("case", "fir_number"),
            ("case", "fir_date"),
            ("case", "police_station"),
            ("case", "title"),
            ("nature_of_case", "nature_of_case_name"),
            ("nature_of_dispute", "nature_of_dispute_name"),
            ("advocate", "name_contact"),
            ("case", "court_name"),
            ("case", "judge_name"),
            ("case_status", "case_status_name"),
            ("case", "filing_date"),
            ("case_proceeding", "hearing_date"),
            ("case_proceeding", "disputed_amount"),
            ("case_proceeding", "deferred_amount"),
            ("case_proceeding", "recovered_amount"),
            ("case", "reference_number"),
            ("case", "file_number"),
            ("case", "computer_number"),
            ("case", "computer_date"),
            ("case", "diary_number"),
            ("case", "diary_date"),
            ("case", "printing_date"),
            ("case", "remarks"),
            ("lms_user", "user_name"),
            ("case", "document_name"),
        }
        self.assertEqual(selected, expected)
        self.assertEqual(
            [
                (item.entity, item.field, item.operator, item.value)
                for item in table.filters
            ],
            [
                ("case", "case_status_id", "not_equals", 10),
                ("case", "case_status_id", "not_equals", 11),
                ("case", "case_status_id", "not_equals", 14),
                ("case", "case_status_id", "not_equals", 18),
                ("case", "advocate_id", "is_not_null", None),
            ],
        )
        self.assertNotIn(("case", "status"), selected)
        self.assertNotIn(("case", "court_id"), selected)
        self.assertNotIn(("case", "party_office_id"), selected)
        fake_db.execute_search.assert_called_once()

    def test_initiated_cases_screen_selects_only_mapped_ui_fields(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Initiated Cases",
                    base_entity="case",
                    columns=[FieldReference(entity="case", field="case_number")],
                ),
            ],
            explanation="Showing Initiated Cases.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search("Initiated Cases dikhao", data_access=fake_db)

        self.assertEqual(outcome.action, "search")
        selected = {
            (column.entity, column.field)
            for column in outcome.plan.result_tables[0].columns
        }
        self.assertEqual(
            selected,
            {
                ("case", "file_number"),
                ("case", "case_number"),
                ("case", "fir_number"),
                ("case", "fir_date"),
                ("case", "police_station"),
                ("case", "title"),
                ("case", "plaintiff"),
                ("case", "defendant"),
                ("advocate", "name"),
                ("case", "court_name"),
                ("case", "filing_date"),
                ("case", "added_datetime"),
                ("case", "counsel_engaged_label"),
                ("case_status", "case_status_name"),
                ("subdivision_hierarchy", "subdivision_name"),
                ("subdivision_hierarchy", "division_name"),
                ("subdivision_hierarchy", "circle_name"),
                ("subdivision_hierarchy", "region_name"),
            },
        )
        self.assertNotIn(("case", "court_id"), selected)
        self.assertNotIn(("case", "engagement_letter_number"), selected)
        fake_db.execute_search.assert_called_once()

    def test_decided_cases_screen_selects_only_verified_columns(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Decided Cases",
                    base_entity="case",
                    columns=[
                        FieldReference(entity="case", field="case_number"),
                    ],
                ),
            ],
            explanation="Showing Decided Cases.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search(
                "Decided Cases dikhao",
                data_access=fake_db,
            )

        self.assertEqual(outcome.action, "search")
        table = outcome.plan.result_tables[0]
        selected = {(column.entity, column.field) for column in table.columns}
        expected = {
            ("case", "office_name"),
            ("subdivision_hierarchy", "circle_name"),
            ("subdivision_hierarchy", "division_name"),
            ("subdivision_hierarchy", "subdivision_name"),
            ("case", "party_office_name"),
            ("case", "plaintiff"),
            ("case", "defendant"),
            ("case", "case_type"),
            ("case", "case_number"),
            ("case", "title"),
            ("nature_of_case", "nature_of_case_name"),
            ("nature_of_dispute", "nature_of_dispute_name"),
            ("advocate", "name"),
            ("case", "court_name"),
            ("case", "judge_name"),
            ("case_status", "case_status_name"),
            ("case", "filing_date"),
            ("case", "decided_date_label"),
            ("case_proceeding", "hearing_date"),
            ("case", "reference_number"),
            ("case", "file_number"),
            ("case", "computer_number"),
            ("case", "computer_date"),
            ("case", "diary_number"),
            ("case", "diary_date"),
            ("case", "printing_date"),
            ("case", "remarks"),
            ("case", "advance_fee"),
            ("case", "total_fee"),
            ("case", "full_fee"),
            ("case", "remaining_fee"),
        }
        self.assertEqual(selected, expected)
        self.assertEqual(
            [
                (item.entity, item.field, item.operator, item.value)
                for item in table.filters
            ],
            [("case", "case_status_id", "in", [10, 11, 18])],
        )
        self.assertNotIn(("case", "status"), selected)
        self.assertNotIn(("case", "court_id"), selected)
        self.assertIn(("case", "file_number"), selected)
        fake_db.execute_search.assert_called_once()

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

    def test_court_clerk_report_selects_only_approved_ui_fields(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Court Clerk Report",
                    base_entity="court_clerk",
                    columns=[
                        FieldReference(entity="court_clerk", field="clerk_name"),
                    ],
                ),
            ],
            explanation="Showing Court Clerk Report.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search(
                "Court Clerk Report dikhao",
                data_access=fake_db,
            )

        self.assertEqual(outcome.action, "search")
        selected = {
            (column.entity, column.field)
            for column in outcome.plan.result_tables[0].columns
        }
        self.assertEqual(
            selected,
            {
                ("court_clerk", "user_name"),
                ("court_clerk", "office_code"),
                ("court_clerk", "office_name"),
                ("court_clerk_designation", "designation_name"),
                ("court_clerk", "clerk_name"),
                ("court_clerk", "mobile_no"),
            },
        )
        self.assertNotIn(("court_clerk", "user_id_ref"), selected)
        self.assertNotIn(("office", "office_name"), selected)
        fake_db.execute_search.assert_called_once()

    def test_pending_cases_screen_uses_verified_status_lookup_and_ui_fields(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Pending Cases",
                    base_entity="case",
                    columns=[FieldReference(entity="case", field="case_number")],
                    filters=[
                        FilterCondition(
                            entity="case",
                            field="status",
                            operator="equals",
                            value="Pending",
                        ),
                    ],
                ),
            ],
            explanation="Showing pending cases.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search("Pending Cases dikhao", data_access=fake_db)

        self.assertEqual(outcome.action, "search")
        table = outcome.plan.result_tables[0]
        selected = {
            (column.entity, column.field)
            for column in table.columns
        }
        self.assertEqual(
            selected,
            {
                ("case", "case_number"),
                ("case", "fir_number"),
                ("case", "fir_date"),
                ("case", "police_station"),
                ("case", "title"),
                ("case", "plaintiff"),
                ("case", "defendant"),
                ("advocate", "name"),
                ("case", "court_name"),
                ("case", "filing_date"),
                ("case_status", "case_status_name"),
                ("subdivision_hierarchy", "subdivision_name"),
                ("subdivision_hierarchy", "division_name"),
                ("subdivision_hierarchy", "circle_name"),
                ("subdivision_hierarchy", "region_name"),
            },
        )
        filters = {
            (item.entity, item.field, item.operator, item.value)
            for item in table.filters
        }
        self.assertEqual(
            filters,
            {
                ("case", "case_status_id", "not_equals", 10),
                ("case", "case_status_id", "not_equals", 11),
            },
        )
        self.assertNotIn(("case_status", "case_status_name", "equals", "Pending"), filters)
        self.assertNotIn(("case", "status", "equals", "Pending"), filters)
        self.assertNotIn(("case", "case_status_id", "equals", 13), filters)
        fake_db.execute_search.assert_called_once()

    def test_archived_cases_screen_selects_verified_columns_without_guessing_status(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Archived Cases",
                    base_entity="case",
                    columns=[FieldReference(entity="case", field="case_number")],
                ),
            ],
            explanation="Showing archived cases.",
        )
        response = json.dumps({
            "action": "search",
            "search_plan": plan.model_dump(),
            "clarification_question": None,
        })
        fake_db = MagicMock()
        fake_db.execute_search.return_value = []

        with (
            patch(
                "app.search.service.settings",
                SimpleNamespace(database_type="oracle", query_default_limit=100),
            ),
            patch(
                "app.search.entity_intent.settings",
                SimpleNamespace(database_type="oracle"),
            ),
            patch("app.search.service.validate_search_plan"),
            patch("app.search.service.ask_ollama", return_value=response),
        ):
            outcome = run_search("Archived Cases dikhao", data_access=fake_db)

        self.assertEqual(outcome.action, "search")
        table = outcome.plan.result_tables[0]
        self.assertEqual(table.base_entity, "case")
        self.assertEqual(
            {(item.field, item.operator, item.value) for item in table.filters},
            {
                ("case_status_id", "equals", 12),
                ("advocate_id", "is_null", None),
                ("filing_date", "less_than", "2026-10-01"),
                ("added_datetime", "less_than", "2026-10-01"),
            },
        )
        selected = {
            (column.entity, column.field)
            for column in table.columns
        }
        self.assertTrue({
            ("case", "case_id"),
            ("case", "plaintiff"),
            ("case", "defendant"),
            ("case", "case_number"),
            ("case", "fir_number"),
            ("case", "reference_number"),
            ("case", "entry_number"),
            ("case", "diary_number"),
            ("case", "diary_date"),
            ("case", "computer_number"),
            ("case", "computer_date"),
            ("case", "printing_date"),
            ("case", "remarks"),
            ("advocate", "name"),
            ("case_status", "case_status_name"),
            ("nature_of_case", "nature_of_case_name"),
            ("nature_of_dispute", "nature_of_dispute_name"),
            ("subdivision_hierarchy", "subdivision_name"),
            ("subdivision_hierarchy", "division_name"),
            ("subdivision_hierarchy", "circle_name"),
            ("case_proceeding", "hearing_date"),
            ("case_proceeding", "disputed_amount"),
            ("case_proceeding", "deferred_amount"),
            ("case_proceeding", "recovered_amount"),
        }.issubset(selected))
        fake_db.execute_search.assert_called_once()
        executed_plan = fake_db.execute_search.call_args.args[0]
        self.assertEqual(
            {
                (item.field, item.operator, item.value)
                for item in executed_plan.result_tables[0].filters
            },
            {
                ("case_status_id", "equals", 12),
                ("advocate_id", "is_null", None),
                ("filing_date", "less_than", "2026-10-01"),
                ("added_datetime", "less_than", "2026-10-01"),
            },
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
