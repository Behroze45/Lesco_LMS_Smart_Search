import unittest

from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
from app.security.input_guard import (
    mask_sensitive_identifiers,
    restore_sensitive_identifiers,
)


class TestSensitiveIdentifierMasking(unittest.TestCase):
    def make_plan(self, value):
        return SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Advocates",
                    base_entity="advocate",
                    columns=[
                        FieldReference(entity="advocate", field="name"),
                    ],
                    filters=[
                        FilterCondition(
                            entity="advocate",
                            field="contact",
                            operator="equals",
                            value=value,
                        ),
                    ],
                ),
            ],
            explanation="Matching advocate",
        )

    def test_masks_pakistani_mobile_number(self):
        result = mask_sensitive_identifiers(
            "Find advocate with number 03245886954"
        )
        self.assertNotIn("03245886954", result.text)
        self.assertEqual(
            result.replacements,
            {"__SENSITIVE_1__": "03245886954"},
        )

    def test_masks_international_mobile_number(self):
        result = mask_sensitive_identifiers(
            "Find advocate with number +92-324-5886954"
        )
        self.assertNotIn("+92-324-5886954", result.text)
        self.assertEqual(
            list(result.replacements.values()),
            ["+92-324-5886954"],
        )

    def test_masks_cnic_with_and_without_hyphens(self):
        for cnic in ("35202-1234567-1", "3520212345671"):
            with self.subTest(cnic=cnic):
                result = mask_sensitive_identifiers(f"Search {cnic}")
                self.assertNotIn(cnic, result.text)
                self.assertEqual(
                    list(result.replacements.values()),
                    [cnic],
                )

    def test_restores_original_value_in_filter(self):
        masked = mask_sensitive_identifiers(
            "Find advocate with number 03245886954"
        )
        plan = self.make_plan("__SENSITIVE_1__")
        restore_sensitive_identifiers(plan, masked.replacements)
        self.assertEqual(
            plan.result_tables[0].filters[0].value,
            "03245886954",
        )

    def test_restores_values_inside_in_list(self):
        masked = mask_sensitive_identifiers(
            "Find numbers 03245886954 and 03001234567"
        )
        plan = self.make_plan(
            ["__SENSITIVE_1__", "__SENSITIVE_2__"]
        )
        restore_sensitive_identifiers(plan, masked.replacements)
        self.assertEqual(
            plan.result_tables[0].filters[0].value,
            ["03245886954", "03001234567"],
        )

    def test_fails_closed_if_model_drops_identifier(self):
        masked = mask_sensitive_identifiers(
            "Find advocate with number 03245886954"
        )
        plan = self.make_plan("Ahmed Ali")
        with self.assertRaisesRegex(ValueError, "could not safely interpret"):
            restore_sensitive_identifiers(plan, masked.replacements)


if __name__ == "__main__":
    unittest.main()
