from __future__ import annotations

import pytest

from tests.playwright.support import (
    open_home,
    set_viewport,
    wait_for_panel_animations_idle,
)


playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="Playwright Chromium tests require the optional playwright dependency.",
)
expect = playwright_sync.expect

pytestmark = [pytest.mark.playwright]


def test_mobile_maps_explorer_opens_visible_map_workspace(page, public_app_base_url):
    set_viewport(page, 390, 844, True)
    open_home(page, public_app_base_url)

    page.locator(
        '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text'
    ).click()
    panel = page.locator("[data-study-companion]")
    expect(panel).to_have_attribute("data-companion-state", "peek")
    # The peek sheet slides up over the dock during its transition. Wait for
    # the sheet to settle before clicking the dock so the click cannot land on
    # the moving sheet instead of Explore.
    wait_for_panel_animations_idle(page)
    page.locator('[data-testid="app-dock-explore"]').click()
    page.wait_for_function(
        "() => window.BHFStudyCompanion?.getState?.().mode === 'explore'"
    )
    expect(panel).to_have_attribute("data-companion-state", "study")

    page.locator("[data-companion-deeper]").get_by_role(
        "button", name="Research Library"
    ).click()
    library = page.locator(
        "[data-companion-resource-host] .unified-research-library"
    )
    expect(library).to_be_visible()
    # This journey only needs the synchronously rendered collection controls.
    # Do not wait for the asynchronous research results request to finish;
    # opening Biblical Geography does not depend on those results.
    maps_entry = page.locator(".unified-research-collections").get_by_role(
        "button", name="Biblical Geography", exact=True
    )
    expect(maps_entry).to_be_visible()
    maps_entry.click()
    expect(page.locator('[data-workspace-tab="maps"]')).to_have_attribute(
        "aria-selected", "true"
    )
    expect(page.locator("#map-panel")).to_be_visible()
    expect(panel).to_have_attribute("data-companion-state", "full")

    page.locator('[data-companion-state-control="closed"]').click()
    expect(panel).to_have_attribute("data-companion-state", "closed")
