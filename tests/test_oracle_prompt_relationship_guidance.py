from types import SimpleNamespace

from app.llm import prompt


def test_oracle_prompt_keeps_advocate_panel_searches_independent(monkeypatch):
    monkeypatch.setattr(
        prompt,
        "settings",
        SimpleNamespace(
            database_type="oracle",
            query_default_limit=100,
            query_max_limit=500,
            query_max_tables=5,
        ),
    )

    generated_prompt = prompt.build_prompt("advocate details")

    assert "use advocate as the base_entity" in generated_prompt
    assert "search only advocate records" in generated_prompt
    assert "unless the user explicitly asks for" in generated_prompt
    assert "contact, CNIC, NTN, email, banking, document and fee fields" in generated_prompt
    assert "never send database result rows or field values to the LLM" in generated_prompt


def test_oracle_prompt_describes_only_live_approved_relationships(monkeypatch):
    monkeypatch.setattr(
        prompt,
        "settings",
        SimpleNamespace(
            database_type="oracle",
            query_default_limit=100,
            query_max_limit=500,
            query_max_tables=5,
        ),
    )

    generated_prompt = prompt.build_prompt("pending cases and their advocates")

    assert "case to advocate" in generated_prompt
    assert "LEFT OUTER JOIN" in generated_prompt
    assert "case_proceeding" in generated_prompt
    assert "separate parent-case and related-proceeding tables" in generated_prompt
    assert "court_clerk_designation" in generated_prompt
    assert "No cross-entity relationships are currently approved" not in generated_prompt
    assert "invent other relationships" in generated_prompt
    assert "consumer and party_office as independent searchable record types" in generated_prompt
    assert "Case-to-consumer and case-to-party_office are unvalidated candidate relationships" in generated_prompt
    assert "__CONSUMER_REFERENCE_n__ maps only to consumer.reference_number" in generated_prompt
    assert "__CONSUMER_PHONE_n__ maps only to consumer.contact_no" in generated_prompt
    assert "__CIBS_REFERENCE_n__ maps only to cibs_deferment.reference_number" in generated_prompt
    assert "__CONSUMER_ID_n__ maps only to consumer.customer_id" in generated_prompt
    assert "__CIBS_CUSTOMER_ID_n__ maps only to cibs_deferment.customer_id" in generated_prompt
    assert "CIBS deferment/customer/user and withdrawal/parent-document relationships are unvalidated" in generated_prompt
    assert "CounselEngagements-to-Cases/Advocates and CaseApproval-to-Cases are also unvalidated" in generated_prompt
    assert "party_office_instruction" in generated_prompt
    assert "party_office_instruction-to-office_address relationship is also unvalidated" in generated_prompt
    assert "MultiOfcCases-to-Cases and MultiOfcCases-to-OfficeAddress are unvalidated candidate relationships" in generated_prompt
