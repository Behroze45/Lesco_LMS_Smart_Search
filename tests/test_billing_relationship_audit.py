"""Regression tests for read-only billing relationship audit construction."""

import unittest

from scripts.validate_oracle_billing_relationships import (
    CANDIDATE_KEYS,
    REFERENCES,
)


class BillingRelationshipAuditTests(unittest.TestCase):
    def test_required_column_inventory_retains_all_candidate_columns(self):
        required_columns: dict[str, set[str]] = {}
        for table_name, column_name in CANDIDATE_KEYS:
            required_columns.setdefault(table_name, set()).add(column_name)
        for source, source_column, target, target_column in REFERENCES:
            required_columns.setdefault(source, set()).add(source_column)
            required_columns.setdefault(target, set()).add(target_column)

        self.assertEqual(
            required_columns["query_file_information"],
            {"case_id", "reference_no"},
        )
        self.assertEqual(
            required_columns["Cases"],
            {"CustomerId", "ReferenceNo", "CaseId"},
        )
        self.assertIn("referenceno", required_columns["tbl_customers"])
        self.assertIn("parent_doc_id", required_columns["tbl_cibs_defer_withdrawals"])
        self.assertIn("ou_id", required_columns["tbl_cibs_deferments"])


if __name__ == "__main__":
    unittest.main()
