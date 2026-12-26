from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import pytest

playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="WebKit regression tests require the optional playwright dependency.",
)

pytestmark = [pytest.mark.webkit]

EPISODE_109 = "Naked Bible 109: John 10, gods or Men?"
EPISODE_349 = "Naked Bible 349: Q&A 42"
JOHN_10_34 = "John 10:34"
DISCOVERY_109 = (
    '.companion-discovery-entry[data-companion-resource="naked_bible"]'
    '[data-companion-detail-id="nbp109-draft-01"]'
)
DISCOVERY_349 = (
    '.companion-discovery-entry[data-companion-resource="naked_bible"]'
    '[data-companion-detail-id="nbp349-draft-01"]'
)
CSP_OR_SCRIPT_ERROR_MARKERS = (
    "content security policy",
    "refused to",
    "unsafe-eval",
    "script-src",
    "typeerror",
)


@contextmanager
def _iphone_webkit_page(playwright, *, base_url: str):
    browser = playwright.webkit.launch()
    context = browser.new_context(**playwright.devices["iPhone 13"])
    page = context.new_page()
    page.set_default_timeout(45000)
    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []
    page.on(
        "console",
        lambda message: console_errors.append(f"{message.type}: {message.text}")
        if message.type == "error"
        else None,
    )
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.on(
        "requestfailed",
        lambda request: failed_requests.append(
            f"{request.url} ({request.failure or 'failed'})"
        ),
    )
    try:
        yield page, {
            "console": console_errors,
            "page": page_errors,
            "requests": failed_requests,
        }
    finally:
        context.close()
        browser.close()


def _assert_no_security_or_script_errors(errors: dict[str, list[str]]) -> None:
    assert not errors["page"], f"Page errors: {errors['page']}"
    offending = [
        entry
        for entry in [*errors["console"], *errors["requests"]]
        if any(marker in entry.lower() for marker in CSP_OR_SCRIPT_ERROR_MARKERS)
    ]
    assert not offending, f"CSP or script errors: {offending}"


def _open_john_10_34_study(page, base_url: str) -> None:
    page.goto(f"{base_url}/", wait_until="load")
    page.wait_for_function(
        "() => Boolean(window.BHFStudySelection && document.querySelector('[data-testid=\"book-select\"]'))"
    )
    page.select_option('[data-testid="book-select"]', "John")
    page.select_option('[data-testid="chapter-input"]', "10")
    page.wait_for_function(
        "() => window.BHFStudySelection?.getState?.().book === 'John' "
        "&& String(window.BHFStudySelection.getState().chapter) === '10'"
    )
    verse = page.locator(
        '#chapter-reader .reader-pane.is-active [data-verse="34"] [data-verse-select]'
    )
    verse.scroll_into_view_if_needed()
    verse.click()
    page.wait_for_function(
        "() => window.BHFStudySelection?.getState?.().selectedVerses?.includes(34) "
        "&& window.BHFStudySelection.getState().reference === 'John 10:34'"
    )
    page.wait_for_function(
        "() => ['peek', 'study'].includes("
        "document.querySelector('[data-study-companion]')?.getAttribute('data-companion-state'))"
    )
    panel = page.locator("[data-study-companion]")
    if panel.get_attribute("data-companion-state") == "peek":
        peek = page.locator('.companion-peek[data-companion-state-control="study"]')
        peek.scroll_into_view_if_needed()
        peek.click()
        page.wait_for_function(
            "() => document.querySelector('[data-study-companion]')"
            "?.getAttribute('data-companion-state') === 'study'"
        )
    page.wait_for_function(
        "() => !document.querySelector('[data-study-companion]')"
        "?.getAnimations?.().some(animation => animation.playState === 'running')"
    )
    page.wait_for_function(
        "() => document.querySelector('#companion-deeper-title')?.textContent.trim() === 'Dig Deeper'"
    )


