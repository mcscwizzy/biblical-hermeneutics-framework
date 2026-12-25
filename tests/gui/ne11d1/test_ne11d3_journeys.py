from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.gui.pages import HomePage
from tests.gui.ne11d1.test_real_ckl_handoff import (
    _select_verses,
    _render_real_projection,
    _return_to_origin,
)


def _companion_async_request_counts(driver):
    return driver.execute_script(
        """
        const names = performance.getEntriesByType('resource').map(entry => entry.name);
        const count = fragment => names.filter(name => name.includes(fragment)).length;
        return {
          trails: count('/api/research/trails'),
          preview: count('/api/research/naked-bible/editorial-preview/passages'),
        };
        """
    )


def _wait_companion_overview_settled(driver, wait, reference, baseline):
    """Wait for the asynchronous overview sections that sit above Dig Deeper."""

    wait.until(lambda browser: browser.execute_script(
        """
        const panel = document.querySelector('[data-study-companion]');
        const record = window.BHFStudyCompanion?.getContextRecord?.();
        if (!panel || record?.status !== 'ready' || record.context?.reference !== arguments[0]) return false;
        const text = panel.textContent || '';
        if (text.includes('Looking for research linked') || text.includes('Loading local draft research')) return false;
        const names = performance.getEntriesByType('resource').map(entry => entry.name);
        const count = fragment => names.filter(name => name.includes(fragment)).length;
        if (count('/api/research/trails') <= arguments[1].trails) return false;
        if (window.BHFRuntimeConfig?.editorialPreviewEnabled === true
          && count('/api/research/naked-bible/editorial-preview/passages') <= arguments[1].preview) {
          return false;
        }
        return true;
        """,
        reference,
        baseline,
    ))


