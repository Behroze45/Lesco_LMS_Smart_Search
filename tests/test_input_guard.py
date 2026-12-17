import unittest
from unittest.mock import patch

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
from app.security.plan_guard import validate_sensitive_identifier_usage


class TestSensitiveIdentifierMasking(unittest.TestCase):
    def make_plan(self, value, field="contact", operator="equals", entity="advocate"):
        return SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Advocates",
                    base_entity="advocate",
                    columns=[FieldReference(entity="advocate", field="name")],
                    filters=[
                        FilterCondition(
                            entity=entity,
                            field=field,
                            operator=operator,
                            value=value,
                        ),
                    ],
                ),
            ],
            explanation="Matching advocate",
        )

    def test_masks_consumer_reference_number_and_routes_to_consumer(self):
        result = mask_sensitive_identifiers(
            "Find consumer with reference number 12345678901234"
        )
        self.assertNotIn("12345678901234", result.text)
        self.assertIn("__CONSUMER_REFERENCE_1__", result.text)
        identifier = result.replacements["__CONSUMER_REFERENCE_1__"]
        self.assertEqual(identifier.kind, "CONSUMER_REFERENCE")
        self.assertEqual(identifier.value, "12345678901234")
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Consumers",
                    base_entity="consumer",
                    columns=[FieldReference(entity="consumer", field="consumer_name")],
                    filters=[FilterCondition(
                        entity="consumer",
                        field="reference_number",
                        operator="equals",
                        value="__CONSUMER_REFERENCE_1__",
                    )],
                ),
            ],
            explanation="Matching consumer",
        )
        with patch("app.security.identifier_registry.settings") as config:
            config.database_type = "oracle"
            validate_sensitive_identifier_usage(plan, result.replacements)
        restore_sensitive_identifiers(plan, result.replacements)
        self.assertEqual(plan.result_tables[0].filters[0].value, "12345678901234")

    def test_masks_consumer_contact_number_and_routes_to_consumer(self):
        result = mask_sensitive_identifiers(
            "Find customer contact number 03001234567"
        )
        self.assertNotIn("03001234567", result.text)
        self.assertIn("__CONSUMER_PHONE_1__", result.text)
        identifier = result.replacements["__CONSUMER_PHONE_1__"]
        self.assertEqual(identifier.kind, "CONSUMER_PHONE")
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="Consumers",
                    base_entity="consumer",
                    columns=[FieldReference(entity="consumer", field="consumer_name")],
                    filters=[FilterCondition(
                        entity="consumer",
                        field="contact_no",
                        operator="equals",
                        value="__CONSUMER_PHONE_1__",
                    )],
                ),
            ],
            explanation="Matching consumer",
        )
        with patch("app.security.identifier_registry.settings") as config:
            config.database_type = "oracle"
            validate_sensitive_identifier_usage(plan, result.replacements)
        restore_sensitive_identifiers(plan, result.replacements)
        self.assertEqual(plan.result_tables[0].filters[0].value, "03001234567")
    def test_masks_cibs_reference_and_routes_to_deferment(self):
        result = mask_sensitive_identifiers(
            "Find CIBS reference number 12345678901234"
        )
        self.assertNotIn("12345678901234", result.text)
        self.assertIn("__CIBS_REFERENCE_1__", result.text)
        identifier = result.replacements["__CIBS_REFERENCE_1__"]
        self.assertEqual(identifier.kind, "CIBS_REFERENCE")
        plan = SearchPlan(
            operation="search",
            result_tables=[
                ResultTablePlan(
                    title="CIBS Deferments",
                    base_entity="cibs_deferment",
                    columns=[FieldReference(entity="cibs_deferment", field="doc_id")],
                    filters=[FilterCondition(
                        entity="cibs_deferment",
                        field="reference_number",
                        operator="equals",
                        value="__CIBS_REFERENCE_1__",
                    )],
                ),
            ],
            explanation="Matching CIBS deferment",
        )
        with patch("app.security.identifier_registry.settings") as config:
            config.database_type = "oracle"
            validate_sensitive_identifier_usage(plan, result.replacements)
        restore_sensitive_identifiers(plan, result.replacements)
        self.assertEqual(plan.result_tables[0].filters[0].value, "12345678901234")
    def test_masks_consumer_and_cibs_customer_ids(self):
        consumer = mask_sensitive_identifiers("Find customer ID 123456789")
        self.assertNotIn("123456789", consumer.text)
        self.assertIn("__CONSUMER_ID_1__", consumer.text)
        self.assertEqual(consumer.replacements["__CONSUMER_ID_1__"].kind, "CONSUMER_ID")
        cibs = mask_sensitive_identifiers("Find CIBS customer ID 987654321")
        self.assertNotIn("987654321", cibs.text)
        self.assertIn("__CIBS_CUSTOMER_ID_1__", cibs.text)
        self.assertEqual(cibs.replacements["__CIBS_CUSTOMER_ID_1__"].kind, "CIBS_CUSTOMER_ID")
        consumer_plan = SearchPlan(
            operation="search",
            result_tables=[ResultTablePlan(
                title="Consumers",
                base_entity="consumer",
                columns=[FieldReference(entity="consumer", field="consumer_name")],
                filters=[FilterCondition(entity="consumer", field="customer_id", operator="equals", value="__CONSUMER_ID_1__")],
            )],
            explanation="Consumer by ID",
        )
        cibs_plan = SearchPlan(
            operation="search",
            result_tables=[ResultTablePlan(
                title="CIBS Deferments",
                base_entity="cibs_deferment",
                columns=[FieldReference(entity="cibs_deferment", field="doc_id")],
                filters=[FilterCondition(entity="cibs_deferment", field="customer_id", operator="equals", value="__CIBS_CUSTOMER_ID_1__")],
            )],
            explanation="CIBS by customer ID",
        )
        with patch("app.security.identifier_registry.settings") as config:
            config.database_type = "oracle"
            validate_sensitive_identifier_usage(consumer_plan, consumer.replacements)
            validate_sensitive_identifier_usage(cibs_plan, cibs.replacements)
        restore_sensitive_identifiers(consumer_plan, consumer.replacements)
        restore_sensitive_identifiers(cibs_plan, cibs.replacements)
        self.assertEqual(consumer_plan.result_tables[0].filters[0].value, "123456789")
        self.assertEqual(cibs_plan.result_tables[0].filters[0].value, "987654321")
    def test_masks_consumer_address_before_llm(self):
        result = mask_sensitive_identifiers(
            "Find customer with address 12 Main Street Lahore and tariff A1"
        )
        self.assertNotIn("12 Main Street Lahore", result.text)
        self.assertIn("__CONSUMER_ADDRESS_1__", result.text)
        self.assertIn("and tariff A1", result.text)
        plan = SearchPlan(
            operation="search",
            result_tables=[ResultTablePlan(
                title="Consumers",
                base_entity="consumer",
                columns=[FieldReference(entity="consumer", field="consumer_name")],
                filters=[FilterCondition(entity="consumer", field="address", operator="equals", value="__CONSUMER_ADDRESS_1__")],
            )],
            explanation="Consumer by address",
        )
        with patch("app.security.identifier_registry.settings") as config:
            config.database_type = "oracle"
            validate_sensitive_identifier_usage(plan, result.replacements)
        restore_sensitive_identifiers(plan, result.replacements)
        self.assertEqual(plan.result_tables[0].filters[0].value, "12 Main Street Lahore")
    def test_masks_pakistani_mobile_number_with_typed_token(self):
        result = mask_sensitive_identifiers(
            "Find advocate with number 03245886954"
        )
        self.assertNotIn("03245886954", result.text)
        self.assertIn("__PHONE_1__", result.text)
        self.assertEqual(result.replacements["__PHONE_1__"].value, "03245886954")
        self.assertEqual(result.replacements["__PHONE_1__"].kind, "PHONE")

    def test_masks_international_mobile_number(self):
        result = mask_sensitive_identifiers(
            "Find advocate with number +92-324-5886954"
        )
        self.assertNotIn("+92-324-5886954", result.text)
        self.assertIn("__PHONE_1__", result.text)

    def test_masks_advocate_enrollment_number_case_insensitively(self):
        result = mask_sensitive_identifiers(
            "adv-001 is number ka advocate detail dekhao"
        )
        self.assertNotIn("adv-001", result.text.lower())
        self.assertIn("__ADVOCATE_ENROLLMENT_1__", result.text)
        identifier = result.replacements["__ADVOCATE_ENROLLMENT_1__"]
        self.assertEqual(identifier.kind, "ADVOCATE_ENROLLMENT")
        self.assertEqual(identifier.value, "ADV-001")

    def test_masks_numeric_id_when_explicitly_labelled_as_enrollment_number(self):
        result = mask_sensitive_identifiers(
            "Show advocates with enrollment number 12345"
        )
        self.assertNotIn("12345", result.text)
        self.assertIn("__ADVOCATE_ENROLLMENT_1__", result.text)
        identifier = result.replacements["__ADVOCATE_ENROLLMENT_1__"]
        self.assertEqual(identifier.kind, "ADVOCATE_ENROLLMENT")
        self.assertEqual(identifier.value, "12345")

    def test_masks_numeric_id_with_enrollment_no_abbreviation(self):
        result = mask_sensitive_identifiers("Find advocate enrolment no. 12345")
        self.assertNotIn("12345", result.text)
        self.assertIn("__ADVOCATE_ENROLLMENT_1__", result.text)

    def test_does_not_treat_unlabelled_numeric_value_as_enrollment_id(self):
        result = mask_sensitive_identifiers("Show records with value 12345")
        self.assertEqual(result.text, "Show records with value 12345")
        self.assertEqual(result.replacements, {})

    def test_routes_enrollment_number_to_exact_enrollment_field(self):
        masked = mask_sensitive_identifiers("adv-001 is number ka advocate detail dekhao")
        plan = self.make_plan(
            "__ADVOCATE_ENROLLMENT_1__",
            field="enrollment_number",
        )
        validate_sensitive_identifier_usage(plan, masked.replacements)
        restore_sensitive_identifiers(plan, masked.replacements)
        self.assertEqual(
            plan.result_tables[0].filters[0].field,
            "enrollment_number",
        )
        self.assertEqual(
            plan.result_tables[0].filters[0].value,
            "ADV-001",
        )

    def test_masks_cnic_with_and_without_hyphens(self):
        for cnic in ("35202-1234567-1", "3520212345671"):
            with self.subTest(cnic=cnic):
                result = mask_sensitive_identifiers(f"Search {cnic}")
                self.assertNotIn(cnic, result.text)
                self.assertIn("__CNIC_1__", result.text)

    def test_masks_email_address(self):
        result = mask_sensitive_identifiers("Find advocate with email samina@example.com")
        self.assertNotIn("samina@example.com", result.text)
        self.assertIn("__EMAIL_1__", result.text)
        self.assertEqual(result.replacements["__EMAIL_1__"].value, "samina@example.com")

    def test_masks_ntn_only_when_labelled(self):
        result = mask_sensitive_identifiers("Find advocate with NTN 1234567-8")
        self.assertNotIn("1234567-8", result.text)
        self.assertIn("__NTN_1__", result.text)
        self.assertEqual(result.replacements["__NTN_1__"].value, "1234567-8")

    def test_does_not_mask_unlabelled_seven_digit_number(self):
        result = mask_sensitive_identifiers("Find case number 1234567")
        self.assertEqual(result.text, "Find case number 1234567")
        self.assertEqual(result.replacements, {})

    def test_normalizes_urdu_digits_before_masking(self):
        result = mask_sensitive_identifiers("number ۰۳۰۰۱۲۳۴۵۶۷")
        self.assertIn("__PHONE_1__", result.text)
        self.assertNotIn("۰۳۰۰۱۲۳۴۵۶۷", result.text)
        self.assertEqual(result.replacements["__PHONE_1__"].value, "03001234567")

    def test_restores_original_value_only_after_plan_guard(self):
        masked = mask_sensitive_identifiers("Find advocate with number 03245886954")
        plan = self.make_plan("__PHONE_1__")
        validate_sensitive_identifier_usage(plan, masked.replacements)
        restore_sensitive_identifiers(plan, masked.replacements)
        self.assertEqual(plan.result_tables[0].filters[0].value, "03245886954")

    def test_restores_multiple_values_inside_in_list(self):
        masked = mask_sensitive_identifiers(
            "Find numbers 03245886954 and 03001234567"
        )
        plan = self.make_plan(
            ["__PHONE_1__", "__PHONE_2__"],
            operator="in",
        )
        validate_sensitive_identifier_usage(plan, masked.replacements)
        restore_sensitive_identifiers(plan, masked.replacements)
        self.assertEqual(
            plan.result_tables[0].filters[0].value,
            ["03245886954", "03001234567"],
        )

    def test_rejects_identifier_in_wrong_field(self):
        masked = mask_sensitive_identifiers("Find advocate with number 03245886954")
        plan = self.make_plan("__PHONE_1__", field="name")
        with self.assertRaisesRegex(ValueError, "must use the verified field"):
            validate_sensitive_identifier_usage(plan, masked.replacements)

    def test_rejects_missing_identifier(self):
        masked = mask_sensitive_identifiers("Find advocate with number 03245886954")
        plan = self.make_plan("Ahmed Ali")
        with self.assertRaisesRegex(ValueError, "could not safely map"):
            validate_sensitive_identifier_usage(plan, masked.replacements)

    def test_routes_cnic_to_verified_advocate_field(self):
        masked = mask_sensitive_identifiers("Search advocate CNIC 35202-1234567-1")
        plan = self.make_plan("__CNIC_1__", field="cnic")
        with patch("app.security.identifier_registry.settings") as config:
            config.database_type = "oracle"
            validate_sensitive_identifier_usage(plan, masked.replacements)
        self.assertEqual(plan.result_tables[0].filters[0].field, "cnic")

    def test_masks_ip_address_before_llm_processing(self):
        result = mask_sensitive_identifiers(
            "Find case with IP address 192.168.0.185"
        )
        self.assertNotIn("192.168.0.185", result.text)
        self.assertIn("__IP_ADDRESS_1__", result.text)
        self.assertEqual(
            result.replacements["__IP_ADDRESS_1__"].value,
            "192.168.0.185",
        )

    def test_masks_labelled_bank_account_number(self):
        result = mask_sensitive_identifiers(
            "Find advocate with bank account number 1234567890123456"
        )
        self.assertNotIn("1234567890123456", result.text)
        self.assertIn("__BANK_ACCOUNT_1__", result.text)
        self.assertEqual(
            result.replacements["__BANK_ACCOUNT_1__"].value,
            "1234567890123456",
        )

    def test_masks_pakistani_iban_without_label(self):
        iban = "PK36SCBL0000001123456702"
        result = mask_sensitive_identifiers(f"Find advocate {iban}")
        self.assertNotIn(iban, result.text)
        self.assertIn("__BANK_ACCOUNT_1__", result.text)

    def test_routes_bank_account_to_verified_advocate_field(self):
        masked = mask_sensitive_identifiers(
            "Find advocate with bank account number 1234567890123456"
        )
        plan = self.make_plan(
            "__BANK_ACCOUNT_1__",
            field="bank_account_no",
        )
        with patch("app.security.identifier_registry.settings") as config:
            config.database_type = "oracle"
            validate_sensitive_identifier_usage(plan, masked.replacements)
        self.assertEqual(
            plan.result_tables[0].filters[0].field,
            "bank_account_no",
        )

    def test_rejects_token_embedded_in_other_text(self):
        masked = mask_sensitive_identifiers("Find advocate with number 03245886954")
        plan = self.make_plan("__PHONE_1__ extra")
        with self.assertRaisesRegex(ValueError, "altered or combined"):
            validate_sensitive_identifier_usage(plan, masked.replacements)


if __name__ == "__main__":
    unittest.main()
