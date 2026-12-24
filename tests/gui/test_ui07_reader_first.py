from __future__ import annotations

from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .pages import HomePage
from .viewport import set_viewport


pytestmark = [pytest.mark.gui]


def _wait_target_clickable(driver, wait, by, value: str) -> None:
    def ready(browser):
        element = browser.find_element(by, value)
        return browser.execute_script(
            """
            const element = arguments[0];
            if (!element || !element.isConnected) return false;
            const panel = element.closest('[data-study-companion]') || document.body;
            if (panel.getAnimations?.().some(animation => animation.playState === 'running')) return false;
            element.scrollIntoView({block: 'center', inline: 'nearest'});
            const rect = element.getBoundingClientRect();
            const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
            return Boolean(hit && (hit === element || element.contains(hit)));
            """,
            element,
        )

    wait.until(ready)
    driver.find_element(by, value).click()


def _wait_library_ready(driver, wait, expected_title: str):
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-header h3"
    ).text == expected_title)
    return driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library")


def test_feature_disabled_overview_keeps_compact_context_and_source_fallback(driver, wait, base_url):
    research_wait = WebDriverWait(driver, 90)
    set_viewport(driver, 390, 844, True)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    driver.execute_script(
        """
        window.__ui07OriginalFetch = window.fetch.bind(window);
        window.fetch = async (input, options) => {
          const raw = input instanceof Request ? input.url : String(input);
          if (new URL(raw, location.href).pathname === '/api/study/companion-context') {
            return new Response(JSON.stringify({reference: 'John 1:1', resources: {}, entities: {}, summaries: {}}), {status: 200, headers: {'Content-Type': 'application/json'}});
          }
          return window.__ui07OriginalFetch(input, options);
        };
        """
    )
    page.click('#chapter-reader .reader-pane.is-active [data-verse="1"] [data-verse-select]')
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getContextRecord()?.status === 'ready';"
    ))
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")
    page.click('[data-passage-action="explore"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")

    assert not driver.execute_script("return window.BHFRuntimeConfig.narrativeExplorerEnabled")
    assert driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]").is_displayed()
    fallback = wait.until(EC.visibility_of_element_located(
        (By.CSS_SELECTOR, "[data-companion-research-fallback]")
    ))
    assert "Narrative research is unavailable here" in fallback.text
    assert not driver.find_elements(By.CSS_SELECTOR, ".companion-dig-deeper .companion-narrative-card")
    assert fallback.find_element(By.CSS_SELECTOR, '[data-companion-resource="understand_passage"]')
    assert fallback.find_element(By.CSS_SELECTOR, '[data-companion-resource="browse_research"]')
    assert not driver.find_elements(By.CSS_SELECTOR, '[data-companion-overview] [data-companion-resource="places_locations"]')
    assert not driver.find_element(By.CSS_SELECTOR, "[data-companion-explore-catalogue]").is_displayed()
    page.click('[data-companion-resource="understand_passage"]')
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-understand-passage], .companion-context-topic-status")))
    assert "Understand the Passage" in driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]").text
    driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
    wait.until(lambda _driver: driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]").is_displayed())

    metrics = driver.execute_script(
        "return {width: innerWidth, body: document.documentElement.scrollWidth, overview: document.querySelector('[data-companion-overview]').scrollWidth};"
    )
    assert metrics["width"] == 390
    assert metrics["body"] <= metrics["width"]
    assert metrics["overview"] <= metrics["width"]

    page.click('[data-companion-resource="browse_research"]')
    library = _wait_library_ready(driver, wait, "Research linked to John 1:1")
    assert library.find_element(By.CSS_SELECTOR, ".unified-research-header h3").text == "Research linked to John 1:1"
    assert library.find_element(By.CSS_SELECTOR, ".unified-research-return").text == "Return to John 1:1"
    assert not library.find_elements(By.CSS_SELECTOR, ".unified-research-collections")
    assert library.find_element(By.CSS_SELECTOR, 'select[name="subject"]').is_displayed()
    library_metrics = driver.execute_script(
        "return {width: innerWidth, body: document.documentElement.scrollWidth, "
        "host: document.querySelector('[data-companion-resource-host]').scrollWidth};"
    )
    assert library_metrics["width"] == 390
    assert library_metrics["body"] <= library_metrics["width"]
    assert library_metrics["host"] <= library_metrics["width"]
    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore' "
        "&& window.BHFStudyCompanion.getState().resource === null;"
    ))
    page.click('[data-companion-explore-catalogue] [data-companion-deeper] button[data-companion-resource="browse_research"]')
    library = _wait_library_ready(driver, research_wait, "Research library")
    assert library.find_element(By.CSS_SELECTOR, ".unified-research-header h3").text == "Research library"
    collection_labels = [
        button.text
        for button in library.find_elements(
            By.CSS_SELECTOR, ".unified-research-collections .unified-research-collection-link"
        )
    ]
    for label in (
        "All research",
        "Archaeology collection",
        "Biblical Geography",
        "Tyndale Study Notes",
        "Naked Bible episode catalogue",
    ):
        assert label in collection_labels, collection_labels
    set_viewport(driver, 1440, 1000, False)
    _wait_target_clickable(
        driver, research_wait, By.XPATH, "//button[normalize-space()='Archaeology collection']"
    )
    research_wait.until(lambda _driver: _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] h3"
    ).text == "Archaeology & Ancient History")
    research_wait.until(lambda _driver: "Archaeology for this Passage" in _driver.find_element(
        By.CSS_SELECTOR, ".companion-archaeology-navigation"
    ).text)
    _wait_target_clickable(
        driver, research_wait, By.XPATH, "//button[normalize-space()='Archaeology for this Passage']"
    )
    research_wait.until(lambda _driver: "No archaeology is linked to John 1:1" in _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host]"
    ).text)
    _wait_target_clickable(
        driver,
        research_wait,
        By.CSS_SELECTOR,
        ".companion-archaeology-navigation button[aria-current='true'] + button",
    )
    research_wait.until(lambda _driver: "Archaeology & Ancient History" in _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host]"
    ).text)
    set_viewport(driver, 390, 844, True)
    _wait_target_clickable(
        driver, research_wait, By.XPATH, "//button[normalize-space()='Archaeology for this Passage']"
    )
    research_wait.until(lambda _driver: "No archaeology is linked to John 1:1" in _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host]"
    ).text)
    navigation_metrics = driver.execute_script(
        "return {width: innerWidth, body: document.documentElement.scrollWidth, nav: document.querySelector('.companion-archaeology-navigation').scrollWidth};"
    )
    assert navigation_metrics["width"] == 390
    assert navigation_metrics["body"] <= navigation_metrics["width"]
    assert navigation_metrics["nav"] <= navigation_metrics["width"]


