"""Capture a metadata-only inventory of the authenticated LMS web UI.

The browser is visible so the operator can sign in normally. The crawler only
visits same-origin links and reads visible UI metadata. It never submits forms,
clicks action buttons, reads input values, or captures business table rows.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import urllib.parse
from collections import deque
from pathlib import Path

MAX_PAGES_DEFAULT = 150
NAVIGATION_TIMEOUT_MS = 20_000
SETTLE_MS = 900
SKIP_URL_PARTS = (
    "logout", "signout", "delete", "remove", "save", "submit",
    "insert", "export", "download", "print",
)


def _normalise_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    if parsed.fragment:
        path = parsed.path or "/"
    return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, path, parsed.params, parsed.query, parsed.fragment))


def _safe_route_path(parsed: urllib.parse.ParseResult) -> str:
    """Return the pathname plus a hash-router path, excluding route queries."""
    route_path = parsed.path
    if parsed.fragment:
        fragment = urllib.parse.urlsplit(parsed.fragment)
        if fragment.path.startswith("/"):
            route_path = f"{route_path}/{fragment.path}"
    return route_path.casefold()


def _is_safe_same_origin(candidate: str, origin: str) -> bool:
    parsed = urllib.parse.urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or parsed.netloc != origin:
        return False
    lowered = _safe_route_path(parsed)
    return not any(part in lowered for part in SKIP_URL_PARTS)


def _redact_url(url: str) -> str:
    """Remove query data and redact numeric IDs in paths and hash routes."""
    parsed = urllib.parse.urlparse(url)
    safe_path = "/".join(
        "{record}" if part.isdigit() else part for part in parsed.path.split("/")
    )
    safe_fragment = ""
    if parsed.fragment:
        fragment = urllib.parse.urlsplit(parsed.fragment)
        if fragment.path.startswith("/"):
            redacted_route = "/".join(
                "{record}" if part.isdigit() else part
                for part in fragment.path.split("/")
            )
            safe_fragment = redacted_route
    return urllib.parse.urlunparse(
        (parsed.scheme, parsed.netloc, safe_path, "", "", safe_fragment)
    )


async def _expand_safe_controls(page, playwright_error) -> None:
    """Expand only known navigation groups and the non-submitting filter panel."""
    safe_labels = (
        "Advocate Panel", "Case Management", "Court Clerk", "Reports", "Show all filters"
    )
    for label in safe_labels:
        locator = page.get_by_role("button", name=label, exact=True)
        try:
            count = await locator.count()
            for index in range(count):
                button = locator.nth(index)
                expanded = await button.get_attribute("aria-expanded")
                if expanded == "true":
                    continue
                await button.click(timeout=1500)
                await page.wait_for_timeout(150)
        except playwright_error:
            continue


async def _capture_page(page) -> dict:
    return await page.evaluate(
        """() => {
          const visible = (el) => {
            const r = el.getBoundingClientRect();
            const s = getComputedStyle(el);
            return r.width > 0 && r.height > 0 &&
              s.visibility !== 'hidden' && s.display !== 'none';
          };
          const clean = (v) => (v || '').replace(/\\s+/g, ' ').trim().slice(0, 240);
          const unique = (items) => [...new Set(items.filter(Boolean))];
          const headings = unique([...document.querySelectorAll('h1,h2,h3,h4,[role="heading"]')]
            .filter(visible).map(el => clean(el.innerText || el.getAttribute('aria-label'))));
          const tableHeaders = [...document.querySelectorAll('table')].filter(visible).map((table, i) => ({
            table_index: i + 1,
            headers: unique([...table.querySelectorAll('thead th, thead td, tr:first-child th')]
              .filter(visible).map(el => clean(el.innerText || el.getAttribute('aria-label'))))
          })).filter(x => x.headers.length);
          const gridHeaders = unique([...document.querySelectorAll(
            '[role="columnheader"], .ag-header-cell-text, .MuiDataGrid-columnHeaderTitle'
          )].filter(visible).map(el => clean(el.innerText || el.getAttribute('aria-label'))));
          const hiddenTableHeaders = [...document.querySelectorAll('table')]
            .filter(table => !visible(table)).map((table, i) => ({
              table_index: i + 1,
              headers: unique([...table.querySelectorAll(
                'thead th, thead td, tr:first-child th'
              )].map(el => clean(el.innerText || el.getAttribute('aria-label'))))
            })).filter(item => item.headers.length);
          const hiddenGridHeaders = unique([...document.querySelectorAll(
            '[role="columnheader"], .ag-header-cell-text, .MuiDataGrid-columnHeaderTitle'
          )].filter(el => !visible(el))
            .map(el => clean(el.innerText || el.getAttribute('aria-label'))));
          const labels = unique([...document.querySelectorAll('label,[ for ],.form-label')]
            .filter(visible).map(el => clean(el.innerText || el.getAttribute('aria-label'))));
          const selects = [...document.querySelectorAll('select')].filter(visible).map((el, i) => ({
            index: i + 1,
            label: clean(el.labels?.[0]?.innerText || el.getAttribute('aria-label') || el.name),
            options: unique([...el.options].map(o => clean(o.textContent))),
            option_values: [...el.options].map(o => ({
              label: clean(o.textContent),
              value: clean(o.value),
              disabled: !!o.disabled
            }))
          }));
          // Include hidden/conditional control metadata without reading any
          // entered values, selected options, credentials, or file contents.
          const formControls = [...document.querySelectorAll('input,select,textarea')]
            .map((el, i) => {
              const type = clean(el.getAttribute('type') ||
                (el.tagName === 'TEXTAREA' ? 'textarea' : el.tagName === 'SELECT' ? 'select' : 'text'));
              if (['password','hidden','file'].includes(type)) return null;
              const item = {
                index: i + 1,
                tag: el.tagName.toLowerCase(),
                type,
                name: clean(el.getAttribute('name')),
                id: clean(el.id),
                label: clean(el.labels?.[0]?.innerText || el.getAttribute('aria-label')),
                placeholder: clean(el.getAttribute('placeholder')),
                visible: visible(el),
                disabled: !!el.disabled,
                required: !!el.required
              };
              if (el.tagName === 'SELECT') {
                item.options = [...el.options].map(o => ({
                  label: clean(o.textContent),
                  value: clean(o.value),
                  disabled: !!o.disabled
                }));
              }
              return item;
            }).filter(Boolean);
          const tabs = [...document.querySelectorAll(
            '[role="tab"],[data-bs-toggle="tab"],[data-toggle="tab"]'
          )].map(el => ({
            text: clean(el.innerText || el.getAttribute('aria-label') || el.title),
            controls: clean(el.getAttribute('aria-controls')),
            selected: clean(el.getAttribute('aria-selected')),
            visible: visible(el),
            disabled: !!el.disabled
          })).filter(x => x.text || x.controls);
          const dialogs = [...document.querySelectorAll(
            '[role="dialog"],dialog,[aria-modal="true"]'
          )].map(el => {
            const labelledBy = el.getAttribute('aria-labelledby');
            const labelledNode = labelledBy ? document.getElementById(labelledBy) : null;
            return {
              label: clean(el.getAttribute('aria-label') || labelledNode?.innerText ||
                el.querySelector('h1,h2,h3,h4,[role="heading"]')?.innerText),
              role: clean(el.getAttribute('role') || 'dialog'),
              id: clean(el.id),
              visible: visible(el),
              modal: el.getAttribute('aria-modal') === 'true'
            };
          }).filter(x => x.label || x.id);
          const inputs = [...document.querySelectorAll('input,textarea,[contenteditable="true"]')]
            .filter(visible).map((el, i) => ({
              index: i + 1,
              tag: el.tagName.toLowerCase(),
              type: clean(el.getAttribute('type') || (el.tagName === 'TEXTAREA' ? 'textarea' : 'contenteditable')),
              label: clean(el.labels?.[0]?.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder')),
              placeholder: clean(el.getAttribute('placeholder'))
            })).filter(x => !['password','hidden','file'].includes(x.type));
          // Capture navigation links only. Never collect links from data tables,
          // result rows, or ordinary page content where record identifiers appear.
          const links = [...document.querySelectorAll(
            'nav a[href], aside a[href], [role="navigation"] a[href], ' +
            '[role="menu"] a[href], [role="menuitem"][href], ' +
            '[class*="sidebar" i] a[href], [class*="menu" i] a[href]'
          )].filter(el => visible(el) && !el.closest('table,[role="row"],tbody'))
            .map(el => {
              const u = new URL(el.href, location.href);
              if (u.origin !== location.origin) return null;
              const hashRoute = u.hash.startsWith('#/') ? u.hash.split('?')[0] : '';
              u.search = '';
              u.hash = hashRoute;
              return {
                text: clean(el.innerText || el.textContent || el.getAttribute('aria-label') || el.title),
                href: u.toString()
              };
            }).filter(x => x && x.href && x.text);
          // Record menu-like controls for diagnosis. Only explicit allowlisted
          // navigation groups are toggled; business-action buttons are never clicked.
          const menuControls = [...document.querySelectorAll(
            'nav button, nav [role="button"], nav [role="menuitem"], ' +
            'aside button, aside [role="button"], aside [role="menuitem"], ' +
            '[class*="sidebar" i] button, [class*="sidebar" i] [role="button"], ' +
            '[class*="menu" i] button, [class*="menu" i] [role="button"], ' +
            '[aria-expanded], [role="menuitem"]'
          )].filter(visible).map(el => ({
            tag: el.tagName.toLowerCase(),
            role: clean(el.getAttribute('role')),
            text: clean(el.innerText || el.textContent || el.getAttribute('aria-label') || el.title),
            aria_expanded: el.getAttribute('aria-expanded'),
            aria_controls: el.getAttribute('aria-controls'),
            class_name: String(el.className || '').slice(0, 160)
          })).filter(x => x.text || x.aria_controls);
          const buttons = unique([...document.querySelectorAll('button,[role="button"]')]
            .filter(visible).map(el => clean(el.innerText || el.getAttribute('aria-label') || el.title)));
          const breadcrumbs = unique([...document.querySelectorAll(
            '[aria-label*="breadcrumb" i] a, nav[aria-label*="breadcrumb" i] li'
          )].filter(visible).map(el => clean(el.innerText)));
          return {
            title: clean(document.title),
            headings, breadcrumbs, table_headers: tableHeaders,
            grid_headers: gridHeaders, hidden_table_headers: hiddenTableHeaders, hidden_grid_headers: hiddenGridHeaders, form_labels: labels,
            selects, inputs, form_controls: formControls, tabs, dialogs, navigation_links: links, menu_controls: menuControls,
            visible_button_labels: buttons
          };
        }"""
    )


async def _run(args: argparse.Namespace) -> int:
    try:
        from playwright.async_api import Error as PlaywrightError
        from playwright.async_api import async_playwright
    except ImportError:
        print("Playwright is missing. Run with: uv run --with playwright python -m scripts.capture_lms_ui_inventory")
        return 2

    start_url = args.start_url
    parsed_start = urllib.parse.urlparse(start_url)
    if parsed_start.scheme not in {"http", "https"} or not parsed_start.netloc:
        print("ERROR: --start-url must be a complete http(s) URL.")
        return 2

    origin = parsed_start.netloc
    output = Path(args.output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    profile = Path(args.profile).expanduser()
    profile.mkdir(parents=True, exist_ok=True)

    pages: list[dict] = []
    visited: set[str] = set()
    queue = deque([_normalise_url(start_url)])

    async with async_playwright() as playwright:
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=str(profile),
            headless=False,
            accept_downloads=False,
            viewport={"width": 1440, "height": 1000},
        )
        page = context.pages[0] if context.pages else await context.new_page()
        page.set_default_navigation_timeout(NAVIGATION_TIMEOUT_MS)

        try:
            await page.goto(start_url, wait_until="domcontentloaded")
        except PlaywrightError as error:
            print(f"Initial navigation notice: {type(error).__name__}: {error}")

        print("\nBrowser khul gaya hai. Original LMS mein normal login kar lein.")
        print("Login ke baad terminal mein Enter press karein; crawler sirf visible metadata read karega.")
        input("Login complete? Press Enter to start read-only UI inventory... ")

        while queue and len(visited) < args.max_pages:
            url = queue.popleft()
            if url in visited or not _is_safe_same_origin(url, origin):
                continue
            visited.add(url)
            try:
                await page.goto(url, wait_until="domcontentloaded")
                await page.wait_for_timeout(SETTLE_MS)
                current_url = urllib.parse.urlparse(page.url)
                if current_url.path.rstrip("/").casefold().endswith("/login"):
                    print("Login redirect detected; stopping crawl to avoid repeated login pages.")
                    break
                await _expand_safe_controls(page, PlaywrightError)
                metadata = await _capture_page(page)
                metadata["url"] = _redact_url(page.url)
                pages.append(metadata)
                print(f"[{len(pages):03d}] {metadata['title'] or '(untitled)'} | {metadata['url']}")

                for link in metadata["navigation_links"]:
                    target = _normalise_url(urllib.parse.urljoin(page.url, link["href"]))
                    if target not in visited and _is_safe_same_origin(target, origin):
                        queue.append(target)
                    # Keep real URLs only in the in-memory crawl queue. Persist
                    # redacted paths so record IDs never enter the audit artifact.
                    link["href"] = _redact_url(target)
            except PlaywrightError as error:
                pages.append({
                    "url": _redact_url(url),
                    "title": "",
                    "capture_error": f"{type(error).__name__}: {str(error)[:180]}",
                })
                print(f"[SKIP] {url} | {type(error).__name__}")

        await context.close()

    payload = {
        "source": "authenticated original LMS UI",
        "capture_scope": "visible UI plus hidden/conditional control metadata; exact dropdown option labels/values; tabs and dialog labels; navigation links only; query strings and numeric path IDs redacted; no entered or selected form values, credentials, table-row links, or business row data",
        "start_url": _redact_url(start_url),
        "origin": origin,
        "pages_visited": len(visited),
        "pages_captured": len(pages),
        "max_pages": args.max_pages,
        "pages": pages,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    csv_path = output.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "url", "title", "headings", "breadcrumbs", "table_headers",
                "grid_headers", "hidden_table_headers", "hidden_grid_headers", "form_labels", "selects", "inputs", "form_controls",
                "tabs", "dialogs", "visible_button_labels", "menu_controls", "capture_error",
            ],
        )
        writer.writeheader()
        for item in pages:
            writer.writerow({
                key: json.dumps(item.get(key), ensure_ascii=False)
                if isinstance(item.get(key), (list, dict)) else item.get(key, "")
                for key in writer.fieldnames
            })

    print("\nUI inventory complete.")
    print(f"Pages captured: {len(pages)}")
    print(f"JSON: {output.resolve()}")
    print(f"CSV:  {csv_path.resolve()}")
    print("Review the inventory before treating any link as an available module.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only visible metadata inventory of the authenticated LMS UI."
    )
    parser.add_argument("--start-url", required=True, help="Original LMS login/home URL")
    parser.add_argument("--max-pages", type=int, default=MAX_PAGES_DEFAULT)
    parser.add_argument(
        "--profile",
        default=".local_audit/lms_browser_profile",
        help="Local persistent browser profile; credentials remain on this machine.",
    )
    parser.add_argument(
        "--output",
        default=".local_audit/lms_ui_inventory.json",
        help="Output JSON path; a sibling CSV is also created.",
    )
    args = parser.parse_args()
    if not 1 <= args.max_pages <= 500:
        parser.error("--max-pages must be between 1 and 500")
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
