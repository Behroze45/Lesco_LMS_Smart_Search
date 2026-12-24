from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.llm.prompt import build_prompt
from app.search.entity_intent import mentioned_entity_types


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("party offices ki list dikhao", {"party_office"}),
        ("daily diary ki list dikhao", {"case_proceeding"}),
        ("Pending Cases dikhao", {"case"}),
        ("Initiated Cases dikhao", {"case"}),
        ("Decided Cases dikhao", {"case"}),
        ("Unattended Cases dikhao", {"case"}),
        ("Court Clerk Report dikhao", {"court_clerk"}),
        ("consumer profile reference no 01-11561-0126100", {"consumer"}),
        (
            "party office instructions dikhao",
            {"party_office_instruction"},
        ),
        ("multi office cases dikhao", {"multi_office_case"}),
        ("case attachments dikhao", {"case_attachment"}),
        ("document metadata dikhao", {"document"}),
        ("document records dikhao", {"document_record"}),
        ("legacy documents dikhao", {"legacy_document"}),
        ("counsel engagements dikhao", {"counsel_engagement"}),
        ("case approvals dikhao", {"case_approval"}),
        ("case decision records dikhao", {"decision"}),
        ("case statuses dikhao", {"case_status"}),
        ("nature of case dikhao", {"nature_of_case"}),
        ("nature of disputes dikhao", {"nature_of_dispute"}),
    ],
)
def test_detects_recently_integrated_oracle_entities(query, expected):
    with patch(
        "app.search.entity_intent.settings",
        SimpleNamespace(database_type="oracle"),
    ):
        assert mentioned_entity_types(query) == expected


def test_oracle_prompt_scopes_named_entity_and_approved_neighbors():
    with patch(
        "app.llm.prompt.settings",
        SimpleNamespace(
            database_type="oracle",
            query_default_limit=100,
            query_max_limit=500,
            query_max_tables=5,
        ),
    ):
        prompt = build_prompt("party office instructions dikhao")

    schema = prompt.split("DATABASE SCHEMA", 1)[1].split(
        "Never invent fields or relationships.", 1
    )[0]
    capabilities = prompt.split("QUERY CAPABILITIES", 1)[1].split(
        "SEARCH PLAN", 1
    )[0]

    assert "- party_office_instruction:" in schema
    assert "office_address" in capabilities
    assert "- party_office:" not in schema
    assert "consumer" not in schema
    assert "tariff" not in schema
    assert "Only these cross-entity relationships are approved" in prompt
    assert "invent other relationships" in prompt
    assert len(prompt) < 18000