def _wait_for_john_10_34_discoveries(page) -> list[str]:
    page.wait_for_selector(DISCOVERY_109, state="visible")
    page.wait_for_selector(DISCOVERY_349, state="visible")
    page.wait_for_function(
        """() => {
          const discovery = document.querySelector('[data-companion-passage-discovery]');
          return Boolean(discovery && discovery.textContent.includes('Naked Bible 109'));
        }"""
    )
    return page.locator(
        '[data-companion-passage-discovery] '
        '.companion-discovery-entry[data-companion-resource="naked_bible"]'
    ).evaluate_all(
        "entries => entries.map(entry => entry.dataset.companionDetailId)"
    )


def _open_passage_research_library(page) -> None:
    button = page.locator("[data-companion-view-all-research]")
    page.wait_for_function(
        """() => {
          const button = document.querySelector('[data-companion-view-all-research]');
          if (!button || !button.isConnected || button.disabled) return false;
          return !document.querySelector('[data-study-companion]')
            ?.getAnimations?.().some(animation => animation.playState === 'running');
        }"""
    )
    button.scroll_into_view_if_needed()
    button.click()
    page.wait_for_selector(".unified-research-library[aria-busy='false']")
    page.wait_for_function(
        "() => document.querySelectorAll('.unified-research-record').length >= 2"
    )


def test_webkit_dig_deeper_shows_john_10_34_naked_bible_research(
    webkit_base_url,
):
    with playwright_sync.sync_playwright() as playwright:
        with _iphone_webkit_page(playwright, base_url=webkit_base_url) as (page, errors):
            _open_john_10_34_study(page, webkit_base_url)
            record_ids = _wait_for_john_10_34_discoveries(page)

            assert set(record_ids) == {"nbp109-draft-01", "nbp349-draft-01"}
            discovery_text = page.locator("[data-companion-passage-discovery]").inner_text()
            assert EPISODE_109 in discovery_text
            assert "Public Beta" in discovery_text
            assert "AI-Assisted" in discovery_text
            assert "Not Formally Reviewed" in discovery_text
            assert "Transcript reuse permission is not verified" not in discovery_text
            assert "Some Research Sources Are Unavailable" not in discovery_text

            _assert_no_security_or_script_errors(errors)


def test_webkit_research_library_discovers_naked_bible_records_for_john_10_34(
    webkit_base_url,
):
    with playwright_sync.sync_playwright() as playwright:
        with _iphone_webkit_page(playwright, base_url=webkit_base_url) as (page, errors):
            _open_john_10_34_study(page, webkit_base_url)
            _open_passage_research_library(page)

            heading = page.locator(".unified-research-header h3").inner_text()
            assert JOHN_10_34 in heading
            records = page.locator(".unified-research-record")
            page.wait_for_function(
                "() => Array.from(document.querySelectorAll('.unified-research-record'))"
                ".some(record => record.textContent.includes('Naked Bible 109'))"
            )
            record_texts = records.all_inner_texts()
            assert any(EPISODE_109 in text for text in record_texts)
            assert any(EPISODE_349 in text for text in record_texts)
            assert sum("Naked Bible" in text for text in record_texts) >= 2
            assert any("AI-assisted public beta · not formally reviewed scholarship" in text for text in record_texts)
            assert all("Transcript reuse permission is not verified" not in text for text in record_texts)
            assert all("Public beta research: AI-assisted observation drafted" not in text for text in record_texts)

            viewport = page.viewport_size
            library_box = page.locator(".unified-research-library").bounding_box()
            assert viewport and library_box
            assert library_box["width"] > 0 and library_box["height"] > 0
            assert library_box["x"] >= -1
            assert library_box["x"] + library_box["width"] <= viewport["width"] + 1

            _assert_no_security_or_script_errors(errors)


