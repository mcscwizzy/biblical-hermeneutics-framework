from __future__ import annotations

import time

import pytest
from selenium.webdriver.common.by import By

from tests.gui.pages import BibleReaderPage, HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]


def _state(driver):
    return driver.execute_script("return window.BHFStudySelection?.getState?.() || {};")


def _submit_query(driver, query):
    query_input = driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-input"]')
    driver.execute_script("arguments[0].value = '';", query_input)
    query_input.send_keys(query)
    driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-button"]').click()


def _recent_references(driver):
    return driver.execute_script(
        "return Array.from(document.querySelectorAll('#reader-recent [data-recent-passage], "
        "[data-recent-passages] [data-recent-passage]')).map((button) => button.textContent.trim());"
    )


def _wait_heading(driver, wait, heading):
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === arguments[0] "
        "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');",
        heading,
    ))


def test_direct_reference_navigation_validates_and_keeps_recent_passages_distinct(driver, wait, base_url):
    set_viewport(driver, 1440, 1000, False)
    HomePage(driver, wait, base_url).open().wait_loaded()

    # Abbreviated reference navigates directly and selects the verse.
    _submit_query(driver, "Jn 3:16")
    _wait_heading(driver, wait, "John 3")
    wait.until(lambda browser: _state(browser).get("reference") == "John 3:16")
    assert _recent_references(driver)[0] == "John 3:16"
    assert driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-input"]').get_attribute("value") == ""

    # Invalid chapter and unsupported cross-chapter range stay on the current passage.
    _submit_query(driver, "John 99:1")
    wait.until(lambda browser: "21 chapters" in browser.find_element(By.CSS_SELECTOR, "#reader-search-status").text)
    assert _wait_heading(driver, wait, "John 3") or True
    assert _state(driver).get("reference") == "John 3:16"

    _submit_query(driver, "John 3:16-4:2")
    wait.until(lambda browser: "Cross-chapter ranges are not supported" in browser.find_element(By.CSS_SELECTOR, "#reader-search-status").text)
    assert _wait_heading(driver, wait, "John 3") or True
    assert _state(driver).get("reference") == "John 3:16"

    # Numbered book and verse range.
    _submit_query(driver, "1 Cor 13:4–7")
    _wait_heading(driver, wait, "1 Corinthians 13")
    wait.until(lambda browser: _state(browser).get("reference") == "1 Corinthians 13:4-7")
    assert _recent_references(driver)[0] == "1 Corinthians 13:4-7"

    # Chapter-only Psalm reference normalizes to the canonical book name.
    _submit_query(driver, "Psalm 23")
    _wait_heading(driver, wait, "Psalms 23")
    wait.until(lambda browser: _recent_references(browser)[0] == "Psalms 23")

    # Revisiting a recent passage deduplicates it and moves it to the front.
    _submit_query(driver, "Jn 3:16")
    _wait_heading(driver, wait, "John 3")
    wait.until(lambda browser: _recent_references(browser)[0] == "John 3:16")
    recent = _recent_references(driver)
    assert recent.count("John 3:16") == 1
    assert "Psalms 23" in recent and "1 Corinthians 13:4-7" in recent

    # Clicking a recent chip navigates again.
    driver.execute_script(
        "Array.from(document.querySelectorAll('[data-recent-passages] [data-recent-passage]'))"
        ".find((button) => button.textContent.trim() === 'Psalms 23').click();"
    )
    _wait_heading(driver, wait, "Psalms 23")

    stored = driver.execute_script(
        "return JSON.parse(localStorage.getItem('bhf-recent-passages') || '{}');"
    )
    assert stored["passages"][0]["reference"] == "Psalms 23"
    assert stored["passages"][0]["book"] == "Psalms"


def test_saved_reader_position_translation_and_active_tab_restore_after_refresh(driver, wait, base_url):
    set_viewport(driver, 1440, 1000, False)
    HomePage(driver, wait, base_url).open().wait_loaded()
    page = BibleReaderPage(driver, wait, base_url)
    page.select_book("Psalms")
    page.set_chapter(119)
    _wait_heading(driver, wait, "Psalms 119")

    translation = driver.find_element(By.CSS_SELECTOR, '[data-testid="translation-select"]').get_attribute("value")
    page.new_reading_tab()
    wait.until(lambda browser: len(browser.find_elements(By.CSS_SELECTOR, "[data-reader-tab-select]")) == 2)
    _submit_query(driver, "Psalms 119")
    _wait_heading(driver, wait, "Psalms 119")
    driver.execute_script(
        "document.querySelector('#chapter-reader .reader-pane.is-active [data-verse=\"60\"]')"
        ".scrollIntoView({block: 'center', behavior: 'instant'});"
    )
    time.sleep(0.35)
    pre_anchor = driver.execute_script("return getVisibleReaderVerse();")
    assert pre_anchor and 57 <= pre_anchor <= 63, pre_anchor

    driver.refresh()
    HomePage(driver, wait, base_url).wait_loaded()
    _wait_heading(driver, wait, "Psalms 119")
    wait.until(lambda browser: len(browser.find_elements(By.CSS_SELECTOR, "[data-reader-tab-select]")) == 2)
    wait.until(lambda browser: 55 <= (browser.execute_script("return getVisibleReaderVerse();") or 0) <= 65)
    assert driver.find_element(By.CSS_SELECTOR, '[data-testid="translation-select"]').get_attribute("value") == translation
    active_tab_text = driver.execute_script(
        "return document.querySelector('[data-reader-tab-select][aria-selected=\"true\"]')?.textContent?.trim() || '';"
    )
    assert "Psalms 119" in active_tab_text


def test_direct_reference_navigation_uses_cached_chapter_offline(driver, wait, base_url):
    set_viewport(driver, 1440, 1000, False)
    HomePage(driver, wait, base_url).open().wait_loaded()
    result = driver.execute_async_script(
        """
        const done = arguments[0];
        (async () => {
          if (!('serviceWorker' in navigator)) { done('unavailable'); return; }
          await navigator.serviceWorker.ready;
          if (!navigator.serviceWorker.controller) { location.reload(); done('reload'); return; }
          done(true);
        })().catch((error) => done(String(error && error.message || error)));
        """
    )
    if result == "reload":
        HomePage(driver, wait, base_url).wait_loaded()
    elif result is not True:
        pytest.skip(f"Service worker is unavailable: {result}")
    wait.until(lambda browser: browser.execute_script(
        "return Boolean(navigator.serviceWorker && navigator.serviceWorker.controller)"
    ))
    driver.refresh()
    HomePage(driver, wait, base_url).wait_loaded()
    _wait_heading(driver, wait, "John 1")

    driver.execute_cdp_cmd("Network.enable", {})
    driver.execute_cdp_cmd(
        "Network.emulateNetworkConditions",
        {"offline": True, "latency": 0, "downloadThroughput": 0, "uploadThroughput": 0},
    )
    try:
        driver.refresh()
        HomePage(driver, wait, base_url).wait_loaded()
        _submit_query(driver, "John 1")
        _wait_heading(driver, wait, "John 1")
        assert _state(driver).get("book") == "John"
    finally:
        driver.execute_cdp_cmd(
            "Network.emulateNetworkConditions",
            {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
        )
