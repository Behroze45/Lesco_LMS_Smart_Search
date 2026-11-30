
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EntityType = Literal["case", "advocate", "consumer"]

FilterOperator = Literal[
    "equals",
    "not_equals",
    "contains",
    "starts_with",
    "greater_than",
    "less_than",
    "greater_or_equal",
    "less_or_equal",
    "in",
    "is_empty",
    "is_not_empty"
]

SortDirection = Literal["asc", "desc"]


class StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilterCondition(StrictBaseModel):
    entity: EntityType
    field: str
    operator: FilterOperator
    value: (
        str
        | int
        | float
        | bool
        | list[str | int | float]
        | None
    ) = None


class FieldReference(StrictBaseModel):
    entity: EntityType
    field: str


class ResultTablePlan(StrictBaseModel):
    title: str
    base_entity: EntityType
    columns: list[FieldReference]

    @model_validator(mode="after")
    def validate_columns(self):
        if not self.columns:
            raise ValueError("Every result table must have at least one column")

        column_keys = [
            (column.entity, column.field)
            for column in self.columns
        ]

        if len(column_keys) != len(set(column_keys)):
            raise ValueError("Duplicate columns are not allowed")

        return self


class SortCondition(StrictBaseModel):
    entity: EntityType
    field: str
    direction: SortDirection = "asc"


class SearchPlan(StrictBaseModel):
    operation: Literal["search", "database_overview"] = "search"

    primary_entity: EntityType | None = None

    filters: list[FilterCondition] = Field(default_factory=list)

    result_tables: list[ResultTablePlan] = Field(default_factory=list)

    sort_by: list[SortCondition] = Field(default_factory=list)

    limit: int = Field(default=100, ge=1, le=500)

    explanation: str

    @model_validator(mode="after")
    def validate_search_plan(self):

        if self.operation == "search":
            if self.primary_entity is None:
                raise ValueError(
                    "Primary entity is required for normal search"
                )

            if not self.result_tables:
                raise ValueError(
                    "At least one result table is required"
                )

        elif self.operation == "database_overview":
            if self.filters or self.sort_by:
                raise ValueError(
                    "Database overview does not accept filters or sorting"
                )

            if self.result_tables:
                raise ValueError(
                    "Database overview does not require result tables"
                )

        return self


class SearchResultTable(BaseModel):
    columns: list[str]

    rows: list[dict[str, str]]

    @model_validator(mode="after")
    def validate_rows(self):

        if len(self.columns) != len(set(self.columns)):
            raise ValueError("Duplicate table columns are not allowed")

        for row in self.rows:
            if set(row.keys()) != set(self.columns):
                raise ValueError(
                    "Table row columns do not match table headers"
                )

        return self
