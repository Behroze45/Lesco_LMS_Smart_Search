
import unittest
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.connection import Base
from app.database.models import Advocate, Case, Consumer
from app.search.query_builder import execute_search_plan
from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
from app.search.validator import validate_search_plan


class TestQueryBuilder(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")

        Base.metadata.create_all(bind=self.engine)

        TestingSession = sessionmaker(bind=self.engine)
        self.db = TestingSession()

        # Advocates
        ahmed = Advocate(
            name="Ahmed Ali",
            enrollment_number="ADV-001",
            contact="03001234567",
        )

        sara = Advocate(
            name="Sara Khan",
            enrollment_number="ADV-003",
            contact="03021234567",
        )

        self.db.add_all([ahmed, sara])
        self.db.flush()

        # Cases
        self.db.add_all([
            Case(
                case_number="LESCO-2025-001",
                title="Electricity Billing Dispute",
                category="Civil",
                status="Pending",
                court_name="Lahore High Court",
                filing_date=date(2025, 1, 10),
                next_hearing=date(2026, 12, 5),
                advocate_id=ahmed.id,
            ),
            Case(
                case_number="LESCO-2025-002",
                title="Illegal Electricity Connection",
                category="Criminal",
                status="Decided",
                court_name="District Court Lahore",
                filing_date=date(2025, 2, 15),
                next_hearing=None,
                advocate_id=ahmed.id,
            ),
            Case(
                case_number="LESCO-2025-003",
                title="Recovery of Outstanding Dues",
                category="Civil",
                status="Pending",
                court_name="Civil Court Lahore",
                filing_date=date(2025, 4, 20),
                next_hearing=date(2026, 12, 10),
                advocate_id=sara.id,
            ),
        ])

        # Consumers
        self.db.add_all([
            Consumer(
                reference_number="12345678901234",
                consumer_name="Ali Raza",
                billing_status="Unpaid",
                outstanding_amount=25000,
                meter_reading=12540,
            ),
            Consumer(
                reference_number="23456789012345",
                consumer_name="Usman Ahmed",
                billing_status="Paid",
                outstanding_amount=0,
                meter_reading=8430,
            ),
        ])

        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def make_plan(
        self,
        primary_entity,
        base_entity,
        columns,
        filters=None,
    ):
        return SearchPlan(
            primary_entity=primary_entity,
            result_tables=[
                ResultTablePlan(
                    title="Test Results",
                    base_entity=base_entity,
                    columns=columns,
                )
            ],
            filters=filters or [],
            explanation="Automated test",
        )

    def test_all_cases(self):
        plan = self.make_plan(
            primary_entity="case",
            base_entity="case",
            columns=[
                FieldReference(
                    entity="case",
                    field="case_number",
                ),
            ],
        )

        results = execute_search_plan(self.db, plan)

        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 3)

    def test_pending_cases_filter(self):
        plan = self.make_plan(
            primary_entity="case",
            base_entity="case",
            columns=[
                FieldReference(
                    entity="case",
                    field="case_number",
                ),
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
                    value="Pending",
                ),
            ],
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)

        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 2)

        for row in rows:
            self.assertEqual(row["Case Status"], "Pending")

    def test_case_advocate_relationship(self):
        plan = self.make_plan(
            primary_entity="case",
            base_entity="case",
            columns=[
                FieldReference(
                    entity="case",
                    field="case_number",
                ),
                FieldReference(
                    entity="advocate",
                    field="name",
                ),
            ],
            filters=[
                FilterCondition(
                    entity="advocate",
                    field="name",
                    operator="equals",
                    value="Ahmed Ali",
                ),
            ],
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)

        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 2)

        for row in rows:
            self.assertEqual(row["Advocate Name"], "Ahmed Ali")

    def test_numeric_consumer_filter(self):
        plan = self.make_plan(
            primary_entity="consumer",
            base_entity="consumer",
            columns=[
                FieldReference(
                    entity="consumer",
                    field="reference_number",
                ),
                FieldReference(
                    entity="consumer",
                    field="outstanding_amount",
                ),
            ],
            filters=[
                FilterCondition(
                    entity="consumer",
                    field="outstanding_amount",
                    operator="greater_than",
                    value=20000,
                ),
            ],
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)

        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["Outstanding Amount"],
            "25000",
        )

    def test_unrelated_entity_filter_is_rejected(self):
        plan = self.make_plan(
            primary_entity="case",
            base_entity="case",
            columns=[
                FieldReference(
                    entity="case",
                    field="case_number",
                ),
            ],
            filters=[
                FilterCondition(
                    entity="consumer",
                    field="outstanding_amount",
                    operator="greater_than",
                    value=10000,
                ),
            ],
        )

        with self.assertRaises(ValueError):
            validate_search_plan(plan)


if __name__ == "__main__":
    unittest.main()
