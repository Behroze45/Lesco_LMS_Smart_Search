
import unittest

from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
from app.search.value_normalizer import normalize_search_plan


class TestValueNormalizer(unittest.TestCase):

    def create_plan(self, entity, field, value):
        return SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Test Results",
                    base_entity=entity,
                    columns=[
                        FieldReference(
                            entity=entity,
                            field=field,
                        ),
                    ],
                    filters=[
                        FilterCondition(
                            entity=entity,
                            field=field,
                            operator="equals",
                            value=value,
                        ),
                    ],
                ),
            ],
            explanation="Normalization test",
        )

    def get_normalized_value(self, plan):
        return plan.result_tables[0].filters[0].value

    def test_english_pending_status(self):
        plan = self.create_plan(
            "case",
            "status",
            "Pending",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            self.get_normalized_value(plan),
            "Pending",
        )

    def test_urdu_pending_status(self):
        plan = self.create_plan(
            "case",
            "status",
            "زیر التوا",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            self.get_normalized_value(plan),
            "Pending",
        )

    def test_urdu_civil_category(self):
        plan = self.create_plan(
            "case",
            "category",
            "دیوانی",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            self.get_normalized_value(plan),
            "Civil",
        )

    def test_urdu_unpaid_status(self):
        plan = self.create_plan(
            "consumer",
            "billing_status",
            "غیر ادا شدہ",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            self.get_normalized_value(plan),
            "Unpaid",
        )

    def test_unknown_value_remains_unchanged(self):
        plan = self.create_plan(
            "case",
            "status",
            "Unknown Status",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            self.get_normalized_value(plan),
            "Unknown Status",
        )

    def test_any_of_alternatives_are_normalized(self):
        plan = SearchPlan(
            result_tables=[
                ResultTablePlan(
                    title="Status alternatives",
                    base_entity="case",
                    columns=[FieldReference(entity="case", field="status")],
                    any_of=[
                        FilterCondition(
                            entity="case", field="status",
                            operator="equals", value="زیر التوا",
                        ),
                        FilterCondition(
                            entity="case", field="status",
                            operator="equals", value="فیصلہ شدہ",
                        ),
                    ],
                )
            ],
            explanation="OR normalization test",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            [condition.value for condition in plan.result_tables[0].any_of],
            ["Pending", "Decided"],
        )

    def test_and_and_or_groups_share_twenty_condition_limit(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Too many conditions",
                    base_entity="case",
                    columns=[FieldReference(entity="case", field="status")],
                    filters=[
                        FilterCondition(
                            entity="case", field="status",
                            operator="equals", value="Pending",
                        )
                        for _ in range(11)
                    ],
                    any_of=[
                        FilterCondition(
                            entity="case", field="status",
                            operator="equals", value="Decided",
                        )
                        for _ in range(10)
                    ],
                )
            ],
            explanation="Invalid oversized generic filter plan.",
        )
        with self.assertRaisesRegex(ValueError, "more than 20 filter conditions"):
            normalize_search_plan(plan)

    def test_multiple_values_are_normalized(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Billing Statuses",
                    base_entity="consumer",
                    columns=[
                        FieldReference(
                            entity="consumer",
                            field="billing_status",
                        ),
                    ],
                    filters=[
                        FilterCondition(
                            entity="consumer",
                            field="billing_status",
                            operator="in",
                            value=["غیر ادا شدہ", "واجب الادا"],
                        ),
                    ],
                ),
            ],
            explanation="Multiple value test",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            self.get_normalized_value(plan),
            ["Unpaid", "Overdue"],
        )

    def test_normalization_of_independent_tables(self):
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Pending Cases",
                    base_entity="case",
                    columns=[
                        FieldReference(
                            entity="case",
                            field="status",
                        ),
                    ],
                    filters=[
                        FilterCondition(
                            entity="case",
                            field="status",
                            operator="equals",
                            value="زیر التوا",
                        ),
                    ],
                ),
                ResultTablePlan(
                    title="Unpaid Consumers",
                    base_entity="consumer",
                    columns=[
                        FieldReference(
                            entity="consumer",
                            field="billing_status",
                        ),
                    ],
                    filters=[
                        FilterCondition(
                            entity="consumer",
                            field="billing_status",
                            operator="equals",
                            value="غیر ادا شدہ",
                        ),
                    ],
                ),
            ],
            explanation="Independent table normalization test",
        )

        normalize_search_plan(plan)

        self.assertEqual(
            plan.result_tables[0].filters[0].value,
            "Pending",
        )

        self.assertEqual(
            plan.result_tables[1].filters[0].value,
            "Unpaid",
        )


if __name__ == "__main__":
    unittest.main()
