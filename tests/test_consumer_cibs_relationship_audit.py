"""Regression tests for read-only consumer/CIBS relationship audit metrics."""

from sqlalchemy import Column, Integer, MetaData, Table, create_engine

from scripts.validate_oracle_consumer_cibs import _key_metrics, _reference_metrics


def test_reference_metrics_do_not_multiply_source_rows_for_duplicate_targets():
    engine = create_engine("sqlite:///:memory:")
    metadata = MetaData()
    source = Table(
        "source",
        metadata,
        Column("customer_id", Integer, nullable=True),
    )
    target = Table(
        "target",
        metadata,
        Column("customer_id", Integer, nullable=True),
    )
    metadata.create_all(engine)

    with engine.begin() as connection:
        connection.execute(
            source.insert(),
            [
                {"customer_id": 1},
                {"customer_id": 99},
                {"customer_id": 2},
                {"customer_id": None},
            ],
        )
        connection.execute(
            target.insert(),
            [
                {"customer_id": 1},
                {"customer_id": 1},
                {"customer_id": None},
            ],
        )

        assert _reference_metrics(
            connection, source, "customer_id", target, "customer_id"
        ) == (1, 3, 1, (1, 1, 1))

    engine.dispose()


def test_candidate_key_metrics_report_nulls_and_duplicate_excess():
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
        assert _key_metrics(connection, sample, "candidate_key") == (1, 1, 1)

    engine.dispose()