def test_webkit_research_detail_navigation_from_library(webkit_base_url):
    with playwright_sync.sync_playwright() as playwright:
        with _iphone_webkit_page(playwright, base_url=webkit_base_url) as (page, errors):
            _open_john_10_34_study(page, webkit_base_url)
            _open_passage_research_library(page)

            record = page.locator(".unified-research-record").filter(has_text=EPISODE_109)
            record.wait_for(state="visible")
            detail_button = record.locator(".unified-research-detail")
            detail_button.scroll_into_view_if_needed()
            detail_button.click()

            page.wait_for_selector("[data-companion-resource-host]")
            page.wait_for_function(
                "() => document.querySelector('[data-companion-resource-host]')"
                "?.getAttribute('aria-busy') === 'false'"
            )
            page.wait_for_function(
                """title => document.querySelector(
                  '[data-companion-resource-host] .companion-detail-body h3'
                )?.textContent.trim() === title""",
                arg=EPISODE_109,
            )
            detail_text = page.locator("[data-companion-resource-host]").inner_text()
            assert EPISODE_109 in detail_text
            assert "Public beta research · AI-assisted · not formally reviewed scholarship" in detail_text
            assert "Public beta disclosure" in detail_text
            assert "Transcript reuse permission is not verified." in detail_text
            assert "Observation" in detail_text
            links = page.locator("[data-companion-resource-host] a")
            assert links.count() >= 2
            for index in range(links.count()):
                link = links.nth(index)
                assert link.get_attribute("rel") == "noopener noreferrer"
                assert link.get_attribute("target") == "_blank"

            back = page.locator("[data-companion-back]")
            back.wait_for(state="visible")
            assert back.get_attribute("aria-label") == "Back to John 10:34 overview"
            back.click()
            page.wait_for_function(
                "() => window.BHFStudyCompanion?.getState?.().resource === 'browse_research' "
                "&& document.querySelector('.unified-research-library')?.offsetParent "
                "&& window.BHFStudySelection?.getState?.().reference === 'John 10:34'"
            )
            assert page.locator(".unified-research-library").is_visible()
            assert JOHN_10_34 in page.locator(".unified-research-header h3").inner_text()
            page.wait_for_function(
                "() => Array.from(document.querySelectorAll('.unified-research-record'))"
                ".some(item => item.textContent.includes('Naked Bible 109'))"
            )

            _assert_no_security_or_script_errors(errors)


def _seed_existing_pwa_state(page, base_url: str) -> None:
    page.goto(f"{base_url}/api/health", wait_until="load")
    page.add_script_tag(url=f"{base_url}/static/offline/db.js")
    page.wait_for_function("() => Boolean(window.BHFOfflineDB)")
    page.evaluate(
        """async () => {
          const personal = await window.BHFOfflineDB.upsertOfflineNote({
            book: 'John',
            chapter: 10,
            start_verse: 34,
            end_verse: 34,
            selected_text: 'I and the Father are one.',
            body: 'Preserve this personal study note through the PWA upgrade.',
          });
          if (!personal || personal.offline !== true) {
            throw new Error('Could not seed the personal study note.');
          }

          const shell = await caches.open('bhf-shell-v75');
          await shell.put(
            new Request(new URL('/', location.origin)),
            new Response('<!doctype html><title>Stale shell v75</title>', {
              status: 200,
              headers: {'Content-Type': 'text/html'},
            }),
          );
          const staticCache = await caches.open('bhf-static-v75');
          await staticCache.put(
            new Request(new URL('/static/resource-router.js?v=phase5d6', location.origin)),
            new Response('window.__staleResourceRouter = true;', {
              status: 200,
              headers: {'Content-Type': 'text/javascript'},
            }),
          );
          await staticCache.put(
            new Request(new URL('/static/styles/companion.css?v=phase5d6', location.origin)),
            new Response('.study-panel { z-index: 1; }', {
              status: 200,
              headers: {'Content-Type': 'text/css'},
            }),
          );
          const apiCache = await caches.open('bhf-api-v65');
          await apiCache.put(
            new Request(new URL('/api/translations/installed', location.origin)),
            new Response(JSON.stringify({marker: 'preserved-api-cache'}), {
              status: 200,
              headers: {'Content-Type': 'application/json'},
            }),
          );
          await apiCache.put(
            new Request(new URL(
              '/api/study/companion-context?book=John&chapter=10&verse_start=34&verse_end=34&selected_verses=34',
              location.origin,
            )),
            new Response(JSON.stringify({
              book: 'John',
              chapter: 10,
              passage_discovery: {records: []},
            }), {
              status: 200,
              headers: {
                'Content-Type': 'application/json',
                'Cache-Control': 'public, max-age=0, must-revalidate',
              },
            }),
          );
        }"""
    )


