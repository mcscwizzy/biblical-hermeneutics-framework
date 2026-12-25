from __future__ import annotations

import time
from contextlib import contextmanager
from urllib.parse import parse_qs, urlparse

import pytest

playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="WebKit regression tests require the optional playwright dependency.",
)

pytestmark = [pytest.mark.webkit]

JOHN_10_34 = "John 10:34"
DISCOVERY_SECTION = "[data-companion-passage-discovery]"
CSP_OR_SCRIPT_ERROR_MARKERS = (
    "content security policy",
    "refused to",
    "unsafe-eval",
    "script-src",
    "typeerror",
)


@contextmanager
def _webkit_page(playwright, *, base_url: str, mobile: bool, block_service_workers: bool = False):
    browser = playwright.webkit.launch()
    options = dict(
        playwright.devices["iPhone 13"]
        if mobile
        else {"viewport": {"width": 1366, "height": 900}, "device_scale_factor": 1}
    )
    if block_service_workers:
        options["service_workers"] = "block"
    context = browser.new_context(**options)
    page = context.new_page()
    page.set_default_timeout(45000)
    errors = {"console": [], "page": [], "requests": []}
    page.on(
        "console",
        lambda message: errors["console"].append(f"{message.type}: {message.text}")
        if message.type == "error"
        else None,
    )
    page.on("pageerror", lambda error: errors["page"].append(str(error)))
    page.on(
        "requestfailed",
        lambda request: errors["requests"].append(
            f"{request.url} ({request.failure or 'failed'})"
        ),
    )
    try:
        yield page, errors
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


def _open_chapter(page, base_url: str, book: str = "John", chapter: int = 10) -> None:
    page.goto(f"{base_url}/", wait_until="load")
    page.wait_for_function(
        "() => Boolean(window.BHFStudySelection && document.querySelector('[data-testid=\"book-select\"]'))"
    )
    page.select_option('[data-testid="book-select"]', book)
    page.select_option('[data-testid="chapter-input"]', str(chapter))
    page.wait_for_function(
        """args => {
          const state = window.BHFStudySelection?.getState?.();
          return state?.book === args.book
            && String(state.chapter) === String(args.chapter)
            && !(state.selectedVerses || []).length;
        }""",
        arg={"book": book, "chapter": chapter},
    )


def _open_explore(page) -> None:
    page.locator('[data-testid="app-dock-explore"]').click()
    page.wait_for_function(
        "() => window.BHFStudyCompanion?.getState?.().mode === 'explore'"
    )
    page.wait_for_function(
        "() => !document.querySelector('[data-study-companion]')"
        "?.getAnimations?.().some(animation => animation.playState === 'running')"
    )


def _collapse_to_peek(page) -> None:
    panel = page.locator("[data-study-companion]")
    if panel.get_attribute("data-companion-state") != "peek":
        control = page.locator('.companion-header-actions [data-companion-state-control="peek"]')
        control.wait_for(state="visible")
        control.scroll_into_view_if_needed()
        control.click()
        page.wait_for_function(
            "() => document.querySelector('[data-study-companion]')"
            "?.getAttribute('data-companion-state') === 'peek'"
        )
    page.wait_for_function(
        "() => !document.querySelector('[data-study-companion]')"
        "?.getAnimations?.().some(animation => animation.playState === 'running')"
    )


def _expand_from_peek(page) -> None:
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


def _discovery_ids(page) -> list[str]:
    return page.locator(
        f'{DISCOVERY_SECTION} .companion-discovery-entry[data-companion-resource="naked_bible"]'
    ).evaluate_all(
        "entries => entries.map(entry => entry.dataset.companionDetailId)"
    )


