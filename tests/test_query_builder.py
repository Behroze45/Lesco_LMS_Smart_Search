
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
    SortCondition,
)
from app.search.validator import validate_search_plan


class TestQueryBuilder(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)

        testing_session = sessionmaker(bind=self.engine)
        self.db = testing_session()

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

        no_case_advocate = Advocate(
            name="Usman Khan",
            enrollment_number="ADV-004",
            contact="03031234567",
        )

        second_ahmed = Advocate(
            name="Ahmed Ali",
            enrollment_number="ADV-005",
            contact=None,
        )

        self.db.add_all([
            ahmed,
            sara,
            no_case_advocate,
            second_ahmed,
        ])
        self.db.flush()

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
            Consumer(
                reference_number="67890123456789",
                consumer_name="Ahmed Ali",
                billing_status="Unpaid",
                outstanding_amount=12500,
                meter_reading=11200,
            ),
        ])

        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def make_table(
        self,
        title,
        base_entity,
        columns,
        filters=None,
        any_of=None,
        sort_by=None,
        limit=100,
    ):
        return ResultTablePlan(
            title=title,
            base_entity=base_entity,
            columns=columns,
            filters=filters or [],
            any_of=any_of or [],
            sort_by=sort_by or [],
            limit=limit,
        )

    def make_plan(self, *tables):
        return SearchPlan(
            operation="search",
            result_tables=list(tables),
            explanation="Automated test",
        )

    def test_case_number_prefix_search_is_allowed(self):
        plan = self.make_plan(
            self.make_table(
                title="All LESCO Cases",
                base_entity="case",
                columns=[
                    FieldReference(entity="case", field="case_number"),
                ],
                filters=[
                    FilterCondition(
                        entity="case",
                        field="case_number",
                        operator="starts_with",
                        value="LESCO-",
                    ),
                ],
            )
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 3)
        self.assertEqual(
            {row["Case Number"] for row in rows},
            {
                "LESCO-2025-001",
                "LESCO-2025-002",
                "LESCO-2025-003",
            },
        )

    def test_unfiltered_advocate_search_returns_all_advocates(self):
        plan = self.make_plan(
            self.make_table(
                title="All Advocates",
                base_entity="advocate",
                columns=[
                    FieldReference(entity="advocate", field="name"),
                    FieldReference(entity="advocate", field="enrollment_number"),
                ],
            )
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 4)
        self.assertEqual(
            {row["Advocate Name"] for row in rows},
            {"Ahmed Ali", "Sara Khan", "Usman Khan"},
        )

    def test_same_person_name_can_match_multiple_advocates(self):
        plan = self.make_plan(
            self.make_table(
                title="Advocates named Ahmed Ali",
                base_entity="advocate",
                columns=[
                    FieldReference(entity="advocate", field="name"),
                    FieldReference(entity="advocate", field="enrollment_number"),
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
        )
        validate_search_plan(plan)
        rows = execute_search_plan(self.db, plan)[0]["table"].rows
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row["Enrollment Number"] for row in rows},
            {"ADV-001", "ADV-005"},
        )

    def test_same_name_can_exist_in_advocate_and_consumer_entities(self):
        advocate_plan = self.make_plan(
            self.make_table(
                title="Ahmed Ali Advocates",
                base_entity="advocate",
                columns=[FieldReference(entity="advocate", field="enrollment_number")],
                filters=[
                    FilterCondition(
                        entity="advocate",
                        field="name",
                        operator="equals",
                        value="Ahmed Ali",
                    )
                ],
            )
        )
        consumer_plan = self.make_plan(
            self.make_table(
                title="Ahmed Ali Consumers",
                base_entity="consumer",
                columns=[FieldReference(entity="consumer", field="reference_number")],
                filters=[
                    FilterCondition(
                        entity="consumer",
                        field="consumer_name",
                        operator="equals",
                        value="Ahmed Ali",
                    )
                ],
            )
        )
        validate_search_plan(advocate_plan)
        validate_search_plan(consumer_plan)
        advocate_rows = execute_search_plan(self.db, advocate_plan)[0]["table"].rows
        consumer_rows = execute_search_plan(self.db, consumer_plan)[0]["table"].rows
        self.assertEqual(len(advocate_rows), 2)
        self.assertEqual(len(consumer_rows), 1)

    def test_pending_cases_filter(self):
        plan = self.make_plan(
            self.make_table(
                title="Pending Cases",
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
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 2)

        for row in rows:
            self.assertEqual(
                row["Case Status"],
                "Pending",
            )

    def test_case_advocate_relationship(self):
        plan = self.make_plan(
            self.make_table(
                title="Ahmed's Cases",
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
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 2)

        for row in rows:
            self.assertEqual(
                row["Advocate Name"],
                "Ahmed Ali",
            )

    def test_advocate_contact_exact_filter(self):
        plan = self.make_plan(
            self.make_table(
                title="Advocate by Contact",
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
                        value="03001234567",
                    ),
                ],
            )
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Advocate Name"], "Ahmed Ali")
        self.assertEqual(rows[0]["Contact"], "03001234567")

    def test_multiple_identifiers_match_one_advocate_once(self):
        plan = self.make_plan(
            self.make_table(
                title="Advocate Details",
                base_entity="advocate",
                columns=[
                    FieldReference(entity="advocate", field="name"),
                    FieldReference(entity="advocate", field="enrollment_number"),
                    FieldReference(entity="advocate", field="contact"),
                ],
            )
        )
        plan.result_tables[0].any_of = [
            FilterCondition(
                entity="advocate",
                field="enrollment_number",
                operator="equals",
                value="ADV-001",
            ),
            FilterCondition(
                entity="advocate",
                field="contact",
                operator="equals",
                value="03001234567",
            ),
        ]

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        # Both identifiers resolve to Ahmed, but the record appears once.
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Advocate Name"], "Ahmed Ali")
        self.assertEqual(rows[0]["Enrollment Number"], "ADV-001")

    def test_multiple_identifiers_can_match_different_advocates(self):
        plan = self.make_plan(
            self.make_table(
                title="Advocate Details",
                base_entity="advocate",
                columns=[
                    FieldReference(entity="advocate", field="name"),
                    FieldReference(entity="advocate", field="enrollment_number"),
                    FieldReference(entity="advocate", field="contact"),
                ],
            )
        )
        plan.result_tables[0].any_of = [
            FilterCondition(
                entity="advocate",
                field="enrollment_number",
                operator="equals",
                value="ADV-001",
            ),
            FilterCondition(
                entity="advocate",
                field="contact",
                operator="equals",
                value="03021234567",
            ),
        ]

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row["Advocate Name"] for row in rows},
            {"Ahmed Ali", "Sara Khan"},
        )

    def test_numeric_consumer_filter(self):
        plan = self.make_plan(
            self.make_table(
                title="High Outstanding Amount",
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
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["Outstanding Amount"],
            "25000",
        )

    def test_independent_result_tables(self):
        plan = self.make_plan(
            self.make_table(
                title="Khan Advocates",
                base_entity="advocate",
                columns=[
                    FieldReference(
                        entity="advocate",
                        field="name",
                    ),
                    FieldReference(
                        entity="advocate",
                        field="enrollment_number",
                    ),
                    FieldReference(
                        entity="advocate",
                        field="contact",
                    ),
                ],
                filters=[
                    FilterCondition(
                        entity="advocate",
                        field="name",
                        operator="contains",
                        value="Khan",
                    ),
                ],
            ),
            self.make_table(
                title="Civil Cases",
                base_entity="case",
                columns=[
                    FieldReference(
                        entity="case",
                        field="case_number",
                    ),
                    FieldReference(
                        entity="case",
                        field="category",
                    ),
                    FieldReference(
                        entity="case",
                        field="next_hearing",
                    ),
                ],
                filters=[
                    FilterCondition(
                        entity="case",
                        field="category",
                        operator="equals",
                        value="Civil",
                    ),
                ],
            ),
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)

        advocate_rows = results[0]["table"].rows
        civil_case_rows = results[1]["table"].rows

        # The advocate search remains independent of the case search.
        # Usman has no cases but must still be included by his name match.
        self.assertEqual(len(advocate_rows), 2)

        advocate_names = {
            row["Advocate Name"]
            for row in advocate_rows
        }

        self.assertEqual(
            advocate_names,
            {"Sara Khan", "Usman Khan"},
        )

        # The Civil filter applies only to the case table.
        self.assertEqual(len(civil_case_rows), 2)

        case_numbers = {
            row["Case Number"]
            for row in civil_case_rows
        }

        self.assertEqual(
            case_numbers,
            {"LESCO-2025-001", "LESCO-2025-003"},
        )

    def test_advocate_filtered_by_related_case(self):
        plan = self.make_plan(
            self.make_table(
                title="Advocates With Pending Cases",
                base_entity="advocate",
                columns=[
                    FieldReference(
                        entity="advocate",
                        field="name",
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
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        names = {
            row["Advocate Name"]
            for row in rows
        }

        self.assertEqual(
            names,
            {"Ahmed Ali", "Sara Khan"},
        )

    def test_result_limit_is_applied(self):
        plan = self.make_plan(
            self.make_table(
                title="Limited Advocates",
                base_entity="advocate",
                columns=[
                    FieldReference(
                        entity="advocate",
                        field="name",
                    ),
                ],
                filters=[
                    FilterCondition(
                        entity="advocate",
                        field="name",
                        operator="contains",
                        value="a",
                    ),
                ],
                limit=2,
            )
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)

        self.assertEqual(
            len(results[0]["table"].rows),
            2,
        )

    def test_sorting_is_applied(self):
        plan = self.make_plan(
            self.make_table(
                title="Cases By Hearing Date",
                base_entity="case",
                columns=[
                    FieldReference(
                        entity="case",
                        field="case_number",
                    ),
                    FieldReference(
                        entity="case",
                        field="next_hearing",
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
                sort_by=[
                    SortCondition(
                        entity="case",
                        field="next_hearing",
                        direction="desc",
                    ),
                ],
            )
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        rows = results[0]["table"].rows

        self.assertEqual(
            rows[0]["Case Number"],
            "LESCO-2025-003",
        )

    def test_unrelated_entity_filter_is_rejected(self):
        plan = self.make_plan(
            self.make_table(
                title="Cases",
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
        )

        with self.assertRaises(ValueError):
            validate_search_plan(plan)

    def test_invalid_field_is_rejected(self):
        plan = self.make_plan(
            self.make_table(
                title="Invalid",
                base_entity="case",
                columns=[
                    FieldReference(
                        entity="case",
                        field="password",
                    ),
                ],
            )
        )

        with self.assertRaises(ValueError):
            validate_search_plan(plan)


    def test_any_null_field_filter_uses_or_semantics(self):
        plan = self.make_plan(
            self.make_table(
                title="Advocates with NULL fields",
                base_entity="advocate",
                columns=[
                    FieldReference(entity="advocate", field="name"),
                    FieldReference(entity="advocate", field="enrollment_number"),
                    FieldReference(entity="advocate", field="contact"),
                ],
                any_of=[
                    FilterCondition(
                        entity="advocate",
                        field="name",
                        operator="is_null",
                        value=None,
                    ),
                    FilterCondition(
                        entity="advocate",
                        field="enrollment_number",
                        operator="is_null",
                        value=None,
                    ),
                    FilterCondition(
                        entity="advocate",
                        field="contact",
                        operator="is_null",
                        value=None,
                    ),
                ],
            )
        )

        validate_search_plan(plan)
        rows = execute_search_plan(self.db, plan)[0]["table"].rows
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Enrollment Number"], "ADV-005")
        self.assertEqual(rows[0]["Contact"], "")

    def test_is_null_works_for_numeric_and_date_fields(self):
        self.db.add(
            Consumer(
                reference_number="99999999999999",
                consumer_name="Missing Amount Consumer",
                billing_status="Unpaid",
                outstanding_amount=None,
                meter_reading=100,
            )
        )
        self.db.commit()

        plan = self.make_plan(
            self.make_table(
                title="Consumers with NULL amount",
                base_entity="consumer",
                columns=[
                    FieldReference(entity="consumer", field="reference_number"),
                    FieldReference(entity="consumer", field="outstanding_amount"),
                ],
                filters=[
                    FilterCondition(
                        entity="consumer",
                        field="outstanding_amount",
                        operator="is_null",
                        value=None,
                    )
                ],
            ),
            self.make_table(
                title="Cases with NULL hearing date",
                base_entity="case",
                columns=[
                    FieldReference(entity="case", field="case_number"),
                    FieldReference(entity="case", field="next_hearing"),
                ],
                filters=[
                    FilterCondition(
                        entity="case",
                        field="next_hearing",
                        operator="is_null",
                        value=None,
                    )
                ],
            ),
        )

        validate_search_plan(plan)
        results = execute_search_plan(self.db, plan)
        self.assertEqual(
            [row["Reference Number"] for row in results[0]["table"].rows],
            ["99999999999999"],
        )
        self.assertEqual(
            [row["Case Number"] for row in results[1]["table"].rows],
            ["LESCO-2025-002"],
        )



    def test_result_table_offset_returns_the_requested_server_side_page(self):
        plan = self.make_plan(
            self.make_table(
                title="Cases",
                base_entity="case",
                columns=[
                    FieldReference(entity="case", field="case_number"),
                ],
                sort_by=[
                    SortCondition(
                        entity="case", field="case_number", direction="asc"
                    )
                ],
                limit=1,
            )
        )

        first = execute_search_plan(self.db, plan)[0]["table"].rows
        second = execute_search_plan(
            self.db, plan, offsets={0: 1}
        )[0]["table"].rows

        self.assertEqual(first[0]["Case Number"], "LESCO-2025-001")
        self.assertEqual(second[0]["Case Number"], "LESCO-2025-002")

    def test_result_table_offsets_reject_invalid_indexes_and_values(self):
        plan = self.make_plan(
            self.make_table(
                title="Cases",
                base_entity="case",
                columns=[FieldReference(entity="case", field="case_number")],
            )
        )

        with self.assertRaisesRegex(ValueError, "non-negative"):
            execute_search_plan(self.db, plan, offsets={0: -1})
        with self.assertRaisesRegex(ValueError, "outside"):
            execute_search_plan(self.db, plan, offsets={1: 0})



if __name__ == "__main__":
    unittest.main()
