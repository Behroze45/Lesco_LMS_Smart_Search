"""Run a privacy-conscious Playwright smoke test against the local Streamlit dashboard.

The script checks login and one natural-language search without printing result rows,
names, identifiers, or other business data.
"""

from __future__ import annotations

import argparse
import os
import sys


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8501")
    parser.add_argument("--query", default="advocates ki list dikhao")
    parser.add_argument("--timeout-seconds", type=int, default=180)
    return parser.parse_args()


def _classify_response(message, latest_text: str) -> str:
    """Classify the rendered assistant response without exposing its contents."""
    metric_labels = [
        label.casefold()
        for label in message.locator('[data-testid="stMetricLabel"]').all_inner_texts()
    ]
    if "result sets" in metric_labels and "records returned" in metric_labels:
        return "search_results"

    normalized = latest_text.casefold()
    if "no records found" in normalized:
        return "successful_empty_search"
    if "i can only search" in normalized:
        return "query_rejected"
    if "please clarify" in normalized or "clarify which" in normalized:
        return "clarification"
    if "search failed." in normalized:
        return "dashboard_error"

    alerts = message.locator('[data-testid="stAlert"]').all_inner_texts()
    alert_text = " ".join(alerts).casefold()
    if "no records found" in alert_text:
        return "successful_empty_search"
    if "i can only search" in alert_text:
        return "query_rejected"
    if "clarify" in alert_text or "which lms record" in alert_text:
        return "clarification"
    if alerts:
        return "dashboard_error"
    return "unclassified_response"


def main() -> int:
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(
            "Playwright is not installed in this environment. Run this optional "
            "browser test with: uv run --with playwright python -m "
            "scripts.test_dashboard_ui"
        )
        return 1

    args = _parse_args()
    username = os.getenv("LESCO_SMART_SEARCH_USERNAME", "admin")
    password = os.getenv("LESCO_SMART_SEARCH_PASSWORD", "admin123")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            response = page.goto(args.url, wait_until="domcontentloaded", timeout=30_000)
            if response is None or not response.ok:
                print("Dashboard is not reachable. Start Streamlit and retry.")
                return 1

            page.get_by_placeholder("Enter username").fill(username)
            page.get_by_placeholder("Enter password").fill(password)
            page.get_by_role("button", name="Sign in").click()
            page.get_by_placeholder(
                "Ask anything about LMS records..."
            ).wait_for(state="visible", timeout=30_000)

            query_box = page.get_by_placeholder("Ask anything about LMS records...")
            query_box.fill(args.query)
            query_box.press("Enter")

            page.wait_for_function(
                """() => {
                    const messages = document.querySelectorAll(
                        '[data-testid="stChatMessage"]'
                    );
                    const spinner = document.querySelector(
                        '[data-testid="stSpinner"]'
                    );
                    if (messages.length < 2 || spinner) return false;
                    const latest = messages[messages.length - 1].innerText || "";
                    return latest.trim().length > 0 && latest.trim() !== "pending";
                }""",
                timeout=args.timeout_seconds * 1000,
            )

            latest_message = page.locator('[data-testid="stChatMessage"]').last
            latest_text = latest_message.inner_text()
            category = _classify_response(latest_message, latest_text)

            metric_text = page.locator('[data-testid="stMetric"]').all_inner_texts()
            safe_metrics = [
                " ".join(item.split())
                for item in metric_text
                if "Result sets" in item or "Records returned" in item
            ]
            if category in {"search_results", "successful_empty_search"}:
                print(f"Dashboard UI: PASS ({category})")
                print(f"Query submitted: {args.query}")
                if safe_metrics:
                    print("Summary metrics: " + " | ".join(safe_metrics))
                return 0

            if category == "clarification":
                print(
                    "Dashboard UI: PASS (clarification displayed). "
                    "The browser flow works, but the query needs clarification."
                )
                return 2
            if category == "query_rejected":
                print(
                    "Dashboard UI: PASS (query rejection displayed). "
                    "Review the query wording or supported search scope."
                )
                return 2
            if category == "dashboard_error":
                print(
                    "Dashboard UI: PASS (response rendered), but the search "
                    "returned an application error. Error content was not copied "
                    "to the terminal."
                )
                return 2

            structure = latest_message.evaluate(
                """element => {
                    const testIds = Array.from(
                        element.querySelectorAll("[data-testid]")
                    ).map(node => node.getAttribute("data-testid"));
                    const uniqueTestIds = [...new Set(testIds)];
                    return {
                        textLength: (element.innerText || "").trim().length,
                        testIds: uniqueTestIds,
                        dataFrames: element.querySelectorAll(
                            '[data-testid="stDataFrame"]'
                        ).length,
                        metrics: element.querySelectorAll(
                            '[data-testid="stMetric"]'
                        ).length,
                        alerts: element.querySelectorAll(
                            '[data-testid="stAlert"]'
                        ).length,
                        tables: element.querySelectorAll("table").length,
                        images: element.querySelectorAll("img").length
                    };
                }"""
            )
            print(
                "Dashboard UI: response rendered but remains unclassified. "
                "Structural diagnostics (no response text or row data):"
            )
            print(f"Assistant text length: {structure['textLength']}")
            print(f"Rendered dataframes: {structure['dataFrames']}")
            print(f"Rendered metrics: {structure['metrics']}")
            print(f"Rendered alerts: {structure['alerts']}")
            print(f"Rendered HTML tables: {structure['tables']}")
            print(f"Rendered images: {structure['images']}")
            print("Rendered component types: " + ", ".join(structure["testIds"]))
            return 2
        except PlaywrightTimeoutError:
            print(
                "Dashboard smoke test timed out. Check the local dashboard, "
                "Oracle connectivity, and LLM provider configuration."
            )
            return 1
        finally:
            page.close()
            browser.close()


if __name__ == "__main__":
    sys.exit(main())