def _wait_for_discovery(page, expected_ids: list[str] | None = None) -> list[str]:
    page.wait_for_function(
        """() => {
          const section = document.querySelector('[data-companion-passage-discovery]');
          if (!section || section.hidden) return false;
          const status = section.querySelector('[role="status"]');
          return Boolean(status && !/looking/i.test(status.textContent));
        }"""
    )
    if expected_ids is not None:
        page.wait_for_function(
            """expected => {
              const ids = Array.from(document.querySelectorAll(
                '[data-companion-passage-discovery] .companion-discovery-entry[data-companion-resource="naked_bible"]'
              )).map(entry => entry.dataset.companionDetailId).sort();
              return JSON.stringify(ids) === JSON.stringify(expected);
            }""",
            arg=sorted(expected_ids),
        )
    return _discovery_ids(page)


def _scope_note(page) -> str:
    return page.locator(
        f'{DISCOVERY_SECTION} [data-companion-discovery-scope-note]'
    ).inner_text().strip()


def _click_verse_select(page, verse: int) -> None:
    button = page.locator(
        f'#chapter-reader .reader-pane.is-active [data-verse="{verse}"] [data-verse-select]'
    )
    button.scroll_into_view_if_needed()
    button.click()


def _click_verse_text(page, verse: int) -> None:
    text = page.locator(
        f'#chapter-reader .reader-pane.is-active [data-verse="{verse}"] .verse-text'
    )
    text.scroll_into_view_if_needed()
    text.click()


def _wait_for_selection(page, *, reference: str, selected_verses: list[int]) -> None:
    page.wait_for_function(
        """args => {
          const state = window.BHFStudySelection?.getState?.();
          return state?.reference === args.reference
            && JSON.stringify(state?.selectedVerses || []) === JSON.stringify(args.verses);
        }""",
        arg={"reference": reference, "verses": selected_verses},
    )


def test_webkit_mobile_explore_chapter_and_verse_navigation(webkit_base_url):
    with playwright_sync.sync_playwright() as playwright:
        with _webkit_page(playwright, base_url=webkit_base_url, mobile=True) as (page, errors):
            _open_chapter(page, webkit_base_url, "John", 10)
            _open_explore(page)

            assert _wait_for_discovery(
                page,
                ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"],
            ) == ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"]
            assert _scope_note(page) == (
                "Showing chapter-wide research for John 10. Select a verse to narrow results."
            )
            section = page.locator(DISCOVERY_SECTION)
            assert section.locator("h4").inner_text().strip() == "Research for the current passage"
            chapter_text = section.inner_text().lower()
            assert "public beta · ai-assisted · not formally reviewed" in chapter_text
            assert "community review · ai-assisted · not formally reviewed" in chapter_text
            assert "limit: this scripture relationship is proposed and not confirmed." in chapter_text
            assert "transcript reuse permission is not verified" not in chapter_text
            assert "limit: public beta" not in chapter_text
            assert "limit: community review" not in chapter_text

            catalogue = page.locator("[data-companion-explore-catalogue]")
            assert catalogue.is_visible()
            assert not page.locator(".companion-passage-actions").is_visible()
            assert not page.locator(".companion-study-notes").is_visible()
            assert not page.locator(
                "[data-companion-dig-deeper] > .companion-section-heading"
            ).is_visible()
            assert "Explore research collections" in catalogue.inner_text()
            assert catalogue.locator(
                'button[data-companion-resource="browse_research"] strong'
            ).filter(has_text="Research Library").first.is_visible()
            assert catalogue.locator(
                '[data-companion-recommended] [data-companion-resource="browse_research"]'
            ).count() == 7

            layout = page.evaluate(
                """() => {
                  const section = document.querySelector('[data-companion-passage-discovery]');
                  const header = document.querySelector('.companion-header');
                  const overview = document.querySelector('[data-companion-overview]');
                  const entries = Array.from(section.querySelectorAll('.companion-discovery-entry'));
                  overview.scrollTop = overview.scrollHeight;
                  return {
                    viewportWidth: innerWidth,
                    scrollWidth: document.documentElement.scrollWidth,
                    section: section.getBoundingClientRect().toJSON(),
                    header: header.getBoundingClientRect().toJSON(),
                    entryHeights: entries.map(entry => entry.getBoundingClientRect().height),
                    wrongOverflow: entries.some(entry => entry.scrollWidth > entry.clientWidth + 1),
                  };
                }"""
            )
            assert layout["scrollWidth"] <= layout["viewportWidth"] + 1
            assert layout["section"]["left"] >= -1
            assert layout["section"]["right"] <= layout["viewportWidth"] + 1
            assert layout["header"]["top"] >= -1
            assert all(height >= 44 for height in layout["entryHeights"])
            assert not layout["wrongOverflow"]

            _collapse_to_peek(page)
            _click_verse_select(page, 34)
            _wait_for_selection(page, reference=JOHN_10_34, selected_verses=[34])
            _expand_from_peek(page)
            assert _wait_for_discovery(page, ["nbp109-draft-01", "nbp349-draft-01"]) == [
                "nbp109-draft-01", "nbp349-draft-01",
            ]
            assert _scope_note(page) == "Prioritizing research linked to John 10:34."
            verse_text = section.inner_text().lower()
            assert "naked bible 109" in verse_text
            assert "naked bible 349" in verse_text
            assert "limit:" not in verse_text
            assert "transcript reuse permission is not verified" not in verse_text

            _collapse_to_peek(page)
            page.select_option('[data-testid="chapter-input"]', "11")
            page.wait_for_function(
                """() => {
                  const state = window.BHFStudySelection?.getState?.();
                  return state?.book === 'John'
                    && String(state.chapter) === '11'
                    && !(state.selectedVerses || []).length;
                }"""
            )
            _expand_from_peek(page)
            assert _wait_for_discovery(page, ["nbp342-draft-01"]) == ["nbp342-draft-01"]
            assert _scope_note(page) == (
                "Showing chapter-wide research for John 11. Select a verse to narrow results."
            )
            assert "Naked Bible 109" not in section.inner_text()

            _assert_no_security_or_script_errors(errors)


