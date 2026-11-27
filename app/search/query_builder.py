
from sqlalchemy import extract

from app.database.models import Advocate, Case, Consumer


def search_records(db, intent):

    entity = intent.entity
    filters = intent.filters

    if entity == "case":

        query = db.query(Case)

        if "case_number" in filters:
            query = query.filter(
                Case.case_number == filters["case_number"]
            )

        if "title" in filters:
            query = query.filter(
                Case.title.ilike(f"%{filters['title']}%")
            )

        if "category" in filters:
            query = query.filter(
                Case.category.ilike(f"%{filters['category']}%")
            )

        if "status" in filters:
            query = query.filter(
                Case.status.ilike(f"%{filters['status']}%")
            )

        if "court_name" in filters:
            query = query.filter(
                Case.court_name.ilike(f"%{filters['court_name']}%")
            )

        if "advocate_name" in filters:
            query = query.join(Case.advocate).filter(
                Advocate.name.ilike(f"%{filters['advocate_name']}%")
            )

        if "hearing_month" in filters:
            query = query.filter(
                extract("month", Case.next_hearing)
                == filters["hearing_month"]
            )

        return query.limit(100).all()

    elif entity == "advocate":

        query = db.query(Advocate)

        if "name" in filters:
            query = query.filter(
                Advocate.name.ilike(f"%{filters['name']}%")
            )

        if "enrollment_number" in filters:
            query = query.filter(
                Advocate.enrollment_number == filters["enrollment_number"]
            )

        return query.limit(100).all()

    elif entity == "consumer":

        query = db.query(Consumer)

        if "reference_number" in filters:
            query = query.filter(
                Consumer.reference_number == filters["reference_number"]
            )

        if "consumer_name" in filters:
            query = query.filter(
                Consumer.consumer_name.ilike(f"%{filters['consumer_name']}%")
            )

        if "billing_status" in filters:
            query = query.filter(
                Consumer.billing_status.ilike(f"%{filters['billing_status']}%")
            )

        return query.limit(100).all()

    raise ValueError("Unsupported search category")