def test_narrative_explorer_discovery_and_focused_category_history(driver, base_url, artifacts_dir):
    wait = WebDriverWait(driver, 90)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    baseline = _companion_async_request_counts(driver)
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value("Genesis")
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("1")
    wait.until(lambda b: b.execute_script("return window.BHFStudySelection?.getState?.().reference === 'Genesis 1'"))
    _wait_companion_overview_settled(driver, wait, "Genesis 1", baseline)
    page.click('[data-testid="companion-narrative-explorer"]')

    explorer = wait.until(lambda b: b.find_element(By.CSS_SELECTOR, ".narrative-explorer"))
    cards = explorer.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card")
    assert len(cards) == 6
    assert not explorer.find_elements(By.CSS_SELECTOR, "article.narrative-explorer-item")
    assert "Current passage: Genesis 1" not in explorer.text
    assert "Genesis 1" in explorer.find_element(By.CSS_SELECTOR, ".narrative-explorer-header h3").get_attribute("aria-label")
    assert "Follow a Connection" in explorer.text
    assert driver.save_screenshot(str(artifacts_dir / "ui03-discovery-desktop.png"))

    explorer.find_element(By.CSS_SELECTOR, '[data-section-id="themes_biblical_connections"]').click()
    wait.until(lambda b: b.find_element(By.CSS_SELECTOR, ".narrative-explorer-header h3").text == "Themes & Biblical Connections")
    assert driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-category-controls").is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-related-passages").is_displayed()
    assert driver.save_screenshot(str(artifacts_dir / "ui03-connections-desktop.png"))

    driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-back-topics").click()
    wait.until(lambda b: b.find_elements(By.CSS_SELECTOR, ".narrative-explorer-topic-choices"))
    driver.forward()
    wait.until(lambda b: b.find_element(By.CSS_SELECTOR, ".narrative-explorer-header h3").text == "Themes & Biblical Connections")
    driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-return-passage").click()
    wait.until(lambda b: b.find_elements(By.CSS_SELECTOR, ".narrative-explorer-topic-choices"))
    assert driver.execute_script("return window.BHFStudySelection?.getState?.().reference") == "Genesis 1"

    driver.set_window_size(390, 844)
    wait.until(lambda b: b.execute_script("return window.innerWidth === 390"))
    explorer = wait.until(lambda b: b.find_element(By.CSS_SELECTOR, ".narrative-explorer"))
    cards = explorer.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card")
    assert len(cards) == 6
    assert driver.execute_script("return document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert driver.save_screenshot(str(artifacts_dir / "ui03-discovery-mobile.png"))


def test_exodus_geography_and_cosmic_categories_keep_distinct_availability(driver, base_url):
    wait = WebDriverWait(driver, 90)
    HomePage(driver, wait, base_url).open().wait_loaded()
    _select_verses(driver, wait, "Exodus", 3, [2])
    wait.until(lambda b: b.execute_script(
        "return window.BHFStudyCompanion?.getContext?.()?.reference === 'Exodus 3:2'"
    ))
    driver.find_element(By.CSS_SELECTOR, '[data-testid="companion-narrative-explorer"]').click()
    explorer = wait.until(lambda b: b.find_element(By.CSS_SELECTOR, ".narrative-explorer"))
    assert len(explorer.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card")) == 6
    assert "Current passage: Exodus 3:2" not in explorer.text
    assert "Exodus 3:2" in explorer.find_element(By.CSS_SELECTOR, ".narrative-explorer-header h3").get_attribute("aria-label")

    section_states = driver.execute_async_script(
        """
        const done = arguments[0];
        window.BHFNarrativeExplorer.load(window.BHFStudySelection.getState()).then(projection => done(
          Object.fromEntries((projection.sections || []).map(section => [section.id, {
            state: section.state,
            itemCount: (section.item_ids || []).length,
          }]))
        )).catch(error => done({error: String(error)}));
        """
    )
    assert section_states["biblical_geography"]["state"] == "available", section_states
    assert section_states["biblical_geography"]["itemCount"] > 0, section_states
    assert section_states["divine_council_cosmic_geography"]["state"] == "unknown", section_states

    explorer.find_element(By.CSS_SELECTOR, '[data-section-id="biblical_geography"]').click()
    geography = wait.until(lambda b:b.find_element(
        By.CSS_SELECTOR,
        ".narrative-explorer-empty-topic[data-section-id='biblical_geography']",
    ))
    assert "No findings met this topic's reader criteria." == geography.text
    explorer = driver.find_element(By.CSS_SELECTOR, ".narrative-explorer")
    assert not explorer.find_elements(By.CSS_SELECTOR, ".narrative-explorer-item-action")

    driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-back-topics").click()
    explorer = wait.until(lambda b:b.find_element(By.CSS_SELECTOR, ".narrative-explorer-topic-choices"))
    cosmic_card = explorer.find_element(By.CSS_SELECTOR, '[data-section-id="divine_council_cosmic_geography"]')
    cosmic_card.click()
    cosmic = wait.until(lambda b:b.find_element(
        By.CSS_SELECTOR,
        ".narrative-explorer-empty-topic[data-section-id='divine_council_cosmic_geography']",
    ))
    assert "No findings are assigned to this topic in the completed source lookup; some linked records may not be classified for it." == cosmic.text
    assert not driver.find_elements(By.CSS_SELECTOR, ".narrative-explorer-item-action")
    assert "Open map" not in cosmic.text
    assert not any(token in cosmic.text.lower() for token in ("latitude", "longitude", "coordinates"))

    driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-return-passage").click()
    wait.until(lambda b: b.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card"))
    assert driver.execute_script("return window.BHFStudySelection?.getState?.().reference") == "Exodus 3:2"


def test_acts_authored_psalm_route_and_return(driver, base_url):
    driver.set_window_size(1440, 1200)
    wait = WebDriverWait(driver, 90)
    HomePage(driver, wait, base_url).open().wait_loaded()
    _select_verses(driver, wait, "Acts", 2, [34, 35])
    wait.until(lambda b: b.execute_script("return window.BHFStudyCompanion?.getContext?.()?.reference === 'Acts 2:34-35'"))
    result = _render_real_projection(driver)
    assert result["queryStatus"] == "complete", result
    assert "psalm-110-acts-2-enthronement" not in result["bridgeRoutes"]
    assert len(result["authoredRoutes"]) >= 2, result
    assert result["matches"] == [] and result["actionCount"] == 0, result
    psalm_routes = [
        route for route in result["authoredRouteDetails"]
        if route["destinationPassage"] == "Psalm 110:1-7"
    ]
    assert psalm_routes
    assert all(route["relationshipCategory"] == "later_canonical_reception" for route in psalm_routes)
    expected_sources = {
        "ckl:messiah-theme#source:luke-24",
        "ckl:messiah-theme#source:psalm-110",
        "ckl:resurrection-theme#source:1-corinthians-15",
    }
    assert any(expected_sources <= set(route["supportingSourceIds"]) for route in psalm_routes)
    driver.find_element(By.CSS_SELECTOR, '[data-testid="companion-narrative-explorer"]').click()
    wait.until(lambda b: b.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card"))
    driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-follow-connection").click()
    article = wait.until(lambda b: next((a for a in b.find_elements(By.CSS_SELECTOR, '.narrative-explorer-related-passage') if 'Psalm 110' in a.text), False))
    details = article.find_element(By.CSS_SELECTOR, ".narrative-explorer-related-passage-details")
    driver.execute_script("arguments[0].open = true;", details)
    detail_text = details.text
    assert "Cited sources" in detail_text
    assert "Later use of Scripture" in article.text
    assert "separately authored reverse edge" in article.text
    assert "later Christian reception" in article.text
    button = article.find_element(By.CSS_SELECTOR, "button[data-narrative-focus-id^='related-passage:']")
    button.click()
    wait.until(lambda b: b.execute_script("return window.BHFStudySelection?.getState?.().book === 'Psalms' && window.BHFStudySelection?.getState?.().chapter === 110"))
    wait.until(lambda b: b.execute_script(
        """
        const trail = window.history.state?.bhfStudyCompanion?.trail;
        const nodes = Array.isArray(trail?.nodes) ? trail.nodes : [];
        const active = nodes[trail?.activeIndex];
        return active?.kind === 'passage'
          && active?.selection?.book === 'Psalms'
          && active?.selection?.chapter === 110;
        """
    ))
    driver.back()
    wait.until(lambda b: b.execute_script("return window.BHFStudySelection?.getState?.().reference === 'Acts 2:34-35'"))
    driver.forward()
    wait.until(lambda b: b.execute_script("return window.BHFStudySelection?.getState?.().book === 'Psalms' && window.BHFStudySelection?.getState?.().chapter === 110"))
    _return_to_origin(driver, wait, "Acts 2:34-35", [34, 35])


def test_psalm_22_generic_cross_references_do_not_promote_held_bridge(driver, base_url):
    driver.set_window_size(1440, 1200)
    wait = WebDriverWait(driver, 90)
    HomePage(driver, wait, base_url).open().wait_loaded()
    _select_verses(driver, wait, "Psalms", 22, [1])
    wait.until(lambda b: b.execute_script("return window.BHFStudyCompanion?.getContext?.()?.reference === 'Psalms 22:1'"))
    result = _render_real_projection(driver)
    assert result["queryStatus"] == "complete"
    assert result["bridgeRoutes"] == [] and result["matches"] == [] and result["actionCount"] == 0
    driver.find_element(By.CSS_SELECTOR, '[data-testid="companion-narrative-explorer"]').click()
    follow = wait.until(lambda b: b.find_element(By.CSS_SELECTOR, ".narrative-explorer-follow-connection"))
    follow.click()
    wait.until(lambda b: b.find_element(
        By.CSS_SELECTOR,
        ".narrative-explorer-header h3",
    ).text == "Themes & Biblical Connections")
    explorer = driver.find_element(By.CSS_SELECTOR, ".narrative-explorer")
    assert not explorer.find_elements(By.CSS_SELECTOR, ".narrative-explorer-related-passages")
    assert not explorer.find_elements(
        By.CSS_SELECTOR,
        "button[data-narrative-focus-id^='related-passage:']",
    )


def test_real_jonah_verification_interrupted_by_chapter_change(driver, base_url):
    from selenium.webdriver.support.ui import Select
    from tests.gui.ne11d1.test_real_ckl_handoff import _context_identity

    driver.set_window_size(1440, 1200)
    wait = WebDriverWait(driver, 90)
    HomePage(driver, wait, base_url).open().wait_loaded()
    _select_verses(driver, wait, "Jonah", 1, [17])
    wait.until(lambda b: _context_identity(b, "jonah-three-days")["cited"])
    driver.execute_script("""
      const original = window.fetch;
      window.ne11d3Release = null;
      window.ne11d3RequestOutcomes = [];
      window.ne11d3HeldOutcome = null;
      window.fetch = function(input, options) {
        const request = original.call(this, input, options);
        if (!String(input).includes('/api/narrative-explorer/v1/passages/')) return request;
        const signal = options?.signal;
        const outcome = {status: null, bodyBytes: null, abortObserved: false, released: false};
        window.ne11d3RequestOutcomes.push(outcome);
        if (window.ne11d3HeldOutcome) return request;
        window.ne11d3HeldOutcome = outcome;
        signal?.addEventListener('abort', () => { outcome.abortObserved = true; }, {once: true});
        return request.then(async response => {
          outcome.status = response.status;
          outcome.bodyBytes = (await response.clone().arrayBuffer()).byteLength;
          return new Promise(resolve => {
            window.ne11d3Release = () => { outcome.released = true; resolve(response); };
          });
        });
      };
    """)
    driver.find_element(By.CSS_SELECTOR, '[data-testid="companion-narrative-explorer"]').click()
    wait.until(lambda b: b.execute_script("return window.ne11d3Release !== null"))
    outcome = driver.execute_script("return window.ne11d3HeldOutcome")
    assert outcome and outcome["status"] == 200 and outcome["bodyBytes"] > 0, outcome
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("2")
    wait.until(lambda b: b.execute_script("return window.BHFStudySelection?.getState?.().chapter === 2"))
    outcome = driver.execute_script("return window.ne11d3HeldOutcome")
    assert outcome["abortObserved"] is True, outcome
    driver.execute_script("window.ne11d3Release();")
    wait.until(lambda b: b.execute_script(
        "return window.BHFStudySelection?.getState?.().reference === 'Jonah 2';"
    ))
    wait.until(lambda b: "Jonah 2" in b.find_element(
        By.CSS_SELECTOR, ".narrative-explorer-header h3"
    ).get_attribute("aria-label"))
    assert not driver.find_elements(
        By.CSS_SELECTOR,
        '.narrative-explorer-related-passage[data-route-id="jonah-1-17-matthew-12-40-sign-of-jonah"][aria-current="true"]',
    )
    trail = driver.execute_script("return window.history.state?.bhfStudyCompanion?.trail || null")
    assert trail is not None and trail["activeIndex"] == 0, trail
    assert {node.get("reference") for node in trail.get("nodes", [])} == {"Jonah 2"}, trail
    outcome = driver.execute_script("return window.ne11d3HeldOutcome")
    assert outcome["released"] is True and outcome["abortObserved"] is True, outcome
    print("NE11D4_CANCELLED_ACTIVATION=" + str(outcome), flush=True)