def test_webkit_desktop_explore_noncontiguous_selection_and_library_detail(webkit_base_url):
    with playwright_sync.sync_playwright() as playwright:
        with _webkit_page(playwright, base_url=webkit_base_url, mobile=False) as (page, errors):
            _open_chapter(page, webkit_base_url, "John", 10)
            _open_explore(page)
            _wait_for_discovery(
                page,
                ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"],
            )

            _click_verse_select(page, 34)
            _wait_for_selection(page, reference=JOHN_10_34, selected_verses=[34])
            assert _wait_for_discovery(page, ["nbp109-draft-01", "nbp349-draft-01"]) == [
                "nbp109-draft-01", "nbp349-draft-01",
            ]
            assert _scope_note(page) == "Prioritizing research linked to John 10:34."

            _click_verse_text(page, 11)
            _wait_for_selection(page, reference="John 10:11,34", selected_verses=[11, 34])
            assert _wait_for_discovery(
                page,
                ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"],
            ) == ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"]
            assert _scope_note(page) == (
                "Showing research linked to selected verses 11, 34 in John 10."
            )
            assert "Naked Bible 147" in page.locator(DISCOVERY_SECTION).inner_text()

            view_all = page.locator("[data-companion-view-all-research]")
            view_all.scroll_into_view_if_needed()
            view_all.click()
            page.wait_for_selector(".unified-research-library[aria-busy='false']")
            page.wait_for_function(
                "() => Array.from(document.querySelectorAll('.unified-research-record'))"
                ".some(record => record.textContent.includes('Naked Bible 109'))"
            )
            assert "John 10:11,34" in page.locator(".unified-research-header h3").inner_text()
            bible_record = page.locator(".unified-research-record").filter(has_text="Naked Bible 109")
            bible_record.wait_for(state="visible")
            record_text = bible_record.inner_text().lower()
            assert "ai-assisted public beta · not formally reviewed scholarship" in record_text
            assert "transcript reuse permission is not verified" not in record_text
            assert "public beta research: ai-assisted observation drafted" not in record_text
            assert bible_record.locator(".unified-research-draft").count() == 0

            detail_button = bible_record.locator(".unified-research-detail")
            detail_button.scroll_into_view_if_needed()
            detail_button.click()
            page.wait_for_function(
                "() => document.querySelector('[data-companion-resource-host]')"
                "?.getAttribute('aria-busy') === 'false'"
            )
            page.wait_for_function(
                """title => document.querySelector(
                  '[data-companion-resource-host] .companion-detail-body h3'
                )?.textContent.trim() === title""",
                arg="Naked Bible 109: John 10, gods or Men?",
            )
            detail_text = page.locator("[data-companion-resource-host]").inner_text()
            assert "Public beta research · AI-assisted · not formally reviewed scholarship" in detail_text
            assert "Public beta disclosure" in detail_text
            assert "Transcript reuse permission is not verified." in detail_text
            assert "Verification status" in detail_text
            assert "Interpretive qualification" in detail_text
            assert "Source locator" in detail_text
            assert "Official transcript" in detail_text
            links = page.locator("[data-companion-resource-host] a")
            assert links.count() >= 2
            for index in range(links.count()):
                link = links.nth(index)
                assert link.get_attribute("target") == "_blank"
                assert link.get_attribute("rel") == "noopener noreferrer"

            back = page.locator("[data-companion-back]")
            back.click()
            page.wait_for_function(
                "() => window.BHFStudyCompanion?.getState?.().resource === 'browse_research' "
                "&& document.querySelector('.unified-research-library')?.offsetParent"
            )
            assert page.locator(".unified-research-library").is_visible()
            assert "John 10:11,34" in page.locator(".unified-research-header h3").inner_text()
            assert page.evaluate(
                "() => window.BHFStudySelection?.getState?.().reference"
            ) == "John 10:11,34"

            _assert_no_security_or_script_errors(errors)


