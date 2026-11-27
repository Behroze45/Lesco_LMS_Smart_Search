
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SearchIntent(BaseModel):

    entity: Literal["case", "advocate", "consumer"]

    filters: dict = Field(default_factory=dict)

    response_mode: Literal["all", "selected"] = "all"

    response_fields: list[str] = Field(default_factory=list)

    explanation: str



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
