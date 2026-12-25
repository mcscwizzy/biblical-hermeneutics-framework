from __future__ import annotations

import pytest
import requests

from tests.playwright.support import (
    DEFAULT_RESEARCH_TIMEOUT_MS,
    capture_screenshot,
    open_home,
    select_passage,
    set_viewport,
    wait_for_panel_animations_idle,
)


playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="Playwright Chromium tests require the optional playwright dependency.",
)
expect = playwright_sync.expect

pytestmark = [pytest.mark.playwright]


@pytest.mark.parametrize(
    ("width", "height", "mobile", "label"),
    [(1440, 1200, False, "desktop"), (390, 844, True, "mobile")],
)
def test_kephale_record_is_discoverable_through_canonical_research_navigation(
    page, explorer_app_base_url, artifacts_dir, width, height, mobile, label
):
    set_viewport(page, width, height, mobile)
    open_home(page, explorer_app_base_url)
    select_passage(page, "1 Corinthians", "11")
    page.locator(
        '#chapter-reader .reader-pane.is-active [data-verse="3"] [data-verse-select]'
    ).click()
    page.wait_for_function(
        "() => window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '3'"
    )

    peek = page.locator('.companion-peek[data-companion-state-control="study"]')
    overview_actions = page.locator(".companion-overview-actions").first
    # Wait until the companion shows the peek control or is already in a sheet
    # state, then expand the peek sheet before interacting with the overview.
    page.wait_for_function(
        """
        () => {
          const panel = document.querySelector('[data-study-companion]');
          const peek = document.querySelector(
            '.companion-peek[data-companion-state-control="study"]'
          );
          const visible = (element) => Boolean(element) && !element.hidden
            && element.getClientRects().length > 0;
          if (visible(peek)) return true;
          return ['study', 'full'].includes(panel?.dataset.companionState);
        }
        """
    )
    if peek.is_visible():
        wait_for_panel_animations_idle(page)
        peek.click()
    expect(overview_actions).to_be_visible(timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    wait_for_panel_animations_idle(page)

    explorer_entry = page.locator('[data-testid="companion-narrative-explorer"]')
    expect(explorer_entry).to_be_visible(timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    expect(explorer_entry).to_be_enabled()
    page.evaluate(
        """
        () => {
          window.__ed1cFetches = [];
          const fetch = window.fetch.bind(window);
          window.fetch = (...args) => {
            const request = {url: String(args[0]), startedAt: performance.now()};
            window.__ed1cFetches.push(request);
            return fetch(...args).then(response => {
              request.status = response.status;
              request.duration = Math.round(performance.now() - request.startedAt);
              return response;
            }, error => {
              request.error = String(error);
              request.duration = Math.round(performance.now() - request.startedAt);
              throw error;
            });
          };
        }
        """
    )
    explorer_entry.click()
    explorer = page.locator(".narrative-explorer")
    try:
        expect(explorer).to_be_visible(timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    except AssertionError as exc:
        state = page.evaluate(
            """
            () => {
              const host = document.querySelector('[data-companion-resource-host]');
              return {
                selection: window.BHFStudySelection?.getState?.()?.reference || '',
                explorerEnabled: window.BHFRuntimeConfig?.narrativeExplorerEnabled,
                rootCount: document.querySelectorAll('.narrative-explorer').length,
                host: host?.textContent?.trim()?.slice(0, 400) || '',
                fetches: window.__ed1cFetches || [],
                requests: performance.getEntriesByType('resource')
                  .filter(entry => entry.name.includes('/api/narrative-explorer/'))
                  .map(entry => ({
                    name: entry.name,
                    duration: Math.round(entry.duration),
                  })),
              };
            }
            """
        )
        raise AssertionError(
            "Narrative Explorer did not finish opening for the visible entry: "
            f"{state}"
        ) from exc
    expect(
        explorer.locator(
            'button[data-narrative-focus-id="item:ckl:1-corinthians#claim:1cor-kephale"]'
        )
    ).to_have_count(0)
    capture_screenshot(page, artifacts_dir / f"ed1c-kephale-{label}-overview.png")

    page.locator("[data-companion-back]").click()
    expect(overview_actions).to_be_visible(timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    # The category preview intentionally omits this unassigned claim. Open the
    # existing Canonical Knowledge search workspace, then use its visible
    # search and record-detail controls to find the complete CKL object.
    page.evaluate(
        """
        () => {
          window.BHFStudyCompanion.showPersonalResource(
            'canonical-browser', 'Canonical Knowledge'
          );
          window.BHFStudyActions.openWorkspaceTab('context');
        }
        """
    )
    search = page.locator('[data-testid="canonical-search-input"]')
    expect(search).to_be_visible(timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    search.fill("Kephale")
    page.locator('[data-testid="canonical-search-button"]').click()
    result = page.locator(
        '[data-canonical-browser-results] [data-canonical-object-id="1-corinthians"]'
    )
    expect(result).to_contain_text("1 Corinthians", timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    view_button = result.locator('[data-testid="canonical-result-view-button"]')
    expect(view_button).to_be_visible(timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    view_button.click()

    detail_title = page.locator(
        "#canonical-context-modal [data-canonical-detail-title]"
    )
    expect(detail_title).to_have_text(
        "1 Corinthians", timeout=DEFAULT_RESEARCH_TIMEOUT_MS
    )
    response = requests.get(
        f"{explorer_app_base_url}/api/canonical/objects/1-corinthians", timeout=90
    )
    assert response.status_code == 200
    canonical_record = response.json()
    assert canonical_record["id"] == "1-corinthians"
    claim_data = next(
        item for item in canonical_record["claims"] if item["id"] == "1cor-kephale"
    )
    assert claim_data["claim_type"] == "lexical"
    assert "Kephale means head" in claim_data["claim"]
    assert claim_data["scripture_references"] == ["1 Corinthians 11:3"]
    assert claim_data["certainty"] == "disputed"
    assert claim_data["dispute_status"] == "lexical_uncertainty"
    assert claim_data["source_ids"] == ["bdag", "thiselton-1cor"]
    source_ids = {source["id"] for source in canonical_record["sources"]}
    assert set(claim_data["source_ids"]) <= source_ids

    source_cards = page.locator(
        "#canonical-context-modal [data-canonical-detail-sources] .canonical-source-card"
    )
    expect(source_cards.first).to_be_visible(timeout=DEFAULT_RESEARCH_TIMEOUT_MS)
    source_titles = set(source_cards.locator("h4").all_inner_texts())
    cited_sources = {
        source["id"]: source["title"]
        for source in canonical_record["sources"]
        if source["id"] in claim_data["source_ids"]
    }
    assert set(cited_sources) == set(claim_data["source_ids"])
    assert set(cited_sources.values()) <= source_titles

    layout = page.evaluate(
        """
        () => {
          const detail = document.querySelector(
            '#canonical-context-modal .canonical-browser-detail-card'
          );
          const bounds = detail.getBoundingClientRect();
          return {
            innerWidth: window.innerWidth,
            viewportWidth: document.documentElement.clientWidth,
            documentWidth: document.documentElement.scrollWidth,
            detailLeft: bounds.left,
            detailRight: bounds.right,
            detailWidth: bounds.width,
          };
        }
        """
    )
    assert layout["innerWidth"] == width, layout
    assert layout["viewportWidth"] == width, layout
    assert layout["documentWidth"] <= layout["viewportWidth"], layout
    assert (
        layout["detailLeft"] >= 0
        and layout["detailRight"] <= layout["viewportWidth"]
    ), layout
    assert layout["detailWidth"] <= layout["viewportWidth"], layout
    print(
        f"ED1C_READER_ACCEPTANCE_{label}: "
        f"viewport={width}x{height}, research_record='1-corinthians', claim='1cor-kephale', "
        f"exact_anchor='1 Corinthians 11:3', source_ids='bdag,thiselton-1cor', "
        f"document_width={layout['documentWidth']}/{layout['viewportWidth']}px, "
        f"record_width={layout['detailWidth']}px",
        flush=True,
    )
    capture_screenshot(
        page, artifacts_dir / f"ed1c-kephale-{label}-canonical-detail.png"
    )
