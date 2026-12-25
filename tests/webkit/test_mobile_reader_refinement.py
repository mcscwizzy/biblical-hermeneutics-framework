from __future__ import annotations

import pytest

playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="WebKit regression tests require the optional playwright dependency.",
)

pytestmark = [pytest.mark.webkit]


def test_webkit_mobile_reader_refinements_with_blocked_storage(webkit_base_url):
    with playwright_sync.sync_playwright() as playwright:
        browser = playwright.webkit.launch()
        context = browser.new_context(**playwright.devices["iPhone 13"])
        context.add_init_script(
            """
            Object.defineProperty(window, 'localStorage', {
              configurable: true,
              get() { throw new DOMException('Storage is blocked', 'SecurityError'); },
            });
            """
        )
        page = context.new_page()
        page.set_default_timeout(45000)
        page_errors: list[str] = []
        page.on("pageerror", lambda error: page_errors.append(error.stack or str(error)))
        try:
            page.goto(f"{webkit_base_url}/", wait_until="load")
            page.wait_for_selector('#chapter-reader [data-verse="1"]')

            single_pane = page.evaluate(
                """
                () => ({
                  header: getComputedStyle(document.querySelector('#chapter-reader .reader-chapter-header')).display,
                  badge: getComputedStyle(document.querySelector('#chapter-reader .reader-translation-badge')).display,
                  storageBlocked: (() => {
                    try { void window.localStorage; return false; } catch (error) { return error.name === 'SecurityError'; }
                  })(),
                })
                """
            )
            assert single_pane == {"header": "none", "badge": "none", "storageBlocked": True}, single_pane

            page.locator('[data-testid="reader-tabs-toggle"]').tap()
            page.wait_for_selector("[data-reader-tabs-panel].is-open")
            page.locator('[data-testid="reader-new-tab"]').tap()
            page.wait_for_function(
                """
                () => {
                  const reader = document.querySelector('#chapter-reader');
                  return reader.classList.contains('has-multiple-reader-panes')
                    && reader.querySelectorAll('[data-reader-pane]').length === 2
                    && reader.querySelectorAll('.reader-pane-loading').length === 0;
                }
                """
            )
            page.wait_for_function(
                "() => !document.querySelector('[data-reader-tabs-panel]').classList.contains('is-open')"
            )
            panes = page.evaluate(
                """
                () => ({
                  scrollWidth: document.documentElement.scrollWidth,
                  clientWidth: document.documentElement.clientWidth,
                  panes: Array.from(document.querySelectorAll('#chapter-reader [data-reader-pane]')).map((pane) => {
                    const header = pane.querySelector('.reader-chapter-header');
                    const badge = pane.querySelector('.reader-translation-badge');
                    return {
                      heading: pane.querySelector('h3')?.textContent?.trim(),
                      headerDisplay: header ? getComputedStyle(header).display : 'missing',
                      badgeDisplay: badge ? getComputedStyle(badge).display : 'missing',
                      badgeHeight: badge?.getBoundingClientRect().height || 0,
                    };
                  }),
                })
                """
            )
            assert panes["scrollWidth"] <= panes["clientWidth"], panes
            assert len(panes["panes"]) == 2, panes
            for pane in panes["panes"]:
                assert pane["heading"] == "John 1", pane
                assert pane["headerDisplay"] != "none", pane
                assert pane["badgeDisplay"] != "none", pane
                assert pane["badgeHeight"] >= 44, pane

            page.locator('[data-testid="reader-translation-manage-toggle"]').tap()
            page.wait_for_selector("[data-translation-selector]:not([hidden])")
            page.wait_for_function(
                "() => document.querySelectorAll('[data-translation-selector] .translation-selector-entry').length > 0"
            )
            selector = page.evaluate(
                """
                () => {
                  const dialog = document.querySelector('[data-translation-selector]');
                  return {
                    entries: dialog.querySelectorAll('.translation-selector-entry').length,
                    importActions: dialog.querySelectorAll('[data-translation-import]').length,
                    managementActions: dialog.querySelectorAll(
                      '[data-translation-select], [data-translation-make-default], [data-translation-remove], [data-translation-download]'
                    ).length,
                  };
                }
                """
            )
            assert selector["entries"] >= 1 and selector["importActions"] >= 1, selector
            assert selector["managementActions"] >= 1, selector
            page.locator("[data-translation-selector] [data-close-translation-selector]").tap()
            page.wait_for_function(
                "() => document.querySelector('[data-translation-selector]').hidden"
            )

            page.locator('[data-testid="reader-tabs-toggle"]').tap()
            page.wait_for_selector("[data-reader-tabs-panel].is-open")
            page.locator("[data-reader-tabs-panel] .reader-tab-close").last.tap()
            page.wait_for_function(
                """
                () => {
                  const reader = document.querySelector('#chapter-reader');
                  return !reader.classList.contains('has-multiple-reader-panes')
                    && reader.querySelectorAll('[data-reader-pane]').length === 1;
                }
                """
            )
            page.wait_for_function(
                "() => getComputedStyle(document.querySelector('#chapter-reader .reader-chapter-header')).display === 'none'"
            )

            page.locator('[data-testid="reader-search-toggle"]').tap()
            page.wait_for_selector("[data-reader-search-panel].is-open")
            page.locator('[data-testid="bible-search-input"]').fill("Genesis 2")
            page.locator('[data-testid="bible-search-button"]').tap()
            page.wait_for_function(
                "() => document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Genesis 2'"
            )
            page.wait_for_function(
                "() => !document.querySelector('[data-reader-search-panel]').classList.contains('is-open')"
            )
            page.wait_for_function(
                "() => document.activeElement?.dataset?.testid === 'reader-search-toggle'"
            )
            assert page.locator('[data-testid="reader-search-toggle"]').get_attribute("aria-expanded") == "false"

            page.locator('[data-testid="reader-search-toggle"]').tap()
            page.wait_for_selector("[data-reader-search-panel].is-open")
            page.locator('[data-testid="bible-search-input"]').fill("John 99")
            page.locator('[data-testid="bible-search-button"]').tap()
            page.wait_for_function(
                "() => document.querySelector('#reader-search-summary')?.textContent?.includes('Passage reference not found')"
            )
            assert page.locator("[data-reader-search-panel]").is_visible()
            assert page.locator('[data-testid="reader-search-toggle"]').get_attribute("aria-expanded") == "true"
            page.locator('[data-testid="reader-search-toggle"]').tap()
            page.wait_for_function(
                "() => !document.querySelector('[data-reader-search-panel]').classList.contains('is-open')"
            )

            page.locator('[data-testid="reader-appearance-toggle"]').tap()
            page.wait_for_selector("#reader-appearance-dialog[open]")
            page.evaluate(
                """
                () => {
                  const size = document.querySelector('[data-testid="reader-appearance-font-size"]');
                  size.value = '21';
                  size.dispatchEvent(new Event('input', {bubbles: true}));
                  const font = document.querySelector('[data-testid="reader-appearance-font-modern-sans"]');
                  font.checked = true;
                  font.dispatchEvent(new Event('change', {bubbles: true}));
                }
                """
            )
            page.wait_for_function(
                """
                () => {
                  const text = document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text');
                  return parseFloat(getComputedStyle(text).fontSize) === 21;
                }
                """
            )
            page.locator('[data-testid="reader-appearance-done"]').tap()
            page.wait_for_function(
                "() => !document.querySelector('#reader-appearance-dialog').open"
            )
            page.locator('[data-testid="reader-appearance-toggle"]').tap()
            page.wait_for_selector("#reader-appearance-dialog[open]")
            retained = page.evaluate(
                """
                () => ({
                  size: document.querySelector('[data-testid="reader-appearance-font-size"]').value,
                  modernSans: document.querySelector('[data-testid="reader-appearance-font-modern-sans"]').checked,
                })
                """
            )
            assert retained == {"size": "21", "modernSans": True}, retained
            page.locator('[data-testid="reader-appearance-reset"]').tap()
            page.wait_for_function(
                "() => document.querySelector('[data-testid=\"reader-appearance-font-size\"]').value === '18'"
            )
            page.locator('[data-testid="reader-appearance-done"]').tap()
            assert not page_errors, page_errors
        finally:
            context.close()
            browser.close()
