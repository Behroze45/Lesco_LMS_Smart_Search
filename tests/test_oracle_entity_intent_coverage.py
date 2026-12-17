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


def test_oracle_prompt_describes_new_entities_without_inventing_joins():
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

    for entity in (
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
    ):
        assert entity in prompt

    assert "there is no approved direct relationship from PARTYOFFICES" in prompt
    assert "Advocate Efficiency Report is an explicitly captured advocate report" in prompt
    assert "Do not invent Station labels, Total/Win/Loss counts" in prompt
    assert "Daily Diary is an explicitly captured LMS screen" in prompt
    assert "Pending Cases is an explicitly captured LMS report" in prompt
    assert "verified CaseStatus lookup label 'Pending'" in prompt
    assert "Retrieve Subdivision, Division, Circle and Region names" in prompt
    assert "approved case-to-subdivision_hierarchy LEFT OUTER relationship" in prompt
    assert "Court name remains unresolved" in prompt
    assert "Decided Cases is an explicitly captured LMS screen" in prompt
    assert "Initiated Cases is an explicitly captured LMS report" in prompt
    assert "Do not invent Court-name, Counsel Engaged, Division, Circle or Region mappings" in prompt
    assert "Unattended Cases is an explicitly captured LMS report" in prompt
    assert "Court Clerk Report is an explicitly captured report with UI columns" in prompt
    assert "USER NAME is currently only UserIdRef" in prompt
    assert "Do not infer what makes a case unattended" in prompt
    assert "Do not infer a decided-status filter or numeric status code" in prompt
    assert "Use case_proceeding as the base entity" in prompt
    assert "Do not invent Court, Party Office, Circle, Division or Sub-Division joins" in prompt
    assert "never combine or attribute instruction rows to a Party Office" in prompt
    assert "Party Office Instructions may be combined with Party Offices" not in prompt
    assert "Do not infer CaseId joins" in prompt
    assert "Do not treat the existence of a document table as proof" in prompt
    assert "These mappings do NOT prove separate LMS UI modules" in prompt
    assert "Do not invent screens or promote supporting tables" in prompt
    assert "Preserve every field exposed by the captured LMS UI" in prompt
    assert "captured UI does expose Party Offices and Add Court" in prompt
    assert "party_office and court may be base entities" in prompt
    assert "direction_case_action and court_clerk_designation are supporting" in prompt
    assert "unless a captured UI screen explicitly exposes them" in prompt
    assert "Keep technical audit fields out of ordinary directory results" not in prompt
    assert "Consumer Profile Search is an explicitly captured LMS screen" in prompt
    assert "only customer_id and reference_number are filterable" in prompt
    assert "Do not infer any consumer-to-case relationship" in prompt
