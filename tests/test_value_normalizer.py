
import unittest

from app.search.schemas import (
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
from app.search.value_normalizer import normalize_search_plan


class TestValueNormalizer(unittest.TestCase):

    def create_plan(self, entity, field, value):
        return SearchPlan(
            primary_entity=entity,
            filters=[
                FilterCondition(
                    entity=entity,
                    field=field,
                    operator="in",
                    value=[value],
                )
            ],
            result_tables=[
                ResultTablePlan(
                    title="Test",
                    base_entity=entity,
                    columns=[
                        {"entity": entity, "field": (
                            "case_number" if entity == "case"
                            else "reference_number"
                        )}
                    ],
                )
            ],
            explanation="Test normalization",
        )

    def test_urdu_pending_status(self):
        plan = self.create_plan("case", "status", "زیر التوا")
        normalize_search_plan(plan)
        self.assertEqual(plan.filters[0].value, ["Pending"])

    def test_english_pending_status(self):
        plan = self.create_plan("case", "status", "Pending")
        normalize_search_plan(plan)
        self.assertEqual(plan.filters[0].value, ["Pending"])

    def test_urdu_civil_category(self):
        plan = self.create_plan("case", "category", "دیوانی")
        normalize_search_plan(plan)
        self.assertEqual(plan.filters[0].value, ["Civil"])

    def test_urdu_unpaid_status(self):
        plan = self.create_plan(
            "consumer", "billing_status", "غیر ادا شدہ"
        )
        normalize_search_plan(plan)
        self.assertEqual(plan.filters[0].value, ["Unpaid"])

    def test_unknown_value_remains_unchanged(self):
        plan = self.create_plan("case", "status", "Unknown Status")
        normalize_search_plan(plan)
        self.assertEqual(
            plan.filters[0].value, ["Unknown Status"]
        )


if __name__ == "__main__":
    unittest.main()
