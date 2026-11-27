
from datetime import date

from app.database.connection import Base, SessionLocal, engine
from app.database.models import Advocate, Case, Consumer


def create_database():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    try:
        # Avoid inserting duplicate sample records
        if db.query(Advocate).first():
            print("Sample data already exists.")
            return

        # -------------------------
        # ADVOCATES
        # -------------------------
        advocates = [
            Advocate(
                name="Ahmed Ali",
                enrollment_number="ADV-001",
                contact="03001234567"
            ),
            Advocate(
                name="Muhammad Usman",
                enrollment_number="ADV-002",
                contact="03011234567"
            ),
            Advocate(
                name="Sara Khan",
                enrollment_number="ADV-003",
                contact="03021234567"
            ),
        ]

        db.add_all(advocates)
        db.flush()

        # -------------------------
        # CASES
        # -------------------------
        cases = [
            Case(
                case_number="LESCO-2025-001",
                title="Electricity Billing Dispute",
                category="Civil",
                status="Pending",
                court_name="Lahore High Court",
                filing_date=date(2025, 1, 10),
                next_hearing=date(2026, 12, 5),
                advocate_id=advocates[0].id
            ),
            Case(
                case_number="LESCO-2025-002",
                title="Illegal Electricity Connection",
                category="Criminal",
                status="Decided",
                court_name="District Court Lahore",
                filing_date=date(2025, 2, 15),
                next_hearing=None,
                advocate_id=advocates[1].id
            ),
            Case(
                case_number="LESCO-2025-003",
                title="Recovery of Outstanding Dues",
                category="Civil",
                status="Pending",
                court_name="Civil Court Lahore",
                filing_date=date(2025, 4, 20),
                next_hearing=date(2026, 12, 10),
                advocate_id=advocates[2].id
            ),
            Case(
                case_number="LESCO-2025-004",
                title="Employee Service Matter",
                category="Service",
                status="Under Review",
                court_name="Labour Court Lahore",
                filing_date=date(2025, 6, 5),
                next_hearing=date(2026, 12, 15),
                advocate_id=advocates[0].id
            ),
            Case(
                case_number="LESCO-2025-005",
                title="Electricity Theft Complaint",
                category="Criminal",
                status="Pending",
                court_name="District Court Sheikhupura",
                filing_date=date(2025, 8, 12),
                next_hearing=date(2026, 12, 20),
                advocate_id=advocates[1].id
            ),
        ]

        db.add_all(cases)

        # -------------------------
        # CONSUMERS
        # -------------------------
        consumers = [
            Consumer(
                reference_number="12345678901234",
                consumer_name="Ali Raza",
                billing_status="Unpaid",
                outstanding_amount=25000,
                meter_reading=12540
            ),
            Consumer(
                reference_number="23456789012345",
                consumer_name="Usman Ahmed",
                billing_status="Paid",
                outstanding_amount=0,
                meter_reading=8430
            ),
            Consumer(
                reference_number="34567890123456",
                consumer_name="Fatima Noor",
                billing_status="Unpaid",
                outstanding_amount=18500,
                meter_reading=15670
            ),
            Consumer(
                reference_number="45678901234567",
                consumer_name="Hassan Malik",
                billing_status="Overdue",
                outstanding_amount=42000,
                meter_reading=19850
            ),
            Consumer(
                reference_number="56789012345678",
                consumer_name="Ayesha Tariq",
                billing_status="Paid",
                outstanding_amount=0,
                meter_reading=9670
            ),
        ]

        db.add_all(consumers)
        db.commit()

        print("Sample LMS data inserted successfully!")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_database()
