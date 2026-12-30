"""Regression tests for read-only billing relationship audit construction."""

import unittest

from sqlalchemy import Column, Integer, MetaData, Table, create_engine

from scripts.validate_oracle_billing_relationships import (
    _key_metrics,
    _reference_metrics,
    _required_columns,
)


class BillingRelationshipAuditTests(unittest.TestCase):
    def test_candidate_key_metrics_report_nulls_and_duplicate_excess(self):
        engine = create_engine("sqlite:///:memory:")
        metadata = MetaData()
        sample = Table(
            "sample",
            metadata,
            Column("candidate_key", Integer, nullable=True),
        )
        metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(
                sample.insert(),
                [
                    {"candidate_key": 1},
                    {"candidate_key": 1},
                    {"candidate_key": 2},
                    {"candidate_key": None},
                ],
            )
            self.assertEqual(
                _key_metrics(connection, sample, "candidate_key"),
                (1, 1, 1),
            )
        engine.dispose()

    def test_reference_metrics_report_null_source_rows(self):
        engine = create_engine("sqlite:///:memory:")
        metadata = MetaData()
        source = Table(
            "source",
            metadata,
            Column("target_key", Integer, nullable=True),
        )
        target = Table(
            "target",
            metadata,
            Column("target_key", Integer, nullable=True),
        )
        metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(
                source.insert(),
                [{"target_key": 1}, {"target_key": 99}, {"target_key": None}],
            )
            connection.execute(
                target.insert(),
                [{"target_key": 1}, {"target_key": 1}, {"target_key": None}],
            )
            self.assertEqual(
                _reference_metrics(
                    connection, source, "target_key", target, "target_key"
                ),
                (1, 2, 1, (1, 1, 1)),
            )
        engine.dispose()

    def test_required_column_inventory_retains_all_candidate_columns(self):
        required_columns = _required_columns()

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
