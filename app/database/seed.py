from datetime import date

from app.core.config import settings
from app.database.connection import Base, SessionLocal, engine
from app.database.models import Advocate, Case, Consumer


def create_database():
    """Create and additively seed a clearly synthetic LMS development dataset."""
    if settings.database_type != "sqlite":
        raise RuntimeError(
            "Synthetic development seed data is restricted to SQLite; "
            "refusing to create or modify tables in Oracle."
        )
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # Every row has a stable business key. Existing rows are preserved;
        # rerunning this script adds only missing sample records.
        advocate_specs = [
            ("Ahmed Ali", "ADV-001", "03001234567"),
            ("Muhammad Usman", "ADV-002", "03011234567"),
            ("Sara Khan", "ADV-003", "03021234567"),
            ("Usman Khan", "ADV-004", "03031234567"),
            ("Ahmed Ali", "ADV-005", None),  # Deliberate same-name record
            ("Muhammad Ahmed", "ADV-006", "03051234567"),
            ("Ayesha Malik", "ADV-007", "03061234567"),
            ("Ali Raza", "ADV-008", "03071234567"),
            ("Sara Khan", "ADV-009", None),  # Deliberate same-name record
            ("Hassan Raza", "ADV-010", "03091234567"),
            ("Fatima Noor", "ADV-011", "03101234567"),
            ("Usman Ahmed", "ADV-012", "03111234567"),
            ("Muhammad Usman", "ADV-013", None),  # Deliberate same-name record
            ("Zainab Ali", "ADV-014", "03131234567"),
            ("O'Brien Khan", "ADV-015", "03141234567"),
        ]

        advocates_by_enrollment = {}
        for name, enrollment, contact in advocate_specs:
            advocate = db.query(Advocate).filter_by(
                enrollment_number=enrollment
            ).one_or_none()
            if advocate is None:
                advocate = Advocate(
                    name=name,
                    enrollment_number=enrollment,
                    contact=contact,
                )
                db.add(advocate)
                db.flush()
            advocates_by_enrollment[enrollment] = advocate

        consumer_specs = [
            ("12345678901234", "Ali Raza", "Unpaid", 25000, 12540),
            ("23456789012345", "Usman Ahmed", "Paid", 0, 8430),
            ("34567890123456", "Fatima Noor", "Unpaid", 18500, 15670),
            ("45678901234567", "Hassan Malik", "Overdue", 42000, 19850),
            ("56789012345678", "Ayesha Tariq", "Paid", 0, 9670),
            ("67890123456789", "Ahmed Ali", "Unpaid", 12500, 11200),
            ("78901234567890", "Ahmed Ali", "Overdue", 63500, 22410),
            ("89012345678901", "Sara Khan", "Paid", 0, 7310),
            ("90123456789012", "Muhammad Usman", "Unpaid", 9800, 14320),
            ("11223344556677", "Ali Raza", "Overdue", 51000, 28750),
            ("22334455667788", "Ayesha Malik", "Unpaid", 7400, 9050),
            ("33445566778899", "Hassan Raza", "Paid", 0, 16200),
            ("44556677889900", "Fatima Noor", "Overdue", 31800, 19300),
            ("55667788990011", "Zainab Ali", "Unpaid", 2200, 6540),
            ("66778899001122", "O'Brien Khan", "Paid", 0, 11900),
            # Deliberate NULL values for consumer missing-data search tests.
            ("77889900112233", "Ahmed Ali", None, None, None),
            ("88990011223344", "Sara Khan", "Unpaid", 14500, None),
            ("99001122334455", "Muhammad Usman", None, 0, 15420),
        ]

        for reference, name, status, amount, reading in consumer_specs:
            exists = db.query(Consumer).filter_by(
                reference_number=reference
            ).first()
            if exists is None:
                db.add(Consumer(
                    reference_number=reference,
                    consumer_name=name,
                    billing_status=status,
                    outstanding_amount=amount,
                    meter_reading=reading,
                ))

        case_specs = [
            ("LESCO-2025-001", "Electricity Billing Dispute", "Civil", "Pending",
             "Lahore High Court", date(2025, 1, 10), date(2026, 12, 5), "ADV-001"),
            ("LESCO-2025-002", "Illegal Electricity Connection", "Criminal", "Decided",
             "District Court Lahore", date(2025, 2, 15), None, "ADV-002"),
            ("LESCO-2025-003", "Recovery of Outstanding Dues", "Civil", "Pending",
             "Civil Court Lahore", date(2025, 4, 20), date(2026, 12, 10), "ADV-003"),
            ("LESCO-2025-004", "Employee Service Matter", "Service", "Under Review",
             "Labour Court Lahore", date(2025, 6, 5), date(2026, 12, 15), "ADV-001"),
            ("LESCO-2025-005", "Electricity Theft Complaint", "Criminal", "Pending",
             "District Court Sheikhupura", date(2025, 8, 12), date(2026, 12, 20), "ADV-002"),
            ("LESCO-2025-006", "Meter Accuracy Dispute", "Civil", "Under Review",
             "Consumer Court Lahore", date(2025, 9, 3), date(2027, 1, 8), "ADV-005"),
            ("LESCO-2025-007", "Contractual Service Appeal", "Service", "Pending",
             "Labour Court Lahore", date(2025, 10, 14), date(2027, 1, 12), "ADV-006"),
            ("LESCO-2025-008", "Recovery Proceedings", "Civil", "Decided",
             "Civil Court Kasur", date(2025, 11, 2), None, "ADV-007"),
            ("LESCO-2026-001", "Incorrect Billing Complaint", "Civil", "Pending",
             "Consumer Court Lahore", date(2026, 1, 9), date(2027, 1, 18), "ADV-008"),
            ("LESCO-2026-002", "Employment Disciplinary Appeal", "Service", "Under Review",
             "Labour Court Sheikhupura", date(2026, 2, 11), date(2027, 2, 2), "ADV-009"),
            ("LESCO-2026-003", "Electricity Theft Matter", "Criminal", "Pending",
             "District Court Lahore", date(2026, 3, 7), date(2027, 2, 9), "ADV-010"),
            ("LESCO-2026-004", "Outstanding Dues Recovery", "Civil", "Decided",
             "Civil Court Lahore", date(2026, 4, 16), None, "ADV-011"),
            ("LESCO-2026-005", "Connection Disconnection Appeal", "Civil", "Pending",
             "Lahore High Court", date(2026, 5, 21), date(2027, 3, 3), "ADV-012"),
            ("LESCO-2026-006", "Employee Seniority Dispute", "Service", "Pending",
             "Service Tribunal Lahore", date(2026, 6, 18), date(2027, 3, 15), "ADV-013"),
            ("LESCO-2026-007", "Billing Assessment Review", "Civil", "Under Review",
             "Consumer Court Kasur", date(2026, 7, 4), date(2027, 4, 1), "ADV-014"),
        ]

        for (case_number, title, category, status, court, filed, hearing,
             enrollment) in case_specs:
            exists = db.query(Case).filter_by(case_number=case_number).first()
            if exists is None:
                db.add(Case(
                    case_number=case_number,
                    title=title,
                    category=category,
                    status=status,
                    court_name=court,
                    filing_date=filed,
                    next_hearing=hearing,
                    advocate_id=advocates_by_enrollment[enrollment].id,
                ))

        db.commit()
        print("Synthetic LMS sample data is ready (existing records preserved).")
        print(
            f"Advocates: {db.query(Advocate).count()} | "
            f"Consumers: {db.query(Consumer).count()} | "
            f"Cases: {db.query(Case).count()}"
        )

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    create_database()
