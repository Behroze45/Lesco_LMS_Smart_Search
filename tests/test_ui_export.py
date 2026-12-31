import pandas as pd
import pytest

from app.ui.export import escape_spreadsheet_cell, safe_export_frame


@pytest.mark.parametrize(
    "value",
    [
        "=HYPERLINK(\"https://example.invalid\",\"open\")",
        "+cmd|' /C calc'!A0",
        "-1+1",
        "@SUM(A1:A2)",
        "  =1+1",
        "\t=1+1",
        "\r=1+1",
    ],
)
def test_spreadsheet_formula_leading_text_is_escaped(value):
    assert escape_spreadsheet_cell(value) == "'" + value


@pytest.mark.parametrize("value", ["ordinary text", "  ordinary", "", None, 123, -123, 1.5])
def test_safe_spreadsheet_values_remain_unchanged(value):
    assert escape_spreadsheet_cell(value) == value


def test_safe_export_frame_escapes_text_without_mutating_source():
    source = pd.DataFrame({
        "Case Title": ["=1+1", "Normal case"],
        "Amount": [-100, 200],
    })
    exported = safe_export_frame(source)

    assert exported.loc[0, "Case Title"] == "'=1+1"
    assert exported.loc[1, "Case Title"] == "Normal case"
    assert exported.loc[0, "Amount"] == -100
    assert source.loc[0, "Case Title"] == "=1+1"


def test_safe_export_frame_requires_dataframe():
    with pytest.raises(TypeError, match="pandas DataFrame"):
        safe_export_frame([{"case": "=1+1"}])
