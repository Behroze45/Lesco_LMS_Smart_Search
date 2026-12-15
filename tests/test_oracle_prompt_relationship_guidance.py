from app.llm.prompt import build_prompt


def test_oracle_prompt_describes_only_live_approved_relationships(monkeypatch):
    monkeypatch.setattr("app.llm.prompt.settings.database_type", "oracle")

    prompt = build_prompt("pending cases and their advocates")

    assert "case to advocate" in prompt
    assert "LEFT OUTER JOIN" in prompt
    assert "case_proceeding" in prompt
    assert "separate parent-case and related-proceeding tables" in prompt
    assert "court_clerk_designation" in prompt
    assert "No cross-entity relationships are currently approved" not in prompt
    assert "do not invent other relationships" in prompt
