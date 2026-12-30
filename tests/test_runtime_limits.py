import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.config import Settings
from app.search.schemas import FieldReference, ResultTablePlan, SearchPlan
from app.search.validator import validate_search_plan


def test_settings_load_configurable_query_limits():
    environment = {
        "APP_ENV": "test",
        "DATABASE_TYPE": "sqlite",
        "QUERY_DEFAULT_LIMIT": "25",
        "QUERY_MAX_LIMIT": "75",
        "QUERY_MAX_TABLES": "2",
    }
    with (
        patch.dict(os.environ, environment, clear=True),
        patch("app.core.config.load_dotenv"),
    ):
        settings = Settings.from_env()

    assert settings.query_default_limit == 25
    assert settings.query_max_limit == 75
    assert settings.query_max_tables == 2


@pytest.mark.parametrize(
    ("environment", "message"),
    [
        ({"QUERY_DEFAULT_LIMIT": "76", "QUERY_MAX_LIMIT": "75"},
         "QUERY_DEFAULT_LIMIT cannot exceed QUERY_MAX_LIMIT"),
        ({"QUERY_MAX_LIMIT": "501"},
         "hard ceiling of 500"),
        ({"QUERY_MAX_TABLES": "6"},
         "hard ceiling of 5"),
    ],
)
def test_settings_reject_limits_above_supported_bounds(environment, message):
    base_environment = {"APP_ENV": "test", "DATABASE_TYPE": "sqlite", **environment}
    with (
        patch.dict(os.environ, base_environment, clear=True),
        patch("app.core.config.load_dotenv"),
        pytest.raises(ValueError, match=message),
    ):
        Settings.from_env()


def make_plan(table_count=1, limit=10):
    table = ResultTablePlan(
        title="Advocates",
        base_entity="advocate",
        columns=[FieldReference(entity="advocate", field="name")],
        limit=limit,
    )
    return SearchPlan(
        operation="search",
        result_tables=[table.model_copy(deep=True) for _ in range(table_count)],
        explanation="Test configured search bounds.",
    )


def test_validator_enforces_configured_row_and_table_limits():
    configured = SimpleNamespace(query_max_limit=25, query_max_tables=2)
    with patch("app.search.validator.settings", configured):
        validate_search_plan(make_plan(table_count=2, limit=25))

        with pytest.raises(ValueError, match="between 1 and 25"):
            validate_search_plan(make_plan(limit=26))

        with pytest.raises(ValueError, match="between 1 and 2"):
            validate_search_plan(make_plan(table_count=3))


def test_planner_prompt_uses_configured_limits():
    from app.llm.prompt import build_prompt

    configured = SimpleNamespace(
        query_default_limit=30,
        query_max_limit=60,
        query_max_tables=3,
    )
    with patch("app.llm.prompt.settings", configured):
        prompt = build_prompt("show advocates")

    assert "Default limit: 30." in prompt
    assert "Maximum limit: 60." in prompt
    assert "Maximum 3 result tables." in prompt
    assert '"limit": 30' in prompt
    assert "Use only advocate fields and relationships defined by the active database schema." in prompt
