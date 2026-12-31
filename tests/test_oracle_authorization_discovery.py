from scripts.discover_oracle_authorization_schema import (
    BSS_SPATIE_CORE_TABLES,
    classify_authorization_schema,
)


def test_bss_spatie_schema_requires_complete_core_tables():
    result = classify_authorization_schema(
        tuple(name.upper() for name in BSS_SPATIE_CORE_TABLES)
    )
    assert result["bss_spatie_candidate"] is True
    assert result["legacy_lms_candidate"] is False
    assert result["bss_missing_core_tables"] == []


def test_legacy_lms_users_designation_menu_tables_are_not_bss_auth():
    result = classify_authorization_schema(
        ["Users", "Designation", "Menu_Role", "Menu"]
    )
    assert result["legacy_lms_candidate"] is True
    assert result["bss_spatie_candidate"] is False
    assert "roles" in result["bss_missing_core_tables"]
    assert "model_has_roles" in result["bss_missing_core_tables"]


def test_partial_bss_tables_do_not_qualify_as_complete_auth_schema():
    result = classify_authorization_schema(
        ["USERS", "ROLES", "PERMISSIONS", "MODEL_HAS_ROLES"]
    )
    assert result["bss_spatie_candidate"] is False
    assert result["bss_missing_core_tables"] == ["role_has_permissions"]


def test_optional_bss_tables_are_reported_without_being_required():
    result = classify_authorization_schema(
        list(BSS_SPATIE_CORE_TABLES)
        + ["MODEL_HAS_PERMISSIONS", "PERSONAL_ACCESS_TOKENS"]
    )
    assert result["bss_spatie_candidate"] is True
    assert set(result["bss_optional_tables"]) == {
        "model_has_permissions",
        "personal_access_tokens",
    }
