import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.database.oracle_lms_schema import ORACLE_ENTITIES
from app.llm.prompt import _prompt_entity_scope, build_prompt
from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY


class TestScopedPlannerPrompt(unittest.TestCase):
    def _build_oracle_prompt(self, query: str) -> str:
        oracle_settings = SimpleNamespace(
            database_type="oracle",
            query_default_limit=100,
            query_max_limit=500,
            query_max_tables=5,
        )
        with (
            patch("app.llm.prompt.settings", oracle_settings),
            patch("app.search.entity_intent.settings", oracle_settings),
        ):
            return build_prompt(query, response_language="english")

    def test_pending_cases_prompt_contains_only_case_and_approved_neighbor_schema(self):
        prompt = self._build_oracle_prompt("show pending cases")
        schema = prompt.split("DATABASE SCHEMA", 1)[1].split(
            "Never invent fields or relationships.", 1
        )[0]

        self.assertIn("- case:", schema)
        self.assertNotIn("- consumer:", schema)
        self.assertNotIn("- tariff:", schema)
        self.assertIn("advocate", prompt.split("QUERY CAPABILITIES", 1)[1])
        self.assertIn("case_status", prompt.split("QUERY CAPABILITIES", 1)[1])
        self.assertIn("subdivision_hierarchy", prompt.split("QUERY CAPABILITIES", 1)[1])
        self.assertNotIn("case -> case_proceeding -> proceeding_case_status", prompt)
        self.assertIn("Cases.CaseStatusId NOT IN (10, 11)", prompt)
        self.assertIn("do not replace it with the lookup label 'Pending'", prompt)
        self.assertLess(len(prompt), 20000)

    def test_scoped_capabilities_retain_every_displayable_advocate_field(self):
        prompt = self._build_oracle_prompt("show advocates")
        capabilities = prompt.split("QUERY CAPABILITIES", 1)[1].split(
            "SEARCH PLAN", 1
        )[0]
        advocate_fields = [
            name for name, field in ORACLE_ENTITIES["advocate"].fields.items()
            if field.displayable
        ]

        for field_name in advocate_fields:
            self.assertIn(field_name, capabilities)

    def test_schema_section_does_not_duplicate_field_metadata(self):
        prompt = self._build_oracle_prompt("show advocates")
        schema = prompt.split("DATABASE SCHEMA", 1)[1].split(
            "Never invent fields or relationships.", 1
        )[0]

        self.assertIn("- advocate:", schema)
        self.assertNotIn("advocate_id", schema)

    def test_scoped_capabilities_retain_every_filterable_advocate_field(self):
        prompt = self._build_oracle_prompt("show advocates")
        capabilities = prompt.split("QUERY CAPABILITIES", 1)[1].split(
            "SEARCH PLAN", 1
        )[0]
        advocate = ORACLE_SCHEMA_REGISTRY.get_entity("advocate")

        for field_name, field in advocate.fields.items():
            if field.filterable:
                self.assertIn(f"{field_name}={field.label}:{field.data_type}", capabilities)

    def test_related_display_only_fields_are_listed_as_displayable_capabilities(self):
        prompt = self._build_oracle_prompt("show cases")
        capabilities = prompt.split("QUERY CAPABILITIES", 1)[1].split(
            "SEARCH PLAN", 1
        )[0]
        related_entities = _prompt_entity_scope("show cases", None) - {"case"}
        display_only_fields = [
            (entity_name, field_name)
            for entity_name in related_entities
            for field_name, field in ORACLE_SCHEMA_REGISTRY.entities[
                entity_name
            ].fields.items()
            if field.displayable and not field.filterable and not field.sortable
        ]

        self.assertTrue(display_only_fields)
        for entity_name, field_name in display_only_fields:
            self.assertIn(f"- {entity_name}:", capabilities)
            self.assertIn(field_name, capabilities)

    def test_case_details_prompt_keeps_planner_output_compact(self):
        prompt = self._build_oracle_prompt(
            "show case details for plaintiff allah ditta"
        )
        self.assertIn("return only case_number as a representative column", prompt)
        self.assertIn("Python applies the captured 35-column Case Details grid", prompt)
        self.assertIn("case_status", prompt)
        self.assertNotIn("proceeding_case_status", prompt)

    def test_direction_case_actions_are_not_exposed_as_a_standalone_search_module(self):
        prompt = self._build_oracle_prompt("show direction case actions")
        capabilities = prompt.split("QUERY CAPABILITIES", 1)[1].split(
            "SEARCH PLAN", 1
        )[0]

        self.assertNotIn("- direction_case_action:", capabilities)
        self.assertNotIn("base entity must be direction_case_action", prompt)

    def test_monthly_payments_due_prompt_uses_approved_payment_sources(self):
        prompt = self._build_oracle_prompt(
            "show monthly payments due for January 2026"
        )
        schema = prompt.split("DATABASE SCHEMA", 1)[1].split(
            "Never invent fields or relationships.", 1
        )[0]
        capabilities = prompt.split("QUERY CAPABILITIES", 1)[1].split(
            "SEARCH PLAN", 1
        )[0]

        self.assertIn("- advocate_payment:", schema)
        self.assertIn("payment_date=Payment Date:date", capabilities)
        self.assertIn("monthly_added_on=Added On:date", capabilities)
        self.assertIn("monthly_payment=Payment:numeric", capabilities)
        self.assertIn("set the result title exactly to 'Monthly Payments Due'", prompt)
        self.assertIn("PaymentId is the unique payment-row key", prompt)
        self.assertIn("Advance Payment and Full Payment remain NULL placeholders", prompt)
        self.assertIn("payment-to-case LEFT JOIN", prompt)
        self.assertIn("payment-to-advocate LEFT JOIN", prompt)
        self.assertIn("first day of the next period exclusive", prompt)
        self.assertIn("day after To Date", prompt)

    def test_sqlite_prompt_defines_module_guidance(self):
        sqlite_settings = SimpleNamespace(
            database_type="sqlite",
            query_default_limit=100,
            query_max_limit=500,
            query_max_tables=5,
        )
        with patch("app.llm.prompt.settings", sqlite_settings):
            prompt = build_prompt("show pending cases", response_language="english")

        self.assertIn("Never invent fields or relationships.", prompt)
        self.assertIn("Use only the development schema", prompt)


if __name__ == "__main__":
    unittest.main()
