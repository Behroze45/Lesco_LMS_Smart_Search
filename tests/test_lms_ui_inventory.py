from scripts.capture_lms_ui_inventory import (
    _is_safe_same_origin,
    _normalise_url,
    _redact_url,
)


def test_normalise_url_preserves_hash_based_spa_routes():
    first = _normalise_url("https://lms.example/app/#/cases")
    second = _normalise_url("https://lms.example/app/#/advocates")

    assert first == "https://lms.example/app/#/cases"
    assert second == "https://lms.example/app/#/advocates"
    assert first != second


def test_normalise_url_removes_trailing_path_slash():
    assert _normalise_url("https://lms.example/app/") == "https://lms.example/app"


def test_ui_crawler_only_follows_same_origin_http_links():
    assert _is_safe_same_origin("https://lms.example/cases", "lms.example")
    assert not _is_safe_same_origin("https://other.example/cases", "lms.example")
    assert not _is_safe_same_origin("javascript:void(0)", "lms.example")


def test_ui_crawler_skips_destructive_or_export_routes():
    assert not _is_safe_same_origin("https://lms.example/logout", "lms.example")
    assert not _is_safe_same_origin("https://lms.example/cases/delete/7", "lms.example")
    assert not _is_safe_same_origin("https://lms.example/reports/export", "lms.example")
    assert _is_safe_same_origin("https://lms.example/cases/update/7", "lms.example")


def test_redact_url_removes_query_fragment_and_numeric_record_ids():
    assert _redact_url(
        "https://lms.example/app/case-details/65023?caseId=65023#documents"
    ) == "https://lms.example/app/case-details/{record}"



def test_inventory_captures_option_values_hidden_controls_tabs_and_dialogs():
    from pathlib import Path

    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "capture_lms_ui_inventory.py"
    ).read_text(encoding="utf-8")
    assert "option_values:" in script
    assert "value: clean(o.value)" in script
    assert "const formControls" in script
    assert "visible: visible(el)" in script
    assert "const tabs" in script
    assert "const dialogs" in script
    assert "form_controls: formControls" in script
    assert '"tabs", "dialogs"' in script
    assert "clean(el.value)" not in script
    assert '"start_url": _redact_url(start_url)' in script



def test_ui_crawler_skips_destructive_hash_router_routes():
    assert not _is_safe_same_origin(
        "https://lms.example/app/#/cases/delete/7", "lms.example"
    )
    assert not _is_safe_same_origin(
        "https://lms.example/app/#/reports/export", "lms.example"
    )
    assert _is_safe_same_origin(
        "https://lms.example/app/#/cases/7", "lms.example"
    )


def test_redact_url_preserves_safe_hash_route_and_redacts_record_ids():
    assert _redact_url(
        "https://lms.example/app/#/cases/65023?caseId=65023"
    ) == "https://lms.example/app/#/cases/{record}"



def test_inventory_captures_hidden_tab_grid_headers():
    from pathlib import Path

    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "capture_lms_ui_inventory.py"
    ).read_text(encoding="utf-8")
    assert "const hiddenTableHeaders" in script
    assert "const hiddenGridHeaders" in script
    assert "hidden_table_headers: hiddenTableHeaders" in script
    assert "hidden_grid_headers: hiddenGridHeaders" in script



def test_navigation_link_capture_preserves_hash_router_paths_without_queries():
    from pathlib import Path

    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "capture_lms_ui_inventory.py"
    ).read_text(encoding="utf-8")
    assert "const hashRoute = u.hash.startsWith('#/')" in script
    assert "u.hash = hashRoute" in script
    assert "u.search = ''" in script



def test_crawler_uses_real_record_routes_but_persists_redacted_navigation_links():
    from pathlib import Path

    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "capture_lms_ui_inventory.py"
    ).read_text(encoding="utf-8")
    assert "u.pathname = u.pathname.split" not in script
    assert "queue.append(target)" in script
    assert 'link["href"] = _redact_url(target)' in script
