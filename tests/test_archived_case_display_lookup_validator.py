from scripts.validate_oracle_archived_case_display_lookups import (
    LOOKUP_CANDIDATES,
    _quoted,
)


def test_archived_case_lookup_candidates_cover_screen_display_values():
    labels = {item[0] for item in LOOKUP_CANDIDATES}

    assert "Category from Cases.CaseStatusId" in labels
    assert "Case Status from latest CaseProceeding.CaseStatusId" in labels
    assert "Party Office name" in labels
    assert "Entered By username" in labels
    assert "Entered By name (alternate USERS table)" in labels


def test_archived_case_lookup_candidates_do_not_expose_password_columns():
    assert all(item[5] not in {"Password", "PASSWORD"} for item in LOOKUP_CANDIDATES)


def test_schema_table_quoting_uses_fixed_identifier_pair():
    assert _quoted("LMS", "PARTYOFFICES") == '"LMS"."PARTYOFFICES"'
