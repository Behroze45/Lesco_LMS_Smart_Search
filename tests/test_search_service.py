import unittest
from unittest.mock import MagicMock, patch

from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
from app.search.service import run_search


class TestSearchServiceMasking(unittest.TestCase):
    def test_original_phone_is_not_sent_to_ollama(self):
        query = "03001234567 is number ka advocate batao"

        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Advocate",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                        FieldReference(entity="advocate", field="contact"),
                    ],
                    filters=[
                        FilterCondition(
                            entity="advocate",
                            field="contact",
                            operator="equals",
                            value="__PHONE_1__",
                        ),
                    ],
                ),
            ],
            explanation="Showing the matching advocate.",
        )

        captured = {}

        def fake_ollama(prompt, show_metrics=False):
            captured["prompt"] = prompt
            return plan.model_dump_json()

        fake_db = MagicMock()

        with (
            patch("app.search.service.ask_ollama", side_effect=fake_ollama),
            patch("app.search.service.SessionLocal", return_value=fake_db),
            patch("app.search.service.execute_search_plan", return_value=[]),
        ):
            execution = run_search(query)

        self.assertNotIn("03001234567", captured["prompt"])
        self.assertIn("__PHONE_1__", captured["prompt"])
        self.assertEqual(
            execution.plan.result_tables[0].filters[0].value,
            "03001234567",
        )


if __name__ == "__main__":
    unittest.main()