def test_webkit_existing_pwa_upgrade_preserves_api_cache_and_personal_data(
    webkit_base_url, tmp_path: Path,
):
    profile_dir = tmp_path / "webkit-pwa-profile"
    with playwright_sync.sync_playwright() as playwright:
        context = playwright.webkit.launch_persistent_context(
            str(profile_dir), **{
                key: value for key, value in playwright.devices["iPhone 13"].items()
                if key != "default_browser_type"
            }
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.set_default_timeout(45000)
            _seed_existing_pwa_state(page, webkit_base_url)
        finally:
            context.close()

        context = playwright.webkit.launch_persistent_context(
            str(profile_dir), **{
                key: value for key, value in playwright.devices["iPhone 13"].items()
                if key != "default_browser_type"
            }
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.set_default_timeout(45000)
        console_errors: list[str] = []
        page_errors: list[str] = []
        page.on(
            "console",
            lambda message: console_errors.append(f"{message.type}: {message.text}")
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        try:
            page.goto(f"{webkit_base_url}/", wait_until="load")
            page.wait_for_function(
                "() => Boolean(navigator.serviceWorker?.controller)", timeout=45000
            )
            page.wait_for_function(
                """async () => {
                  const keys = await caches.keys();
                  return keys.includes('bhf-shell-v79')
                    && keys.includes('bhf-static-v79')
                    && !keys.includes('bhf-shell-v75')
                    && !keys.includes('bhf-static-v75');
                }""",
                timeout=45000,
            )
            state = page.evaluate(
                """async () => {
                  const keys = await caches.keys();
                  const apiCache = await caches.open('bhf-api-v65');
                  const preservedApi = await apiCache.match(
                    new Request(new URL('/api/translations/installed', location.origin))
                  );
                  const staticCache = await caches.open('bhf-static-v79');
                  const refreshedScript = await staticCache.match(
                    new Request(new URL('/static/study-companion.js?v=20261224phase6f1', location.origin))
                  );
                  const notes = await window.BHFOfflineDB.allNotes();
                  return {
                    keys,
                    preservedApiBody: preservedApi ? await preservedApi.text() : '',
                    refreshedScript: Boolean(refreshedScript),
                    notes: notes.map(note => note.body),
                    staleResourceRouter: Boolean(window.__staleResourceRouter),
                  };
                }"""
            )
            assert "bhf-api-v65" in state["keys"]
            assert "preserved-api-cache" in state["preservedApiBody"]
            assert state["refreshedScript"] is True
            assert state["staleResourceRouter"] is False
            assert "Preserve this personal study note through the PWA upgrade." in state["notes"]

            _open_john_10_34_study(page, webkit_base_url)
            record_ids = _wait_for_john_10_34_discoveries(page)
            assert set(record_ids) == {"nbp109-draft-01", "nbp349-draft-01"}

            fresh_context = page.evaluate(
                """async () => {
                  const response = await fetch(
                    '/api/study/companion-context?book=John&chapter=10&verse_start=34&verse_end=34&selected_verses=34',
                    {cache: 'no-store'},
                  );
                  const payload = await response.json();
                  const records = payload?.passage_discovery?.records || [];
                  return records.map(record => record.id);
                }"""
            )
            assert "nbp109-draft-01" in fresh_context
            assert "nbp349-draft-01" in fresh_context
            assert not page_errors, page_errors
            offending = [
                entry
                for entry in console_errors
                if any(marker in entry.lower() for marker in CSP_OR_SCRIPT_ERROR_MARKERS)
            ]
            assert not offending, offending
        finally:
            context.close()
