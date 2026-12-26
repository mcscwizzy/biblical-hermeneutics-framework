from __future__ import annotations

import pytest

from tests.playwright.support import (
    DEFAULT_RESEARCH_TIMEOUT_MS,
    capture_screenshot,
    open_home,
    select_passage,
    set_viewport,
)


playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="Playwright Chromium tests require the optional playwright dependency.",
)
expect = playwright_sync.expect

pytestmark = [pytest.mark.playwright]


def _companion_async_request_counts(page):
    return page.evaluate(
        """
        () => {
          const names = performance.getEntriesByType('resource')
            .map(entry => entry.name);
          const count = fragment => names.filter(name => name.includes(fragment)).length;
          return {
            trails: count('/api/research/trails'),
            preview: count('/api/research/naked-bible/editorial-preview/passages'),
          };
        }
        """
    )


def _wait_companion_overview_settled(page, reference, baseline):
    """Wait for the asynchronous overview sections that sit above Dig Deeper."""

    page.wait_for_function(
        """
        (args) => {
          const panel = document.querySelector('[data-study-companion]');
          const record = window.BHFStudyCompanion?.getContextRecord?.();
          if (!panel || record?.status !== 'ready'
            || record.context?.reference !== args.reference) return false;
          const text = panel.textContent || '';
          if (text.includes('Looking for research linked')
            || text.includes('Loading local draft research')) return false;
          const names = performance.getEntriesByType('resource')
            .map(entry => entry.name);
          const count = fragment => names.filter(name => name.includes(fragment)).length;
          if (count('/api/research/trails') <= args.baseline.trails) return false;
          if (window.BHFRuntimeConfig?.editorialPreviewEnabled === true
            && count('/api/research/naked-bible/editorial-preview/passages')
              <= args.baseline.preview) {
            return false;
          }
          return true;
        }
        """,
        arg={"reference": reference, "baseline": baseline},
        timeout=DEFAULT_RESEARCH_TIMEOUT_MS,
    )


def test_narrative_explorer_discovery_and_focused_category_history(
    page, explorer_preview_app_base_url, artifacts_dir
):
    set_viewport(page, 1440, 1400, False)
    open_home(page, explorer_preview_app_base_url)
    baseline = _companion_async_request_counts(page)
    select_passage(page, "Genesis", "1")
    page.wait_for_function(
        "() => window.BHFStudySelection?.getState?.().reference === 'Genesis 1'"
    )
    _wait_companion_overview_settled(page, "Genesis 1", baseline)
    page.locator('[data-testid="companion-narrative-explorer"]').click()

    explorer = page.locator(".narrative-explorer")
    expect(explorer).to_be_visible()
    cards = explorer.locator(".narrative-explorer-category-card")
    expect(cards).to_have_count(6)
    expect(explorer.locator("article.narrative-explorer-item")).to_have_count(0)
    explorer_text = explorer.inner_text()
    assert "Current passage: Genesis 1" not in explorer_text
    header_label = explorer.locator(
        ".narrative-explorer-header h3"
    ).get_attribute("aria-label")
    assert header_label and "Genesis 1" in header_label, header_label
    assert "Follow a Connection" in explorer_text
    capture_screenshot(page, artifacts_dir / "ui03-discovery-desktop.png")

    explorer.locator('[data-section-id="themes_biblical_connections"]').click()
    expect(explorer.locator(".narrative-explorer-header h3")).to_have_text(
        "Themes & Biblical Connections"
    )
    expect(
        page.locator(".narrative-explorer-category-controls")
    ).to_be_visible()
    expect(page.locator(".narrative-explorer-related-passages")).to_be_visible()
    capture_screenshot(page, artifacts_dir / "ui03-connections-desktop.png")

    page.locator(".narrative-explorer-back-topics").click()
    expect(page.locator(".narrative-explorer-topic-choices").first).to_be_visible()
    page.go_forward()
    expect(page.locator(".narrative-explorer-header h3")).to_have_text(
        "Themes & Biblical Connections"
    )
    page.locator(".narrative-explorer-return-passage").click()
    expect(page.locator(".narrative-explorer-topic-choices").first).to_be_visible()
    assert (
        page.evaluate("() => window.BHFStudySelection?.getState?.().reference")
        == "Genesis 1"
    )

    set_viewport(page, 390, 844, True)
    page.wait_for_function("() => window.innerWidth === 390")
    explorer = page.locator(".narrative-explorer")
    expect(explorer).to_be_visible()
    expect(explorer.locator(".narrative-explorer-category-card")).to_have_count(6)
    assert page.evaluate(
        "() => document.documentElement.scrollWidth "
        "<= document.documentElement.clientWidth"
    )
    capture_screenshot(page, artifacts_dir / "ui03-discovery-mobile.png")
