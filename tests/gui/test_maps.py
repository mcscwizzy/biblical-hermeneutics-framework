from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .pages import HomePage, MapsPage


pytestmark = [pytest.mark.gui]


def _assert_no_severe_browser_errors(driver):
    try:
        logs = driver.get_log("browser")
    except Exception:
        return
    severe = [entry for entry in logs if entry.get("level") == "SEVERE"]
    assert not severe, severe


def test_maps_tab_loads(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().wait_loaded()
    page = MapsPage(driver, wait, base_url)
    page.open_maps()
    assert page.find('[data-testid="map-search-input"]').is_displayed()
    assert page.find('[data-testid="map-search-button"]').is_displayed()
    assert page.find("#map-panel").is_displayed()


def test_browse_research_opens_visible_maps_workspace(driver, wait, base_url):
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))
    page.click('[data-companion-deeper] button[data-companion-resource="browse_research"]')
    wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"))
    )
    wait.until(lambda _driver: _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")
    maps_link = wait.until(
        EC.element_to_be_clickable((
            By.XPATH,
            "//*[contains(@class, 'unified-research-collections')]//button[normalize-space()='Biblical Geography']",
        ))
    )
    maps_link.click()

    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, "#map-panel").is_displayed())
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, "#map-search-results").is_displayed())
    search_input = driver.find_element(By.CSS_SELECTOR, '[data-testid="map-search-input"]')
    assert search_input.is_displayed()
    search_input.click()
    active_element = driver.switch_to.active_element
    assert active_element == search_input, active_element.get_attribute("outerHTML")
    search_input.send_keys("Jerusalem")
    assert search_input.get_attribute("value") == "Jerusalem"
    clear_button = driver.find_element(By.CSS_SELECTOR, '[data-testid="map-search-clear"]')
    clear_button.click()
    assert driver.switch_to.active_element == clear_button
    assert search_input.get_attribute("value") == ""
    assert driver.execute_script("return document.querySelector('[data-study-companion]').inert") is False


def test_map_catalog_search(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().wait_loaded()
    page = MapsPage(driver, wait, base_url)
    page.open_maps()
    page.search_map_catalog("Jerusalem")
    page.assert_results_or_empty_state()
    assert page.find("#map-search-results").is_displayed()


def test_maps_tab_omits_unused_navigator_controls(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().wait_loaded()
    MapsPage(driver, wait, base_url).open_maps()
    assert not driver.find_elements(By.CSS_SELECTOR, '[data-testid="journey-selector"]')
    assert not driver.find_elements(By.CSS_SELECTOR, "[data-map-journey-toggle]")
    assert not driver.find_elements(By.CSS_SELECTOR, "[data-map-study-mode]")
    assert driver.find_element(By.CSS_SELECTOR, "[data-map-navigator-close]").get_attribute("aria-label") == "Close navigator"
    assert not driver.find_elements(By.CSS_SELECTOR, "[data-map-journeys]")
    _assert_no_severe_browser_errors(driver)


def test_mobile_map_navigator_can_be_closed(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    MapsPage(driver, wait, base_url).open_maps()

    navigator = driver.find_element(By.CSS_SELECTOR, "#map-study-navigator")
    open_button = driver.find_element(By.CSS_SELECTOR, "[data-map-navigator-open]")
    close_button = driver.find_element(By.CSS_SELECTOR, "[data-map-navigator-close]")

    open_button.click()
    wait.until(lambda _driver: "is-mobile-open" in navigator.get_attribute("class"))
    assert close_button.is_displayed()

    close_button.click()
    wait.until(lambda _driver: "is-mobile-open" not in navigator.get_attribute("class"))
    assert open_button.get_attribute("aria-expanded") == "false"
    _assert_no_severe_browser_errors(driver)


def test_mobile_map_details_can_be_closed(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    MapsPage(driver, wait, base_url).open_maps()

    details = driver.find_element(By.CSS_SELECTOR, "#map-details-column")
    open_button = driver.find_element(By.CSS_SELECTOR, "[data-map-details-open]")
    close_button = driver.find_element(By.CSS_SELECTOR, "[data-map-details-close]")
    maps_pane = driver.find_element(By.CSS_SELECTOR, '#workspace-pane-maps')

    open_button.click()
    wait.until(lambda _driver: "is-mobile-open" in details.get_attribute("class"))
    assert close_button.is_displayed()
    assert driver.execute_script("return getComputedStyle(arguments[0]).position", details) == "static"
    wait.until(lambda _driver: maps_pane.get_property("scrollTop") > 0)

    driver.execute_script("arguments[0].scrollTop = 0", maps_pane)
    assert maps_pane.get_property("scrollTop") == 0
    scroll_metrics = driver.execute_script(
        """
        const pane = arguments[0];
        pane.scrollTop = pane.scrollHeight;
        return {
          clientHeight: pane.clientHeight,
          scrollHeight: pane.scrollHeight,
          scrollTop: pane.scrollTop,
        };
        """,
        maps_pane,
    )
    assert scroll_metrics["scrollHeight"] > scroll_metrics["clientHeight"]
    assert scroll_metrics["scrollTop"] > 0

    close_button.click()
    wait.until(lambda _driver: "is-mobile-open" not in details.get_attribute("class"))
    assert open_button.get_attribute("aria-expanded") == "false"
    _assert_no_severe_browser_errors(driver)
