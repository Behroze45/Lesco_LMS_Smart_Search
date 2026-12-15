from types import SimpleNamespace

from app.llm import prompt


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
    assert "do not invent other relationships" in generated_prompt
