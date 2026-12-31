
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    model_validator,
)

from app.core.config import settings

EntityType = Literal[
    "case",
    "advocate",
    "consumer",
    "case_proceeding",
    "direction_case",
    "tariff",
    "advocate_payment",
    "direction_case_action",
    "court_clerk",
    "court_clerk_designation",
    "court",
    "office",
    "office_address",
    "area_of_practice",
    "party_office",
    "party_office_instruction",
    "multi_office_case",
    "case_attachment",
    "document",
    "document_record",
    "legacy_document",
    "counsel_engagement",
    "case_approval",
    "decision",
    "case_status",
    "nature_of_case",
    "nature_of_dispute",
    "subdivision_hierarchy",
    "lms_user",
    "proceeding_case_status",
]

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
    "is_not_empty",
    "is_null",
    "is_not_null",
]

SortDirection = Literal["asc", "desc"]

FilterValue = (
    StrictStr
    | StrictInt
    | StrictFloat
    | StrictBool
    | list[StrictStr | StrictInt | StrictFloat]
    | None
)


class StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilterCondition(StrictBaseModel):
    entity: EntityType
    field: str
    operator: FilterOperator
    value: FilterValue = None


class FieldReference(StrictBaseModel):
    entity: EntityType
    field: str


class SortCondition(StrictBaseModel):
    entity: EntityType
    field: str
    direction: SortDirection = "asc"


class ResultTablePlan(StrictBaseModel):
    title: str
    base_entity: EntityType
    columns: list[FieldReference] = Field(max_length=120)

    # Every result table owns its own query conditions.
    filters: list[FilterCondition] = Field(default_factory=list, max_length=20)
    # Conditions in any_of are ORed together; filters remain ANDed.
    any_of: list[FilterCondition] = Field(default_factory=list, max_length=120)
    sort_by: list[SortCondition] = Field(default_factory=list, max_length=5)
    limit: StrictInt = Field(default=settings.query_default_limit, ge=1, le=500)

    @model_validator(mode="after")
    def validate_columns(self):
        if not self.columns:
            raise ValueError(
                "Every result table must have at least one column"
            )

        column_keys = [
            (column.entity, column.field)
            for column in self.columns
        ]

        if len(column_keys) != len(set(column_keys)):
            raise ValueError(
                "Duplicate columns are not allowed"
            )
        if len(self.filters) + len(self.any_of) > 120:
            raise ValueError(
                "A result table cannot contain more than 120 filter conditions"
            )

        return self


class SearchPlan(StrictBaseModel):
    operation: Literal["search"] = "search"

    result_tables: list[ResultTablePlan] = Field(
        min_length=1,
        max_length=5,
    )

    explanation: str = Field(
        min_length=1,
        max_length=300,
    )


class SearchResultTable(BaseModel):
    columns: list[str]
    rows: list[dict[str, str]]

    @model_validator(mode="after")
    def validate_rows(self):
        if len(self.columns) != len(set(self.columns)):
            raise ValueError(
                "Duplicate table columns are not allowed"
            )

        for row in self.rows:
            if set(row.keys()) != set(self.columns):
                raise ValueError(
                    "Table row columns do not match table headers"
                )

        return self


class IntentResponse(StrictBaseModel):
    """Structured conversational outcome returned by the LMS intent planner."""

    action: Literal["search", "clarify", "reject"]
    search_plan: SearchPlan | None = None
    clarification_question: StrictStr | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def validate_action_payload(self):
        if self.action == "search":
            if self.search_plan is None:
                raise ValueError("Search action requires a search_plan")
            # A search response may also carry a contextual clarification
            # candidate. Python decides whether clarification is required.
        elif self.action == "clarify":
            if self.search_plan is not None or not self.clarification_question:
                raise ValueError("Clarify action requires a clarification question only")
        elif self.action == "reject" and (
            self.search_plan is not None
            or self.clarification_question is not None
        ):
            raise ValueError(
                "Reject action cannot include a search plan or question"
            )
        return self
