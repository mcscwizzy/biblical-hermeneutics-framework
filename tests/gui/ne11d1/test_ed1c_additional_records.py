from __future__ import annotations

import pytest
import requests
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport
from tests.gui.ne11d1.test_real_ckl_handoff import _select_verses


pytestmark = [pytest.mark.gui]


@pytest.mark.parametrize(
    ("width", "height", "mobile", "label"),
    [(1440, 1200, False, "desktop"), (390, 844, True, "mobile")],
)
def test_kephale_record_is_discoverable_through_canonical_research_navigation(
    driver, base_url, artifacts_dir, width, height, mobile, label
):
    set_viewport(driver, width, height, mobile)
    wait = WebDriverWait(driver, 90)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    _select_verses(driver, wait, "1 Corinthians", 11, [3])
    peek_selector = '.companion-peek[data-companion-state-control="study"]'
    peek = driver.find_element(By.CSS_SELECTOR, peek_selector)
    if peek.is_displayed():
        page.click(peek_selector)
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR,
        ".companion-overview-actions",
    ).is_displayed())

    wait.until(lambda browser: next((button for button in browser.find_elements(
        By.CSS_SELECTOR,
        '[data-testid="companion-narrative-explorer"]',
    ) if button.is_displayed() and button.is_enabled()), False))
    driver.execute_script(
        """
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
        """
    )
    page.click('[data-testid="companion-narrative-explorer"]')
    try:
        explorer = wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, ".narrative-explorer"))
    except Exception as exc:
        state = driver.execute_script(
            """
            const host = document.querySelector('[data-companion-resource-host]');
            return {
              selection: window.BHFStudySelection?.getState?.()?.reference || '',
              explorerEnabled: window.BHFRuntimeConfig?.narrativeExplorerEnabled,
              rootCount: document.querySelectorAll('.narrative-explorer').length,
              host: host?.textContent?.trim()?.slice(0, 400) || '',
              fetches: window.__ed1cFetches || [],
              requests: performance.getEntriesByType('resource')
                .filter(entry => entry.name.includes('/api/narrative-explorer/'))
                .map(entry => ({name: entry.name, duration: Math.round(entry.duration)})),
            };
            """
        )
        raise AssertionError(f"Narrative Explorer did not finish opening for the visible entry: {state}") from exc
    assert not explorer.find_elements(
        By.CSS_SELECTOR,
        'button[data-narrative-focus-id="item:ckl:1-corinthians#claim:1cor-kephale"]',
    )
    assert driver.save_screenshot(str(artifacts_dir / f"ed1c-kephale-{label}-overview.png"))

    page.click(".companion-back")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR,
        ".companion-overview-actions",
    ).is_displayed())
    # The category preview intentionally omits this unassigned claim. Open the
    # existing Canonical Knowledge search workspace, then use its visible
    # search and record-detail controls to find the complete CKL object.
    driver.execute_script(
        "window.BHFStudyCompanion.showPersonalResource('canonical-browser', 'Canonical Knowledge');"
        "window.BHFStudyActions.openWorkspaceTab('context');"
    )
    search = wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR,
        '[data-testid="canonical-search-input"]',
    ))
    assert search.is_displayed()
    search.send_keys("Kephale")
    page.click('[data-testid="canonical-search-button"]')
    result_selector = '[data-canonical-browser-results] [data-canonical-object-id="1-corinthians"]'
    result = wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, result_selector))
    assert "1 Corinthians" in result.text
    view_button_selector = f'{result_selector} [data-testid="canonical-result-view-button"]'
    wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, view_button_selector).is_displayed())
    page.click(view_button_selector)

    detail_selector = '#canonical-context-modal [data-canonical-detail-title]'
    detail_title = wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, detail_selector))
    wait.until(lambda browser: detail_title.text == "1 Corinthians")
    response = requests.get(f"{base_url}/api/canonical/objects/1-corinthians", timeout=90)
    assert response.status_code == 200
    canonical_record = response.json()
    assert canonical_record["id"] == "1-corinthians"
    claim_data = next(item for item in canonical_record["claims"] if item["id"] == "1cor-kephale")
    assert claim_data["claim_type"] == "lexical"
    assert "Kephale means head" in claim_data["claim"]
    assert claim_data["scripture_references"] == ["1 Corinthians 11:3"]
    assert claim_data["certainty"] == "disputed"
    assert claim_data["dispute_status"] == "lexical_uncertainty"
    assert claim_data["source_ids"] == ["bdag", "thiselton-1cor"]
    source_ids = {source["id"] for source in canonical_record["sources"]}
    assert set(claim_data["source_ids"]) <= source_ids

    source_cards = driver.find_elements(
        By.CSS_SELECTOR,
        "#canonical-context-modal [data-canonical-detail-sources] .canonical-source-card",
    )
    source_titles = {card.find_element(By.TAG_NAME, "h4").text for card in source_cards}
    cited_sources = {
        source["id"]: source["title"]
        for source in canonical_record["sources"]
        if source["id"] in claim_data["source_ids"]
    }
    assert set(cited_sources) == set(claim_data["source_ids"])
    assert set(cited_sources.values()) <= source_titles

    layout = driver.execute_script(
        """
        const detail = document.querySelector('#canonical-context-modal .canonical-browser-detail-card');
        const bounds = detail.getBoundingClientRect();
        return {
          innerWidth: window.innerWidth,
          viewportWidth: document.documentElement.clientWidth,
          documentWidth: document.documentElement.scrollWidth,
          detailLeft: bounds.left,
          detailRight: bounds.right,
          detailWidth: bounds.width,
        };
        """
    )
    assert layout["innerWidth"] == width, layout
    assert layout["viewportWidth"] == width, layout
    assert layout["documentWidth"] <= layout["viewportWidth"], layout
    assert layout["detailLeft"] >= 0 and layout["detailRight"] <= layout["viewportWidth"], layout
    assert layout["detailWidth"] <= layout["viewportWidth"], layout
    print(
        f"ED1C_READER_ACCEPTANCE_{label}: "
        f"viewport={width}x{height}, research_record='1-corinthians', claim='1cor-kephale', "
        f"exact_anchor='1 Corinthians 11:3', source_ids='bdag,thiselton-1cor', "
        f"document_width={layout['documentWidth']}/{layout['viewportWidth']}px, "
        f"record_width={layout['detailWidth']}px",
        flush=True,
    )
    assert driver.save_screenshot(str(artifacts_dir / f"ed1c-kephale-{label}-canonical-detail.png"))