def test_webkit_stale_companion_response_cannot_replace_newer_explore_context(webkit_base_url):
    with playwright_sync.sync_playwright() as playwright:
        with _webkit_page(
            playwright,
            base_url=webkit_base_url,
            mobile=False,
            block_service_workers=True,
        ) as (page, _errors):
            held = []

            def handler(route):
                parsed = urlparse(route.request.url)
                query = parse_qs(parsed.query)
                if (
                    query.get("book") == ["John"]
                    and query.get("chapter") == ["10"]
                    and not held
                ):
                    held.append(route)
                    return
                route.continue_()

            page.route("**/api/study/companion-context*", handler)
            _open_chapter(page, webkit_base_url, "John", 10)
            deadline = time.monotonic() + 20
            while not held and time.monotonic() < deadline:
                page.wait_for_timeout(50)
            assert held, "The John 10 companion context request was not intercepted"

            page.select_option('[data-testid="chapter-input"]', "11")
            page.wait_for_function(
                """() => {
                  const state = window.BHFStudySelection?.getState?.();
                  return state?.book === 'John'
                    && String(state.chapter) === '11'
                    && !(state.selectedVerses || []).length;
                }"""
            )
            _open_explore(page)
            assert _wait_for_discovery(page, ["nbp342-draft-01"]) == ["nbp342-draft-01"]
            assert _scope_note(page) == (
                "Showing chapter-wide research for John 11. Select a verse to narrow results."
            )

            try:
                held[0].continue_()
            except Exception:
                pass
            page.wait_for_timeout(500)
            assert _scope_note(page) == (
                "Showing chapter-wide research for John 11. Select a verse to narrow results."
            )
            assert _discovery_ids(page) == ["nbp342-draft-01"]
            assert "Naked Bible 109" not in page.locator(DISCOVERY_SECTION).inner_text()