def test_feature_disabled_context_fallback_explains_offline_lookup(driver, wait, base_url):
    driver.set_window_size(1440, 1000)
    HomePage(driver, wait, base_url).open().wait_loaded()
    cache_state = driver.execute_async_script(
        """
        const done = arguments[0];
        (async () => {
          const path = "/api/study/companion-context";
          const apiEntries = await window.BHFOfflineDB.list("apiResponses");
          const staleApiEntries = apiEntries.filter(entry => {
            const key = String(entry.url || entry.id || "");
            return new URL(key, location.href).pathname === path;
          });
          await Promise.all(staleApiEntries.map(entry => window.BHFOfflineDB.remove("apiResponses", entry.id)));
          window.BHFCompanionContext.clear();
          return {apiEntries: staleApiEntries.length};
        })().then(done, error => done({error: String(error)}));
        """
    )
    assert "error" not in cache_state, cache_state
    try:
        driver.execute_cdp_cmd("Network.enable", {})
        # The service worker can legitimately replay a prior context response
        # from Cache Storage. This case verifies the uncached offline error
        # state, so bypass it after clearing the matching IndexedDB entry.
        driver.execute_cdp_cmd("Network.setBypassServiceWorker", {"bypass": True})
        driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
            "offline": True,
            "latency": 0,
            "downloadThroughput": 0,
            "uploadThroughput": 0,
        })
    except Exception as exc:
        pytest.skip(f"Browser does not support offline network emulation: {exc}")

    try:
        assert driver.execute_script("return navigator.onLine === false")
        driver.find_element(
            By.CSS_SELECTOR,
            '#chapter-reader .reader-pane.is-active [data-verse="2"] [data-verse-select]',
        ).click()
        wait.until(lambda _driver: _driver.execute_script(
            "return window.BHFStudySelection.getState().selectedVerses.includes(2);"
        ))
        wait.until(lambda _driver: _driver.execute_script(
            "return window.BHFStudyCompanion.getContextRecord()?.status === 'error';"
        ))
        driver.find_element(By.CSS_SELECTOR, '[data-companion-resource="understand_passage"]').click()
        status = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-context-topic-status")))
        assert "unavailable offline" in status.text.casefold()
        driver.find_element(By.CSS_SELECTOR, ".companion-back").click()
        fallback = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-research-fallback")))
        browse = fallback.find_element(
            By.CSS_SELECTOR,
            '[data-companion-resource="browse_research"]',
        )
        assert browse.is_displayed()
        browse.click()
        library = wait.until(EC.visibility_of_element_located((
            By.CSS_SELECTOR,
            "[data-companion-resource-host] .unified-research-library",
        )))
        assert library.find_element(By.CSS_SELECTOR, ".unified-research-header h3").text == "Research linked to John 1:2"
        assert library.find_element(By.CSS_SELECTOR, ".unified-research-return").text == "Return to John 1:2"
        assert not library.find_elements(By.CSS_SELECTOR, ".unified-research-collections")
        assert library.find_element(By.CSS_SELECTOR, 'select[name="subject"]').is_displayed()
    finally:
        driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
            "offline": False,
            "latency": 0,
            "downloadThroughput": -1,
            "uploadThroughput": -1,
        })
        driver.execute_cdp_cmd("Network.setBypassServiceWorker", {"bypass": False})
