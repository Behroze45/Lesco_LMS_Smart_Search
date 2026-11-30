
from sqlalchemy.orm import Session

from app.database.models import Advocate, Case, Consumer
from app.search.schemas import SearchResultTable

# Only explicitly registered models are accessible.
REGISTERED_MODELS = {
    "cases": Case,
    "advocates": Advocate,
    "consumers": Consumer,
}


def get_table_overview(
    db: Session,
    limit: int = 100,
) -> list[dict]:
    """Retrieve records independently from registered database tables."""

    results = []

    for table_name, model in REGISTERED_MODELS.items():

        total_count = db.query(model).count()

        records = (
            db.query(model)
            .order_by(model.id.asc())
            .limit(limit)
            .all()
        )

        columns = [
            column.name
            for column in model.__table__.columns
        ]

        rows = []

        for record in records:
            row = {}

            for column in columns:
                value = getattr(record, column)

                row[column] = (
                    value.isoformat()
                    if value is not None and hasattr(value, "isoformat")
                    else str(value) if value is not None
                    else ""
                )

            rows.append(row)

        results.append({
            "title": f"{table_name.title()} Table",
            "table": SearchResultTable(
                columns=columns,
                rows=rows,
            ),
            "total_records": total_count,
            "shown_records": len(rows),
        })

    return results
