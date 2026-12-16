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

            latest = page.locator('[data-testid="stChatMessage"]').last.inner_text()
            if "Result sets" in latest:
                category = "search_results"
            elif "No records found" in latest:
                category = "successful_empty_search"
            elif "Please clarify" in latest or "clarify" in latest.casefold():
                category = "clarification"
            elif "I can only search" in latest:
                category = "query_rejected"
            else:
                print(
                    "Dashboard rendered a response, but it was not a recognized "
                    "search result. Inspect the local browser session; response "
                    "content was not copied to the terminal."
                )
                return 1

            metric_text = page.locator('[data-testid="stMetric"]').all_inner_texts()
            safe_metrics = [
                " ".join(item.split())
                for item in metric_text
                if "Result sets" in item or "Records returned" in item
            ]
            print(f"Dashboard UI: PASS ({category})")
            print(f"Query submitted: {args.query}")
            if safe_metrics:
                print("Summary metrics: " + " | ".join(safe_metrics))
            if category == "clarification":
                print(
                    "The UI flow works, but this query needs clarification; "
                    "it is not counted as a completed search."
                )
                return 2
            if category == "query_rejected":
                print("The dashboard rejected the query; review the query wording.")
                return 2
            return 0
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
