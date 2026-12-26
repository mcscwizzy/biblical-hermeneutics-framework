from __future__ import annotations

import pytest

from tests.playwright.support import (
    DEFAULT_RESEARCH_TIMEOUT_MS,
    capture_screenshot,
    open_home,
    select_passage,
    set_theme,
    set_viewport,
)


playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="Playwright Chromium tests require the optional playwright dependency.",
)
expect = playwright_sync.expect

pytestmark = [pytest.mark.playwright]


def _capture(page, artifacts_dir, name: str) -> None:
    capture_screenshot(page, artifacts_dir / "phase5d4" / name)


def test_phase5d4_representative_navigation_screens(
    page, explorer_preview_app_base_url, artifacts_dir
):
    set_viewport(page, 1440, 1100, False)
    open_home(page, explorer_preview_app_base_url)
    set_theme(page, "light")
    _capture(page, artifacts_dir, "bible-reader-navigation.png")

    select_passage(page, "Psalms", "82")
    page.locator('[data-testid="app-dock-notes"]').click()
    page.wait_for_function(
        "() => document.body.dataset.appSection === 'notes'"
    )
    page.locator('[data-testid="recent-tab"]').click()
    expect(page.locator("#workspace-pane-recent")).to_be_visible()
    expect(
        page.locator("#workspace-pane-recent [data-recent-passage]").first
    ).to_be_attached()
    _capture(page, artifacts_dir, "my-study.png")

    page.locator('[data-testid="app-dock-explore"]').click()
    page.wait_for_function(
        "() => window.BHFStudyCompanion?.getState?.().mode === 'explore'"
    )
    expect(page.locator("[data-companion-explore-catalogue]")).to_be_attached()
    _capture(page, artifacts_dir, "explore-research-library.png")

    page.locator('[data-testid="app-dock-bible"]').click()
    page.wait_for_function(
        "() => document.body.dataset.appSection === 'bible'"
    )
    set_viewport(page, 390, 844, True)
    select_passage(page, "1 Kings", "2")
    page.locator(
        '#chapter-reader .reader-pane.is-active '
        '[data-verse="1"] [data-verse-select]'
    ).click()
    page.wait_for_function(
        "() => window.BHFStudySelection.getState().selectedVerses.includes(1)"
    )
    panel = page.locator("[data-study-companion]")
    expect(panel).to_have_attribute("data-companion-state", "peek")
    page.locator('.companion-peek[data-companion-state-control="study"]').click()
    expect(panel).to_have_attribute("data-companion-state", "study")
    expect(page.locator("[data-companion-overview]")).to_be_visible()
    set_theme(page, "light")
    _capture(page, artifacts_dir, "study-companion.png")

    page.locator('[data-testid="companion-narrative-explorer"]').click()
    deeper_state = page.wait_for_function(
        """
        () => {
          const categories = document.querySelectorAll(
            '.narrative-explorer-category-card'
          );
          if (categories.length) {
            return {state: 'ready', categories: categories.length};
          }
          const host = document.querySelector('[data-companion-resource-host]');
          if (!host) return false;
          const errors = host.querySelectorAll(
            ".companion-detail-error, [role='alert']"
          );
          if (errors.length) {
            return {
              state: 'error',
              text: host.innerText,
              ariaBusy: host.getAttribute('aria-busy'),
            };
          }
          return false;
        }
        """,
        timeout=DEFAULT_RESEARCH_TIMEOUT_MS,
    ).json_value()
    assert deeper_state["state"] == "ready", deeper_state
    _capture(page, artifacts_dir, "dig-deeper.png")

    page.locator("[data-companion-back]").click()
    expect(page.locator("[data-companion-overview]")).to_be_visible()
    page.locator('[data-companion-state-control="closed"]').click()
    expect(panel).to_have_attribute("data-companion-state", "closed")
    select_passage(page, "Psalms", "82")
    page.locator(
        '#chapter-reader .reader-pane.is-active '
        '[data-verse="1"] [data-verse-select]'
    ).click()
    page.wait_for_function(
        "() => window.BHFStudySelection.getState().selectedVerses.includes(1)"
    )
    expect(panel).to_have_attribute("data-companion-state", "peek")
    page.locator('.companion-peek[data-companion-state-control="study"]').click()
    expect(panel).to_have_attribute("data-companion-state", "study")

    browse_drafts = page.locator("[data-editorial-preview-browse]")
    browse_drafts.wait_for(
        state="visible", timeout=DEFAULT_RESEARCH_TIMEOUT_MS
    )
    set_theme(page, "dark")
    browse_drafts.click()
    draft_entry = page.locator(
        '[data-companion-detail-source="editorial_preview"]'
    ).first
    draft_entry.wait_for(
        state="visible", timeout=DEFAULT_RESEARCH_TIMEOUT_MS
    )
    draft_entry.click()
    expect(page.locator("[data-companion-resource-host]")).to_contain_text(
        "Local editorial draft", timeout=DEFAULT_RESEARCH_TIMEOUT_MS
    )
    _capture(page, artifacts_dir, "naked-bible-draft-observation.png")
